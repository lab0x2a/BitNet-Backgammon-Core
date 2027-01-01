"""Verify an official Core release in a clean directory without importing it."""

import argparse
import hashlib
from pathlib import Path
import re
import subprocess

REPO = "lab0x2a/BitNet-Backgammon-Core"
IDENTITY = f"https://github.com/{REPO}/.github/workflows/tests.yml@refs/heads/main"
ISSUER = "https://token.actions.githubusercontent.com"


def verify(directory, version, commit):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or not re.fullmatch(
        "[0-9a-f]{64}", commit
    ):
        raise ValueError("Supply a numeric Core version and full SHA-256 commit")
    directory = directory.resolve(strict=True)
    ref = f"refs/tags/v{version}"
    remote = subprocess.check_output(
        ["git", "ls-remote", "--exit-code", f"https://github.com/{REPO}.git", ref],
        text=True,
    )
    if remote.split() != [commit, ref]:
        raise ValueError("Release tag does not match the trusted commit")

    names = [
        "bitnet_backgammon_core.py",
        "bitnet_backgammon_trainer.py",
        f"bitnet_backgammon_core-{version}-py3-none-any.whl",
        f"bitnet_backgammon_core-{version}.tar.gz",
    ]
    manifest = directory / "SHA256SUMS.txt"
    for name in [manifest.name, *names]:
        path = directory / name
        print(f"Verifying {name}", flush=True)
        subprocess.run(
            [
                "cosign",
                "verify-blob",
                "--bundle",
                directory / (name + ".sigstore.json"),
                "--certificate-identity",
                IDENTITY,
                "--certificate-oidc-issuer",
                ISSUER,
                "--certificate-github-workflow-sha",
                commit,
                path,
            ],
            check=True,
        )
        subprocess.run(
            [
                "gh",
                "attestation",
                "verify",
                path,
                "-R",
                REPO,
                "--bundle",
                directory / "provenance.jsonl",
                "--cert-identity",
                IDENTITY,
                "--source-ref",
                "refs/heads/main",
                "--source-digest",
                commit,
                "--deny-self-hosted-runners",
            ],
            check=True,
        )
    expected = []
    for name in names:
        with (directory / name).open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        expected.append(f"{digest}  {name}")
    if manifest.read_text("ascii").splitlines() != expected:
        raise ValueError("Release checksum list mismatch")
    print(f"Verified {ref} at {commit}", *expected, sep="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("version")
    parser.add_argument("commit")
    args = parser.parse_args()
    verify(args.directory, args.version, args.commit)
