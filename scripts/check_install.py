"""Check the chat installation using only the public corpus and fixed lines."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    if sys.version_info[:2] != (3, 11) or sys.prefix == sys.base_prefix:
        raise SystemExit("Run this check with the project's Python 3.11 virtual environment.")

    for name in ("AGENTS.md", ".agents/skills/heavenly-oracle/SKILL.md", "scripts/oracle.py"):
        if not (ROOT / name).is_file():
            raise SystemExit(f"Missing project file: {name}")

    sys.path.insert(0, str(ROOT / "src"))
    from heavenly_oracle.divination import calculate_three_coins
    from heavenly_oracle.retrieval import Corpus

    index = ROOT / "knowledge/index.json"
    for path, digest in json.loads(index.read_text(encoding="utf-8"))["source_files"].items():
        data = (ROOT / path).read_bytes()
        if hashlib.sha256(data).hexdigest() == digest:
            continue
        # GitHub ZIPs use LF even for sources checked out with eol=crlf.
        crlf = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        if hashlib.sha256(crlf).hexdigest() != digest:
            raise SystemExit(f"Source checksum mismatch: {path}")

    corpus = Corpus.load(index)
    result = corpus.initial(calculate_three_coins([8, 6, 6, 9, 6, 8]))
    materials = result["materials"]
    if not materials:
        raise SystemExit("Expected materials from the public corpus.")
    print(f"HeavenlyOracle OK (Python 3.11, {len(materials)} public records)")


if __name__ == "__main__":
    main()
