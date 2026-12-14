"""Loaders for the generated data files. Pure functions over explicit paths so generators and tests can
point at a temp directory."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from src import config


@dataclass(frozen=True)
class TestCase:
    __test__ = False  # not a pytest class

    test_id: str
    title: str
    subsystem: str
    duration_min: int
    mandatory_oem_compliance: bool = False
    escaped_defect_id: str | None = None
    tags: tuple[str, ...] = ()

    @property
    def floor_applies(self) -> bool:
        return self.mandatory_oem_compliance or self.escaped_defect_id is not None


@dataclass
class DependencyMap:
    symbols: dict[str, dict] = field(default_factory=dict)  # name -> {file, subsystem, tests[]}
    files: dict[str, dict] = field(default_factory=dict)  # path -> {subsystem, tests[]}

    def to_json(self) -> dict:
        return {"symbols": self.symbols, "files": self.files}


def _dd(data_dir: Path | None) -> Path:
    return Path(data_dir) if data_dir else config.DATA_DIR


def load_catalog(data_dir: Path | None = None) -> list[TestCase]:
    raw = json.loads((_dd(data_dir) / "test_catalog.json").read_text())
    return [
        TestCase(
            test_id=t["test_id"], title=t["title"], subsystem=t["subsystem"], duration_min=t["duration_min"],
            mandatory_oem_compliance=t["mandatory_oem_compliance"], escaped_defect_id=t["escaped_defect_id"],
            tags=tuple(t["tags"]),
        )
        for t in raw["tests"]
    ]


def load_dependency_map(data_dir: Path | None = None) -> DependencyMap:
    raw = json.loads((_dd(data_dir) / "dependency_map.json").read_text())
    return DependencyMap(symbols=raw["symbols"], files=raw["files"])


def load_failure_days(data_dir: Path | None = None) -> dict[str, list[int]]:
    """test_id -> list of run_index (1 = most recent day) on which it failed, within the last 30 runs."""
    con = sqlite3.connect(str(_dd(data_dir) / "historical_runs.sqlite"))
    try:
        rows = con.execute("SELECT test_id, run_index FROM runs WHERE status='fail' ORDER BY test_id, run_index")
        out: dict[str, list[int]] = {}
        for tid, idx in rows:
            out.setdefault(tid, []).append(idx)
        return out
    finally:
        con.close()


def load_json(name: str, data_dir: Path | None = None):
    return json.loads((_dd(data_dir) / name).read_text())


def load_kb_chunks(data_dir: Path | None = None) -> list[dict]:
    kb = _dd(data_dir) / "bt_specs_kb"
    return [json.loads(p.read_text()) for p in sorted(kb.glob("*.json"))]


@lru_cache(maxsize=4)
def _cached_catalog(path: str) -> list[TestCase]:
    return load_catalog(Path(path))


def cached_catalog(data_dir: Path | None = None) -> list[TestCase]:
    return _cached_catalog(str(_dd(data_dir)))
