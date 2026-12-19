"""Package all new scientific audit results and the source needed to replay them."""
import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.complete_verification_archive import baseline_fixture, digest_file, source_path, valid_name

AUDIT = ROOT / "reports/scientific_validation"
PREFIX = "PHYSIMESH_MVP03_SCIENTIFIC_AUDIT"
MANIFEST = "SCIENTIFIC_AUDIT_MANIFEST.json"
BUDGET = 88 * 1024**2


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    paths = {name for name in tracked if name and (source_path(name) or baseline_fixture(name))}
    paths.update(p.relative_to(ROOT).as_posix() for p in AUDIT.rglob("*") if p.is_file() and p.name != ".gitignore")
    paths.update(f"reports/mvp03_alpha/{d}/result_manifest.json" for d in ("independent_review", "complete_verification"))
    if not {"app.py", "requirements-lock.txt", "reports/scientific_validation/final_pytest.xml"}.issubset(paths):
        raise ValueError("Missing audit source closure")
    scopes, group, size = [], [], 0
    for name in sorted(paths):
        p = ROOT / name
        n = p.stat().st_size
        if n + 4096 > BUDGET:
            raise ValueError(f"Individual payload would exceed the package part budget: {name}")
        if not valid_name(name) or p.is_symlink():
            raise ValueError(f"Unsafe path {name}")
        if group and size + n + 4096 > BUDGET:
            scopes.append(group)
            group, size = [], 0
        group.append(name)
        size += n + 4096
    if group:
        scopes.append(group)
    entries = []
    for i, scope in enumerate(scopes, 1):
        title = f"{PREFIX}.part{i:02}.zip"
        for name in scope:
            p = ROOT / name
            entries.append({"path": name, "bytes": p.stat().st_size, "sha256": digest_file(p), "part": title})
    manifest = {"revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                "audit_scope": "Complete new scientific audit evidence, source and test fixtures. Original release stays separate.",
                "payload_count": len(entries), "parts": len(scopes), "files": entries,
                "manifest_self_exclusion": MANIFEST}
    for i, scope in enumerate(scopes, 1):
        destination = out / f"{PREFIX}.part{i:02}.zip"
        with zipfile.ZipFile(destination, "x", compresslevel=6) as z:
            if i == 1:
                z.writestr(MANIFEST, json.dumps(manifest, indent=2) + "\n", zipfile.ZIP_DEFLATED)
            for name in scope:
                z.write(ROOT / name, name, compress_type=zipfile.ZIP_STORED if name.endswith(".npz") else zipfile.ZIP_DEFLATED)
        if destination.stat().st_size >= 100 * 1024**2:
            raise ValueError(f"Upload part exceeds the connector limit: {destination}")
    return verify(out)


def verify(out):
    parts = sorted(out.glob(f"{PREFIX}.part*.zip"))
    if not parts:
        raise ValueError("No audit ZIP parts found.")
    with zipfile.ZipFile(parts[0]) as z:
        manifest = json.loads(z.read(MANIFEST))
    rows = manifest["files"]
    expected = {entry["path"]: entry for entry in rows}
    if len(expected) != manifest["payload_count"] or len(expected) != len(rows) or len(parts) != manifest["parts"]:
        raise ValueError("The manifest or part count does not agree.")
    found = set()
    receipt = []
    for part in parts:
        with zipfile.ZipFile(part) as z:
            for info in z.infolist():
                name = info.filename
                if name in found or not valid_name(name):
                    raise ValueError(f"Duplicate or unsafe archive entry: {name}")
                found.add(name)
                if name == MANIFEST:
                    if part != parts[0]:
                        raise ValueError("Manifest is allowed only in the first part.")
                    continue
                row = expected[name]
                if row["bytes"] != info.file_size or row["part"] != part.name:
                    raise ValueError(f"Incorrect archive member metadata: {name}")
                h = hashlib.sha256()
                with z.open(info) as f:
                    for block in iter(lambda: f.read(1024**2), b""):
                        h.update(block)
                if h.hexdigest() != row["sha256"]:
                    raise ValueError(f"Incorrect SHA-256: {name}")
        receipt.append({"name": part.name, "bytes": part.stat().st_size, "sha256": digest_file(part)})
    if found != {*expected, MANIFEST}:
        raise ValueError("Archive contents differ from the manifest.")
    return {"status": "VERIFIED_FILE_INTEGRITY", "revision": manifest["revision"],
            "payloads": len(expected), "numerical_npz_files": sum(n.endswith(".npz") for n in expected),
            "parts": receipt}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=["build", "verify"])
    ap.add_argument("directory", type=Path)
    args = ap.parse_args()
    print(json.dumps({"build": build, "verify": verify}[args.stage](args.directory), indent=2))
