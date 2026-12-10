"""Download the source PDFs listed in sources.json into data/raw/.

The PDFs belong to the DFG and the European Commission and are not part of
this repository. This script fetches them from the official addresses and
records a SHA-256 for each file so a later run can tell if a document changed.
"""
import hashlib
import json
import ssl
import time
import urllib.request
from pathlib import Path

import certifi

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    sources = json.loads((ROOT / "sources.json").read_text())
    tls = ssl.create_default_context(cafile=certifi.where())
    manifest = {}
    for s in sources:
        target = RAW / f"{s['id']}.pdf"
        if not target.exists():
            req = urllib.request.Request(s["url"], headers={"User-Agent": "Mozilla/5.0 funding-qa-de"})
            with urllib.request.urlopen(req, timeout=60, context=tls) as r:
                data = r.read()
            if not data.startswith(b"%PDF"):
                raise SystemExit(f"{s['id']}: {s['url']} did not return a PDF")
            target.write_bytes(data)
            time.sleep(3)  # the Commission server rate-limits quick successive requests
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        manifest[s["id"]] = {"sha256": digest, "bytes": target.stat().st_size}
        print(f"{s['id']:18} {target.stat().st_size:>9} bytes  {digest[:12]}")
    (ROOT / "data" / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
