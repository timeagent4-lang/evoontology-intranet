"""Maintain a text-only deployment inventory. Review staged paths before running."""
from hashlib import sha256
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parent
out = root / "SOURCE.sha256"
if (root / ".git").exists():
    paths = subprocess.check_output(["git","ls-files","-z","--","service","agent",".dockerignore",
        ".gitattributes",".gitignore","README.md","LICENSE.evoontology","DEPLOY.md","Dockerfile",
        "compose.yaml","make_manifest.py","fetch_source.py"],cwd=root).decode().strip("\0").split("\0")
else:
    paths = [row.split("  ",1)[1] for row in out.read_text(encoding="ascii").splitlines()]
lines = []
for name in sorted(paths):
    p = root / name
    if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root):
        raise ValueError(name)
    raw = p.read_bytes()
    raw.decode("utf-8")
    if p.suffix in {".key",".pem",".gz",".csv",".db",".log",".sqlite"} or ".env" in p.name:
        raise ValueError(name)
    lines.append(f"{sha256(raw).hexdigest()}  {name}\n")
out.write_bytes("".join(lines).encode("ascii"))
print(len(lines), "files")
