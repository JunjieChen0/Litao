$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$DistDir = Join-Path $Root "dist"
New-Item -ItemType Directory -Force -Path $DistDir | Out-Null
$ZipPath = Join-Path $DistDir "litao-server-bundle.zip"

@'
import os
import sys
import zipfile

root = sys.argv[1]
zip_path = sys.argv[2]

include_dirs = ["server", "design", "deploy"]
include_files = ["requirements.txt", ".env.example", "downloads/litao-njust.apk"]

def should_skip(rel_posix: str) -> bool:
    parts = rel_posix.split("/")
    if any(p in ("__pycache__", "data", "uploads", "drafts", ".git") for p in parts):
        if rel_posix.startswith("server/data") or rel_posix.startswith("server/uploads") or rel_posix.startswith("design/drafts"):
            return True
        if "__pycache__" in parts:
            return True
    if rel_posix.endswith(".pyc") or rel_posix == ".env":
        return True
    return False

count = 0
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
    for fname in include_files:
        fp = os.path.join(root, fname)
        if os.path.isfile(fp):
            zf.write(fp, fname)
            count += 1
    for d in include_dirs:
        base = os.path.join(root, d)
        for cur, _dirs, files in os.walk(base):
            for f in files:
                fp = os.path.join(cur, f)
                rel = os.path.relpath(fp, root).replace("\\", "/")
                if should_skip(rel):
                    continue
                if rel.endswith(".sh"):
                    # Windows checkouts may use CRLF, which breaks bash on the server
                    with open(fp, "rb") as sh:
                        zf.writestr(rel, sh.read().replace(b"\r\n", b"\n"), zipfile.ZIP_DEFLATED)
                else:
                    zf.write(fp, rel)
                count += 1

size_mb = os.path.getsize(zip_path) / (1024 * 1024)
print(f"Packed {count} files -> {zip_path} ({size_mb:.2f} MB)")
'@ | python - $Root $ZipPath
