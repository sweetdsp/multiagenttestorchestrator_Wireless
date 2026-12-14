"""Regenerate (or verify) every deterministic data file.

    python -m scripts.generate_all           # write files
    python -m scripts.generate_all --check   # exit 1 if regeneration would change anything

SQLite files are compared by logical content: their header embeds the SQLite library version.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
import tempfile
from pathlib import Path

from src import config

GENERATORS = ["scripts.gen_data", "scripts.gen_golden"]


def build_all() -> dict[str, bytes]:
    import importlib

    out: dict[str, bytes] = {}
    for name in GENERATORS:
        try:
            mod = importlib.import_module(name)
        except ModuleNotFoundError as e:
            if e.name == name:  # generator for a later phase does not exist yet
                continue
            raise
        out.update(mod.build())
    return out


def _sqlite_dump(data: bytes) -> list[str]:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.sqlite"
        p.write_bytes(data)
        con = sqlite3.connect(str(p))
        try:
            return list(con.iterdump())
        finally:
            con.close()


def same(rel: str, new: bytes, old: bytes) -> bool:
    if rel.endswith(".sqlite"):
        return _sqlite_dump(new) == _sqlite_dump(old)
    return new == old


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--root", type=Path, default=config.ROOT)
    args = ap.parse_args(argv)
    files = build_all()
    if args.check:
        bad = []
        for rel, data in sorted(files.items()):
            p = args.root / rel
            if not p.exists() or not same(rel, data, p.read_bytes()):
                bad.append(rel)
        if bad:
            print("data drift in:", *bad, sep="\n  ")
            return 1
        print(f"data-check ok ({len(files)} files)")
        return 0
    for rel, data in sorted(files.items()):
        p = args.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    print(f"wrote {len(files)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
