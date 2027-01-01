"""Fail a pilot build on an unexpected Python ABI, wheel set or libpq backend."""
from importlib.metadata import version
import platform
import sys


def validate():
    if (sys.version_info[:2] != (3,13) or sys.implementation.name != "cpython"
            or (platform.system(),platform.machine()) not in {("Linux","x86_64"),("Darwin","arm64")}):
        raise RuntimeError
    for package,expected in (("psycopg","3.3.3"), ("psycopg-binary","3.3.3"),
                             ("typing-extensions","4.16.0")):
        if version(package)!=expected:
            raise RuntimeError
    import psycopg
    if psycopg.pq.__impl__!="binary" or psycopg.pq.version()<140000:
        raise RuntimeError
    return psycopg


if __name__=="__main__":
    try:
        validate()
    except Exception:
        sys.exit("Driver verification failed. Check platform, locked wheels and binary libpq.")
    print("Verified Psycopg binary import and pinned versions.")
