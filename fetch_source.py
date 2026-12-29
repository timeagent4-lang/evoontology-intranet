"""Download the text files listed in SOURCE.sha256 without Git, pip or archives."""
import argparse
import hashlib
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from urllib.error import URLError
from urllib.request import urlopen

BASE = "https://raw.githubusercontent.com/timeagent4-lang/evoontology-intranet"


def materialize(entry):
    digest, path = entry
    dest = root / path
    if dest.is_file():
        if hashlib.sha256(dest.read_bytes()).hexdigest() == digest:
            return
        raise RuntimeError(f"Existing file differs: {path}. Choose an empty directory.")
    for attempt in range(3):
        try:
            with urlopen(f"{BASE}/{args.ref}/{path}", timeout=40) as reply:
                data = reply.read(2_000_001)
            if hashlib.sha256(data).hexdigest() != digest:
                raise RuntimeError(f"Checksum mismatch for {path}. Use a manifest and --ref from the same commit.")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as output:
                output.write(data)
            return
        except (URLError,TimeoutError,ConnectionError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref",default="main",help="main or a pinned full commit SHA")
    parser.add_argument("--out",default="evo-source")
    args = parser.parse_args()
    if not re.fullmatch(r"main|[a-f0-9]{40}", args.ref):
        parser.error("Invalid ref")
    root = Path(args.out).resolve()
    root.mkdir(exist_ok=True,parents=True)
    source = Path(__file__).resolve().with_name("SOURCE.sha256")
    manifest = source.read_bytes()
    entries = []
    for line in manifest.decode("ascii").splitlines():
        digest, path = line.split("  ", 1)
        if (not re.fullmatch(r"[a-f0-9]{64}",digest) or not re.fullmatch(r"[A-Za-z0-9_./-]+",path)
                or PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts
                or not (root/path).resolve().is_relative_to(root)):
            raise ValueError("Invalid manifest entry")
        entries.append((digest,path))
    if not entries or len({s for _,s in entries}) != len(entries):
        raise ValueError("Invalid manifest")
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(materialize,entries))
    copied = root/"SOURCE.sha256"
    if copied.resolve().parent!=root or (copied.exists() and copied.read_bytes()!=manifest):
        raise RuntimeError("Choose a new output directory.")
    if not copied.exists():
        with copied.open("xb") as output:
            output.write(manifest)
    print(f"Verified {len(entries)} files in {root}")
