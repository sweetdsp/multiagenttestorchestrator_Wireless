"""Retrieval: BM25 over the spec KB and the Jira index, plus the hybrid duplicate similarity.

Duplicate similarity (design 4.2) = w_sig * Jaccard(failure signature tags) + w_text * cosine(TF-IDF text),
weights in config.SIMILARITY_WEIGHTS. The signature is built by one function for both new failures and past
tickets so the two sides can never drift apart.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from rank_bm25 import BM25Okapi

from src import config
from src.data_access import load_json, load_kb_chunks

_TOKEN = re.compile(r"0x[0-9a-f]+|[a-z][a-z0-9_]*(?:\.[a-z]+)?|\d+(?:\.\d+)?")

SYMPTOM_PHRASES = {
    "low_rssi": "weak signal low rssi",
    "pta_high": "high pta denial rate wifi arbiter",
    "short_lsto": "short link supervision timeout",
    "min_interval": "minimum connection interval 7.5 ms",
    "a2dp_glitch": "a2dp audio glitch",
    "high_retx": "retransmission spike",
    "throughput_drop": "throughput drop",
    "crash": "firmware assert crash",
    "null_deref": "null pointer dereference",
    "large_write": "large 512 byte attribute write",
    "mic_failure": "mic failure encrypted link",
    "conn_fail": "connection failed to be established",
}


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower().replace("-", " "))


def signature(p: Mapping) -> frozenset[str]:
    """Failure signature tags from a facts-like mapping (a FailureFacts dump or a ticket profile)."""
    th = config.SIGNATURE_THRESHOLDS
    s = {f"sub:{p['subsystem']}"}
    code = p.get("hci_status_code")
    if code and code != "0x00":
        s.add(f"hci:{code}")
    if p.get("assert_location"):
        s.add("assert:" + p["assert_location"].split(":")[0])
    if (p.get("pta_denials_per_s") or 0) >= th["pta_high"]:
        s.add("pta_high")
    if p.get("rssi_dbm") is not None and p["rssi_dbm"] <= th["low_rssi"]:
        s.add("low_rssi")
    if p.get("supervision_timeout_ms") is not None and p["supervision_timeout_ms"] <= th["short_lsto_ms"]:
        s.add("short_lsto")
    if p.get("conn_interval_ms") is not None and 0 < p["conn_interval_ms"] <= th["min_interval_ms"]:
        s.add("min_interval")
    if (p.get("retransmissions") or 0) >= th["high_retx"]:
        s.add("high_retx")
    if p.get("throughput_kbps") is not None and p["throughput_kbps"] <= th["throughput_drop_kbps"]:
        s.add("throughput_drop")
    for tag in (p.get("symptom") or "").split(","):
        if tag:
            s.add(tag)
    return frozenset(s)


def profile_text(p: Mapping) -> str:
    """Searchable text for a facts-like mapping, built from the signature so both sides share vocabulary."""
    parts = [p["subsystem"].replace("_", " ").lower()]
    if p.get("hci_status_code") and p["hci_status_code"] != "0x00":
        parts.append(f"hci status {p['hci_status_code'].lower()} {(p.get('hci_status_name') or '').lower()}")
    if p.get("assert_location"):
        f = p["assert_location"].split(":")[0]
        parts.append(f"assert {f} {f.rsplit('.', 1)[0]}")
    for tag in sorted(signature(p)):
        if tag in SYMPTOM_PHRASES:
            parts.append(SYMPTOM_PHRASES[tag])
        elif not tag.startswith(("sub:", "hci:", "assert:")):
            parts.append(tag.replace("_", " "))
    return " ".join(parts)


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if (a | b) else 0.0


@dataclass(frozen=True)
class KBHit:
    chunk: dict
    score: float  # raw BM25
    normalized: float  # 0..1, see config.BM25_NORMALISATION_SCALE


@dataclass(frozen=True)
class JiraHit:
    ticket: dict
    similarity: float
    signature_overlap: float
    text_cosine: float


def normalise_bm25(score: float) -> float:
    return 0.0 if score <= 0 else 1.0 - math.exp(-score / config.BM25_NORMALISATION_SCALE)


class Retriever:
    def __init__(self, data_dir: Path | None = None):
        self.chunks = load_kb_chunks(data_dir)
        self.tickets = load_json("jira_history.json", data_dir)
        self._kb_bm25 = BM25Okapi([tokenize(self._chunk_text(c)) for c in self.chunks]) if self.chunks else None
        self._ticket_docs = [tokenize(self._ticket_text(t)) for t in self.tickets]
        self._jira_bm25 = BM25Okapi(self._ticket_docs) if self.tickets else None

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _chunk_text(c: dict) -> str:
        return f"{c['title']} {c['text']} {c.get('keywords', '')} {c['chunk_id']}"

    @staticmethod
    def _ticket_text(t: dict) -> str:
        return f"{profile_text(t['profile'])} {t['summary']} {t['description']}"

    @cached_property
    def _idf(self) -> dict[str, float]:
        n = len(self._ticket_docs)
        df = Counter(tok for doc in self._ticket_docs for tok in set(doc))
        return {tok: math.log((1 + n) / (1 + c)) + 1.0 for tok, c in df.items()}

    def _tfidf(self, tokens: list[str]) -> dict[str, float]:
        tf = Counter(tokens)
        return {t: (1 + math.log(c)) * self._idf.get(t, math.log(1 + len(self._ticket_docs)) + 1.0) for t, c in tf.items()}

    @staticmethod
    def _cos(a: dict[str, float], b: dict[str, float]) -> float:
        num = sum(v * b.get(k, 0.0) for k, v in a.items())
        den = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
        return num / den if den else 0.0

    # ------------------------------------------------------------------ KB
    @staticmethod
    def kb_query(p: Mapping) -> str:
        extra = []
        if p.get("supervision_timeout_ms") is not None:
            extra.append("supervision timeout connection interval latency")
        if p.get("rssi_dbm") is not None:
            extra.append("rssi receiver sensitivity")
        if (p.get("pta_denials_per_s") or 0) > 0:
            extra.append("pta packet traffic arbitration wifi coexistence denials")
        if p.get("assert_location"):
            extra.append("attribute write buffer ATT MTU assert")
        return profile_text(p) + " " + " ".join(extra)

    def search_kb(self, query: str, k: int = config.KB_TOP_K) -> list[KBHit]:
        if not self._kb_bm25:
            return []
        scores = self._kb_bm25.get_scores(tokenize(query))
        order = sorted(range(len(scores)), key=lambda i: (-scores[i], self.chunks[i]["chunk_id"]))[:k]
        return [KBHit(self.chunks[i], float(scores[i]), normalise_bm25(float(scores[i]))) for i in order if scores[i] > 0]

    def chunk_by_id(self, chunk_id: str) -> dict | None:
        return next((c for c in self.chunks if c["chunk_id"] == chunk_id), None)

    # ------------------------------------------------------------------ Jira
    def search_jira(self, p: Mapping, k: int = 3) -> list[JiraHit]:
        """BM25 shortlist (config.JIRA_SHORTLIST_K) over the ticket text, then hybrid similarity on the shortlist."""
        if not self._jira_bm25:
            return []
        q_tokens = tokenize(profile_text(p))
        bm = self._jira_bm25.get_scores(q_tokens)
        short = sorted(range(len(bm)), key=lambda i: (-bm[i], self.tickets[i]["jira_id"]))[: config.JIRA_SHORTLIST_K]
        qv = self._tfidf(q_tokens)
        sig_q = signature(p)
        w = config.SIMILARITY_WEIGHTS
        hits = []
        for i in short:
            t = self.tickets[i]
            overlap = jaccard(sig_q, signature(t["profile"]))
            cos = self._cos(qv, self._tfidf(self._ticket_docs[i]))
            hits.append(JiraHit(t, round(w["signature"] * overlap + w["text"] * cos, 4), overlap, cos))
        hits.sort(key=lambda h: (-h.similarity, h.ticket["jira_id"]))
        return hits[:k]


def classify_similarity(top: float | None) -> str:
    """Design 4.2 thresholds. Returns the Classification value as a string."""
    if top is None or top < config.AMBIGUOUS_MIN_SIMILARITY:
        return "NEW_DEFECT"
    if top >= config.DUPLICATE_MIN_SIMILARITY:
        return "DUPLICATE"
    return "AMBIGUOUS"
