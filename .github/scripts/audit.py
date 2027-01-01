"""Check exact CI build pins and the resolved trainer graph against PyPI advisories."""

import json
import re
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen


def check(item):
    name, version = item
    if not re.fullmatch(r"[A-Za-z0-9_.+-]+", name + version):
        raise ValueError("Unexpected distribution name or version")
    with urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=30) as reply:
        data = json.load(reply)
    return [
        f"{name} {version} {a['id']}"
        for a in data["vulnerabilities"]
        if not a.get("withdrawn")
    ]


packages = {
    tuple(line.split()[0].split("=="))
    for line in Path(".github/build.txt").read_text().splitlines()
}
resolved = json.loads(Path("deps.json").read_text())["install"]
trainer = tomllib.loads(Path("pyproject.toml").read_text("utf8"))["project"][
    "optional-dependencies"
]["trainer"]
expected = {pin.lower() for pin in trainer if pin.lower().startswith("pyyaml==")}
actual = {
    "pyyaml==" + item["metadata"]["version"]
    for item in resolved
    if item["metadata"]["name"].lower() == "pyyaml"
}
if not expected or actual != expected:
    raise SystemExit("Resolved PyYAML does not match the trainer pin")
print("Verified trainer dependency", *actual)
for item in resolved:
    meta = item["metadata"]
    if meta["name"] != "bitnet-backgammon-core":
        packages.add((meta["name"], meta["version"]))
if not {"torch", "transformers", "safetensors"} <= {n.lower() for n, v in packages}:
    raise SystemExit("Missing trainer dependency graph")
with ThreadPoolExecutor(max_workers=5) as pool:
    findings = [msg for matches in pool.map(check, sorted(packages)) for msg in matches]
print(f"Checked {len(packages)} resolved releases")
if findings:
    raise SystemExit("\n".join(findings))
