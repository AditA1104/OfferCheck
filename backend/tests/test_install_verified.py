"""No DNS, real wheels, package installation, or permanent lockfile writes."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import install_verified as installer
from pip._vendor.packaging.tags import Tag


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=installer.VENV)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.req = self.root / "requirements.txt"
        self.req.write_text("\n".join(installer.ROOTS))
        self.lock = self.root / "requirements.lock"
        self.versions = installer.APPROVED.copy()
        self.objects = {}
        for name, version in self.versions.items():
            dist = name.replace("-", "_")
            filename = f"{dist}-{version}-py3-none-any.whl"
            path = "/packages/ab/cd/" + "a"*60 + "/" + filename
            buf = io.BytesIO()
            with ZipFile(buf, "w") as z:
                extra = "Requires-Dist: h11==0.16.0\n" if name == "uvicorn" else ""
                # Synthetic graph exercises ranges and exact constraints, not live metadata.
                if name == "fastapi":
                    extra = "".join(f"Requires-Dist: {dep}>=0\n" for dep in self.versions
                                    if dep not in {"fastapi", "uvicorn", "pydantic", "h11"})
                z.writestr(f"{dist}-{version}.dist-info/METADATA",
                           f"Name: {name}\nVersion: {version}\n{extra}")
            data = buf.getvalue()
            self.objects[path] = data
            item = dict(url="https://files.pythonhosted.org" + path,
                        filename=filename, packagetype="bdist_wheel", yanked=False,
                        requires_python=">=3.10", digests={"sha256": hashlib.sha256(data).hexdigest()})
            release = dict(info=dict(name=name, version=version, yanked=False),
                           vulnerabilities=[], urls=[item])
            self.objects[f"/pypi/{name}/json"] = release
            self.objects[f"/pypi/{name}/{version}/json"] = release
        for mock in (patch.object(installer, "HERE", self.root),
                     patch.object(installer, "sys_tags", return_value=[Tag("py3", "none", "any")])):
            mock.start()
            self.addCleanup(mock.stop)

    def fetch(self, host, path, limit):
        obj = self.objects[path]
        return obj if isinstance(obj, bytes) else json.dumps(obj).encode()

    def test_no_resolution_of_changed_input(self):
        for extra in ("-r other.txt", "--index-url https://bad.example", "fastapi @ file:///tmp/pkg"):
            self.req.write_text("\n".join((*installer.ROOTS, extra)))
            with patch.object(installer, "get") as get, self.assertRaises(ValueError):
                installer.main()
            get.assert_not_called()

    def test_environment_and_symlink(self):
        installer.environment()
        with patch.object(installer, "VENV", self.root), self.assertRaises(ValueError):
            installer.environment()
        self.lock.symlink_to(self.req)
        with self.assertRaises(ValueError):
            installer.inputs(self.req, self.lock)

    def test_redirect_rejected(self):
        with patch.object(installer.http.client, "HTTPSConnection") as conn:
            conn.return_value.getresponse.return_value.status = 307
            with self.assertRaises(ValueError):
                installer.get("pypi.org", "/test", 10)
            conn.return_value.request.assert_called_once()

    def test_malicious_wheel_urls(self):
        item = self.objects["/pypi/pydantic/json"]["urls"][0]
        original = item["url"]
        for prefix in ("http://files.pythonhosted.org", "https://files.pythonhosted.org.evil.org",
                       "https://files.pythonhosted.org@evil.org"):
            item["url"] = prefix + original.removeprefix("https://files.pythonhosted.org")
            with patch.object(installer, "get", side_effect=self.fetch) as get:
                with self.assertRaises(ValueError):
                    installer.main()
                self.assertEqual(get.call_count, 1)

    def test_tampered_wheel(self):
        for path in self.objects:
            if path.endswith(".whl"):
                self.objects[path] += b"tampered"
        with patch.object(installer, "get", side_effect=self.fetch), self.assertRaises(ValueError):
            installer.main()
        self.assertFalse(self.lock.exists())

    def test_advisory_and_yank(self):
        release = self.objects["/pypi/pydantic/json"]
        for flag in (True, False):
            release["vulnerabilities"] = [{}] if flag else []
            release["urls"][0]["yanked"] = not flag
            with patch.object(installer, "get", side_effect=self.fetch), self.assertRaises(ValueError):
                installer.main()

    def test_direct_dependency_rejected(self):
        wheel = self.root / "test.whl"
        with ZipFile(wheel, "w") as z:
            z.writestr("test.dist-info/METADATA", "Name: h11\nVersion: 1\n"
                       "Requires-Dist: click @ https://evil.example/pkg.whl\n")
        with self.assertRaises(ValueError):
            list(installer.dependencies(wheel, "h11", "1"))

    def test_local_only_and_lock_reuse(self):
        with patch.object(installer, "get", side_effect=self.fetch), patch.object(
                installer.subprocess, "run") as run:
            installer.main()
            first = self.lock.read_text()
            self.assertEqual(first.count("--hash=sha256:"), 14)
            self.assertIn("h11==0.16.0", first)
            installer.main()
            self.assertEqual(self.lock.read_text(), first)
            self.assertEqual(run.call_count, 4)
            cmd = run.call_args_list[0].args[0]
            for option in ("--no-index", "--require-hashes", "--no-deps", "--only-binary=:all:"):
                self.assertIn(option, cmd)
            self.assertTrue(Path(cmd[cmd.index("--find-links")+1]).is_relative_to(installer.VENV))
            self.assertNotIn("https://", str(cmd))
            self.assertEqual(set(run.call_args.kwargs["env"]), {"HOME", "TMPDIR", "PIP_CONFIG_FILE"})
            self.objects["/pypi/pydantic/json"]["urls"][0]["digests"]["sha256"] = "0"*64
            with self.assertRaises(ValueError):
                installer.main()
            self.assertEqual(run.call_count, 4)
            self.assertEqual(self.lock.read_text(), first)

    def test_diagnostic_omits_untrusted_exception_text(self):
        for exception, reason in (
            (installer.socket.gaierror, "DNS resolution failed"),
            (installer.ssl.SSLCertVerificationError, "TLS certificate verification failed"),
            (TimeoutError, "Operation timed out"),
            (RuntimeError, "Unexpected failure"),
        ):
            with patch.object(installer, "get", side_effect=exception("private-marker\nunsafe")):
                with self.assertRaises(SystemExit) as failure:
                    installer.cli()
                message = str(failure.exception)
                self.assertIn("pydantic", message)
                self.assertIn("PyPI release lookup", message)
                self.assertIn(reason, message)
                self.assertNotIn("private-marker", message)
                self.assertNotIn("\n", message)

    def test_diagnostic_distinguishes_wheel_policy_failures(self):
        item = self.objects["/pypi/pydantic/json"]["urls"][0]
        for field, value, reason in (
            ("url", "https://private-marker.example/a", "host or path policy"),
            ("requires_python", ">=99", "different Python version"),
            ("yanked", True, "No non-withdrawn wheels"),
        ):
            with patch.dict(item, {field: value}), patch.object(installer, "get", side_effect=self.fetch):
                with self.assertRaises(SystemExit) as failure:
                    installer.cli()
                self.assertIn(reason, str(failure.exception))
                self.assertNotIn("private-marker", str(failure.exception))

    def test_diagnostic_suppresses_pip_output(self):
        error = installer.subprocess.CalledProcessError(1, ["private-marker"])
        for steps, reason in (([error], "Offline pip wheel installation"),
                              ([None, error], "Installed dependency consistency check")):
            with patch.object(installer, "get", side_effect=self.fetch), patch.object(
                    installer.subprocess, "run", side_effect=steps) as run:
                with self.assertRaises(SystemExit) as failure:
                    installer.cli()
                self.assertIn(reason, str(failure.exception))
                self.assertNotIn("private-marker", str(failure.exception))
                for stream in ("stdout", "stderr"):
                    self.assertEqual(run.call_args.kwargs[stream], installer.subprocess.DEVNULL)

    def test_exact_dependency_uses_version_specific_release(self):
        req = installer.Requirement("pydantic-core==2.33.2")
        self.assertEqual(installer.exact_version(req), "2.33.2")
        del self.objects["/pypi/h11/json"]
        with patch.object(installer, "get", side_effect=self.fetch) as get:
            lock = installer.resolve(self.root, None)
            self.assertIn("h11==0.16.0", lock)
            get.assert_any_call("pypi.org", "/pypi/h11/0.16.0/json", 16 * 1024 * 1024)
        for spec in ("==2.*", ">=2.0", "!=2.1"):
            self.assertIsNone(installer.exact_version(installer.Requirement("pydantic-core" + spec)))

    def test_exact_release_mismatch_rejected(self):
        self.objects["/pypi/pydantic/json"]["info"]["version"] = "2.12.0"
        with patch.object(installer, "get", side_effect=self.fetch) as get:
            with self.assertRaisesRegex(installer.VerificationError, "exact requirement"):
                installer.acquire("pydantic", None, {}, self.root, "2.14.4")
            get.assert_called_once()

    def test_metadata_size_boundary(self):
        limit = 16 * 1024 * 1024
        self.assertEqual(installer.MAX_RELEASE_METADATA, limit)
        self.assertEqual(installer.MAX_WHEEL, 32 * 1024 * 1024)
        with patch.object(installer.http.client, "HTTPSConnection") as conn:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = bytes(limit)
            self.assertEqual(len(installer.get("pypi.org", "/test", limit)), limit)
            response.read.assert_called_once_with(limit + 1)
            response.read.reset_mock()
            response.read.return_value = bytes(limit + 1)
            with self.assertRaisesRegex(installer.VerificationError, "Oversized response"):
                installer.get("pypi.org", "/test", limit)
            response.read.assert_called_once_with(limit + 1)

    def test_exact_versions_and_api_only(self):
        with patch.object(installer, "get", side_effect=self.fetch) as get:
            lock = installer.resolve(self.root, None)
        lookups = {c.args[1] for c in get.call_args_list if c.args[0] == "pypi.org"}
        self.assertEqual(lookups, {f"/pypi/{n}/{v}/json" for n, v in self.versions.items()})
        self.assertIn("opentelemetry-api==1.46.2 --hash=sha256:", lock)
        self.assertIn("pydantic-core==2.50.5 --hash=sha256:", lock)
        self.assertEqual([n for n in self.versions if n.startswith("opentelemetry")],
                         ["opentelemetry-api"])

    def test_unapproved_telemetry_and_version_blocked_before_lookup(self):
        with patch.object(installer, "get") as get:
            for name in ("opentelemetry-sdk", "opentelemetry-exporter-otlp"):
                with self.assertRaises(installer.VerificationError):
                    installer.acquire(name, None, {}, self.root)
            with self.assertRaises(installer.VerificationError):
                installer.acquire("opentelemetry-api", None, {}, self.root, "1.46.3")
            get.assert_not_called()

    def test_transitive_lock_version_drift(self):
        self.lock.write_text("opentelemetry-api==1.46.3 --hash=sha256:" + "a" * 64)
        with self.assertRaisesRegex(installer.VerificationError, "Unapproved locked version"):
            installer.inputs(self.req, self.lock)

    def test_api_advisory_blocks_install(self):
        self.objects["/pypi/opentelemetry-api/1.46.2/json"]["vulnerabilities"] = [{}]
        with patch.object(installer, "get", side_effect=self.fetch), patch.object(
                installer.subprocess, "run") as run:
            with self.assertRaisesRegex(installer.VerificationError, "vulnerability"):
                installer.main()
            run.assert_not_called()
        self.assertFalse(self.lock.exists())
