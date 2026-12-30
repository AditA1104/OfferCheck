"""Acquire approved wheels over HTTPS, then give pip only local, hashed inputs."""
import hashlib
import http.client
import json
import re
import socket
import ssl
import subprocess
import sys
import sysconfig
import tempfile
from contextlib import contextmanager
from email.parser import BytesParser
from pathlib import Path
from zipfile import BadZipFile, ZipFile

# Use packaging bundled with this project's pip. No bootstrap downloads.
from pip._vendor.packaging.requirements import Requirement
from pip._vendor.packaging.specifiers import SpecifierSet
from pip._vendor.packaging.tags import sys_tags
from pip._vendor.packaging.utils import canonicalize_name, parse_wheel_filename

HERE = Path(__file__).resolve().parent
VENV = HERE.parent / ".venv"
# Reviewed versions constrain resolution. Only active dependencies are fetched.
APPROVED = {
    "fastapi": "0.170.8",
    "uvicorn": "0.58.0",
    "pydantic": "2.14.4",
    "pydantic-core": "2.50.5",
    "annotated-doc": "0.0.7",
    "annotated-types": "0.9.0",
    "anyio": "4.17.0",
    "click": "8.5.1",
    "h11": "0.16.0",
    "idna": "3.22",
    "opentelemetry-api": "1.46.2",
    "starlette": "1.11.2",
    "typing-extensions": "4.16.0",
    "typing-inspection": "0.4.5",
}
ROOTS = tuple(f"{name}=={APPROVED[name]}" for name in ("fastapi", "uvicorn", "pydantic"))
VERSION = r"[0-9]+(?:\.[0-9]+)*"
PIN = re.compile(r"([a-z0-9-]+)==(" + VERSION + r") --hash=sha256:([a-f0-9]{64})")
WHEEL = re.compile(r"https://files\.pythonhosted\.org(/packages/[a-f0-9]{2}/"
                   r"[a-f0-9]{2}/[a-f0-9]{60}/([A-Za-z0-9_.+-]+\.whl))")
MAX_RELEASE_METADATA = 16 * 1024 * 1024
MAX_WHEEL = 32 * 1024 * 1024


class VerificationError(ValueError):
    """Messages contain only local labels, approved names and check descriptions."""


def failure_reason(error):
    if isinstance(error, VerificationError):
        return str(error)
    # Never print arbitrary exception text, response content, paths or pip output.
    for kind, message in (
        (socket.gaierror, "DNS resolution failed"),
        (ssl.SSLCertVerificationError, "TLS certificate verification failed"),
        (ssl.SSLError, "TLS negotiation failed"),
        (TimeoutError, "Operation timed out"),
        (ConnectionError, "Connection failed"),
        (http.client.HTTPException, "Invalid HTTP response"),
        (json.JSONDecodeError, "Invalid JSON response"),
        (BadZipFile, "Invalid wheel archive"),
        (PermissionError, "Permission denied"),
        (FileNotFoundError, "Required file missing"),
        (FileExistsError, "Refused to overwrite existing file"),
        (subprocess.CalledProcessError, "Command returned a failure status"),
        (UnicodeError, "Invalid text encoding"),
        ((KeyError, TypeError, AttributeError), "Missing or malformed metadata field"),
        (ValueError, "Invalid metadata format"),
        (OSError, "I/O failure"),
    ):
        if isinstance(error, kind):
            return message
    return "Unexpected failure"


@contextmanager
def stage(label):
    try:
        yield
    except Exception as error:
        raise VerificationError(f"{label} — {failure_reason(error)}") from None


def check(ok, reason):
    if not ok:
        raise VerificationError(reason)


def environment():
    check(not VENV.is_symlink() and Path(sys.prefix).resolve() == VENV
          and sys.prefix != sys.base_prefix, "Use OfferCheck's .venv")
    for key in ("purelib", "platlib", "scripts", "data"):
        check(Path(sysconfig.get_path(key)).resolve().is_relative_to(VENV),
              "Installation path outside .venv")


def inputs(requirements, lock):
    check(not requirements.is_symlink() and not lock.is_symlink(), "Unexpected symlink")
    lines = requirements.read_text("ascii").splitlines()
    check(tuple(lines) == ROOTS, "Review changed requirements before resolving")
    if not lock.exists():
        return None
    pins = {}
    for line in lock.read_text("ascii").splitlines():
        match = PIN.fullmatch(line)
        check(match, "Invalid lock entry")
        name, version, digest = match.groups()
        check(name in APPROVED and name not in pins, "Unknown or repeated package")
        check(version == APPROVED[name], "Unapproved locked version for " + name)
        pins[name] = (version, digest)
    for line in ROOTS:
        req = Requirement(line)
        check(req.name in pins and pins[req.name][0] in req.specifier, "Invalid root pin")
    return pins


def get(host, path, limit):
    check(host in ("pypi.org", "files.pythonhosted.org"), "Unapproved host")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs()
    conn = http.client.HTTPSConnection(host, timeout=15, context=context)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        check(not 300 <= response.status < 400, "HTTP redirect rejected")
        check(response.status == 200, f"HTTP status {int(response.status)}")
        data = response.read(limit + 1)
        check(len(data) <= limit, "Oversized response")
        return data
    finally:
        conn.close()


def exact_version(req):
    # An exact dependency constraint can narrow the lookup even without a lock.
    for spec in req.specifier:
        if spec.operator == "==" and re.fullmatch(VERSION, spec.version):
            return spec.version
    return None


def acquire(name, pin, tags, directory, requested=None):
    check(name in APPROVED, "Unexpected dependency")
    expected = APPROVED[name]
    check(not pin or pin[0] == expected, "Locked version differs from approved version")
    check(not requested or requested == expected, "Unapproved exact requirement")
    with stage("PyPI release lookup"):
        path = f"/pypi/{name}/{expected}/json"
        release = json.loads(get("pypi.org", path, MAX_RELEASE_METADATA))
    info = release["info"]
    version = info["version"]
    check(canonicalize_name(info["name"]) == name, "Release package name mismatch")
    check(re.fullmatch(VERSION, version), "Release version outside numeric version policy")
    check(not release["vulnerabilities"], "PyPI reports a vulnerability for this release")
    check(not info["yanked"], "Release withdrawn by publisher")
    check(not pin or version == pin[0], "Release differs from locked version")
    check(version == expected, "Release differs from exact requirement")
    choices = []
    available = hash_match = python_match = False
    for item in release["urls"]:
        if item["packagetype"] != "bdist_wheel" or item["yanked"]:
            continue
        available = True
        match = WHEEL.fullmatch(item["url"])
        check(match, "Wheel source URL failed host or path policy")
        check(match[2] == item["filename"], "Wheel URL filename mismatch")
        package, wheel_version, _, wheel_tags = parse_wheel_filename(match[2])
        digest = item["digests"]["sha256"]
        check(package == name and str(wheel_version) == version, "Wheel package or version mismatch")
        check(re.fullmatch("[a-f0-9]{64}", digest), "Invalid SHA-256 format")
        if pin and pin != (version, digest):
            continue
        hash_match = True
        if ".".join(map(str, sys.version_info[:3])) not in SpecifierSet(item["requires_python"] or ""):
            continue
        python_match = True
        ranks = [tags[tag] for tag in wheel_tags if tag in tags]
        if ranks:
            choices.append((min(ranks), match[1], match[2], digest))
    check(available, "No non-withdrawn wheels published")
    check(hash_match, "No wheel matches locked SHA-256")
    check(python_match, "Wheel requires a different Python version")
    check(choices, "No compatible platform or Python ABI tag")
    _, path, filename, digest = min(choices)
    with stage("wheel download"):
        data = get("files.pythonhosted.org", path, MAX_WHEEL)
    check(hashlib.sha256(data).hexdigest() == digest, "Wheel hash mismatch")
    wheel = directory / filename
    with wheel.open("xb") as file:
        file.write(data)
    return version, digest, wheel


def dependencies(wheel, name, version):
    # Read metadata only. Never extract or import code during resolution.
    with ZipFile(wheel) as archive:
        files = [f for f in archive.infolist() if f.filename.endswith(".dist-info/METADATA")]
        check(len(files) == 1 and files[0].file_size <= 1_000_000, "Invalid wheel metadata")
        meta = BytesParser().parsebytes(archive.read(files[0]), headersonly=True)
    check(canonicalize_name(meta["Name"]) == name and meta["Version"] == version,
          "Wheel metadata mismatch")
    for line in meta.get_all("Requires-Dist", []):
        req = Requirement(line)
        check(not req.url, "Direct dependency URL rejected")
        if not req.marker or req.marker.evaluate({"extra": ""}):
            check(not req.extras, "Dependency requested unapproved extras")
            check(canonicalize_name(req.name) in APPROVED, "Dependency outside allowlist")
            yield req


def resolve(directory, pins):
    tags = {tag: rank for rank, tag in enumerate(sys_tags())}
    pending = list(map(Requirement, ROOTS))
    selected = {}
    while pending:
        req = pending.pop()
        name = canonicalize_name(req.name)
        check(name in APPROVED, "Unapproved dependency")
        check(APPROVED[name] in req.specifier, "Incompatible dependency: " + name)
        if name not in selected:
            check(pins is None or name in pins, "Missing locked dependency")
            with stage(name + " release and wheel verification"):
                pin = pins[name] if pins else None
                version, digest, wheel = acquire(name, pin, tags, directory, exact_version(req))
            selected[name] = (version, digest)
            with stage(name + " dependency metadata"):
                pending.extend(dependencies(wheel, name, version))
        check(selected[name][0] in req.specifier, "Incompatible dependency: " + name)
    check(pins is None or pins == selected, "Dependency lock mismatch")
    return "".join(f"{name}=={ver} --hash=sha256:{digest}\n"
                   for name, (ver, digest) in sorted(selected.items()))


def main():
    with stage("Virtual environment"):
        environment()
    lock = HERE / "requirements.lock"
    with stage("Requirements and lock validation"):
        pins = inputs(HERE / "requirements.txt", lock)
    env = {"HOME": str(VENV), "TMPDIR": str(VENV), "PIP_CONFIG_FILE": "/dev/null"}
    pip = [sys.executable, "-I", "-m", "pip", "--disable-pip-version-check",
           "--no-cache-dir", "--require-virtualenv"]
    with tempfile.TemporaryDirectory(dir=VENV) as tmp:
        directory = Path(tmp)
        with stage("Dependency resolution"):
            verified = resolve(directory, pins)
        with stage("Write verified requirements and lock"):
            snapshot = directory / "verified.txt"
            snapshot.write_text(verified, encoding="ascii")
            if pins is None:
                with lock.open("x", encoding="ascii") as file:
                    file.write(verified)
        options = dict(env=env, check=True, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with stage("Offline pip wheel installation"):
            subprocess.run(pip + ["install", "--no-index", "--find-links", tmp,
                                  "--require-hashes", "--only-binary=:all:", "--no-deps",
                                  "--force-reinstall", "-r", str(snapshot)], **options)
        with stage("Installed dependency consistency check"):
            subprocess.run(pip + ["check"], **options)


def cli():
    try:
        with stage("Installer"):
            main()
    except VerificationError as error:
        sys.exit(f"Verified installation stopped. {error}")


if __name__ == "__main__":
    cli()
