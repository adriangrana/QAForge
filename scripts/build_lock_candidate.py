"""Build-time lock candidate generator for Linux/amd64 CPython 3.13.

Run only in the dedicated dependency-resolution build. No target access, no
runtime dependency on this tool, and no fabricated package hashes.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def lock_from_report(report):
    if not isinstance(report, dict) or report.get("version") != "1":
        raise ValueError("Unsupported pip resolution report")
    entries = report.get("install")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Empty pip resolution")
    packages = {}
    for entry in entries:
        meta = entry["metadata"]
        name = normalize(meta["name"])
        version = meta["version"]
        download = entry["download_info"]
        digest = download.get("archive_info", {}).get("hashes", {}).get("sha256", "")
        url = urlsplit(download["url"])
        if (not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)
                or not re.fullmatch(r"[A-Za-z0-9.!+_-]+", version)
                or not re.fullmatch(r"[a-f0-9]{64}", digest)
                or url.scheme != "https" or not url.path.endswith(".whl")
                or entry.get("is_direct") or entry.get("is_yanked")
                or name in packages):
            raise ValueError("Unapproved or duplicate wheel resolution")
        packages[name] = (version, digest)
    return packages


def pip(*args, python=sys.executable):
    subprocess.run([str(python), "-m", "pip", *map(str, args)], check=True)


def generate(requirements, destination):
    with tempfile.TemporaryDirectory(prefix="qaforge-lock-") as directory:
        root = Path(directory)
        report = root / "resolution.json"
        pip("install", "--dry-run", "--ignore-installed", "--only-binary=:all:",
            "--report", report, "-r", requirements)
        packages = lock_from_report(json.loads(report.read_text(encoding="utf-8")))
        content = "# Candidate: Linux/amd64, CPython 3.13; resolved wheel hashes.\n"
        content += "".join(f"{name}=={version} --hash=sha256:{digest}\n"
                           for name, (version, digest) in sorted(packages.items()))
        target = root / "requirements.lock"
        target.write_text(content, encoding="utf-8")
        env = root / "venv"
        subprocess.run([sys.executable, "-m", "venv", str(env)], check=True)
        python = env / "bin" / "python"
        pip("install", "--require-hashes", "--only-binary=:all:", "-r", target, python=python)
        pip("check", python=python)
        observed = json.loads(subprocess.check_output(
            [str(python), "-c",
             "import importlib.metadata as m,json; print(json.dumps({d.metadata['Name']:d.version for d in m.distributions()}))"],
            text=True,
        ))
        observed = {normalize(name): version for name, version in observed.items()}
        expected = {name: version for name, (version, _) in packages.items()}
        # venv provides pip itself; all resolved dependencies must exactly match.
        if {name: version for name, version in observed.items()
                if name != "pip" or name in expected} != expected:
            raise RuntimeError("Hash-locked install differs from resolved package set")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("requirements", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    generate(args.requirements, args.destination)


if __name__ == "__main__":
    main()
