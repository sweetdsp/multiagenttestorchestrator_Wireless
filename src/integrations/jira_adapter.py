"""Jira adapters. Nothing is ever filed automatically: both adapters refuse anything that did not pass the verifier
(`READY_FOR_FILING` with an approved ticket) and the live adapter additionally requires an explicit `confirmed=True`,
which only the dashboard's "File to Jira" button passes.

MockJiraAdapter (default, used by all tests) writes runs/jira_outbox/*.json.
JiraCloudAdapter posts to POST /rest/api/3/issue (Jira Cloud REST API v3) with email + API token.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from src import config
from src.schemas import DraftJiraTicket, GateStatus, VerifiedTriageResult


class NotApprovedError(Exception):
    """Raised when asked to file something the verifier did not approve."""


class JiraError(Exception):
    pass


@dataclass
class FiledIssue:
    key: str
    url: str
    adapter: str  # mock | cloud
    path: str | None = None  # outbox file for the mock adapter
    linked_to: str | None = None


def _approved(v: VerifiedTriageResult) -> DraftJiraTicket:
    if v.gate_status != GateStatus.READY_FOR_FILING or v.approved_ticket is None:
        raise NotApprovedError("Only READY_FOR_FILING tickets can be filed: "
                               + ("; ".join(v.violation_reasons) or "no approved ticket"))
    return v.approved_ticket


class MockJiraAdapter:
    name = "mock"

    def __init__(self, outbox: Path | None = None):
        self.outbox = Path(outbox) if outbox else config.RUNS_DIR / "jira_outbox"

    def file(self, v: VerifiedTriageResult, *, pr_id: str = "PR", test_id: str = "test", confirmed: bool = True) -> FiledIssue:
        t = _approved(v)
        self.outbox.mkdir(parents=True, exist_ok=True)
        n = len(list(self.outbox.glob("*.json"))) + 1
        key = f"MOCK-{n}"
        path = self.outbox / f"{key}_{pr_id}_{test_id}.json"
        path.write_text(json.dumps({"key": key, "pr_id": pr_id, "test_id": test_id, "ticket": t.model_dump(mode="json"),
                                    "gate": v.model_dump(mode="json", include={"gate_status", "confidence", "classification"})}, indent=1))
        return FiledIssue(key, f"file://{path}", self.name, str(path), t.linked_issue_id)


def to_adf(t: DraftJiraTicket) -> dict:
    """Atlassian Document Format body for the issue description (REST API v3 requires ADF, not plain text)."""

    def para(text: str) -> dict:
        return {"type": "paragraph", "content": [{"type": "text", "text": text}]}

    content: list[dict] = [para(line) for line in t.evidence_block.splitlines() if line.strip()]
    content.append({"type": "heading", "attrs": {"level": 3}, "content": [{"type": "text", "text": "Steps to reproduce"}]})
    content.append({"type": "orderedList", "content": [{"type": "listItem", "content": [para(s)]} for s in t.repro_steps]})
    content.append(para(f"Component (suggested): {t.component}. Severity: {t.severity}. Filed by the Wireless QA Intelligence Platform "
                        "after guardrail verification; synthetic demo data."))
    return {"type": "doc", "version": 1, "content": content}


class JiraCloudAdapter:
    name = "cloud"

    def __init__(self, settings: dict[str, str] | None = None, http: Any = requests):
        self.s = settings or config.jira_settings()
        self.http = http

    @property
    def configured(self) -> bool:
        return all(self.s.get(k) for k in ("base_url", "email", "token", "project"))

    def _auth(self):
        return (self.s["email"], self.s["token"])

    def file(self, v: VerifiedTriageResult, *, pr_id: str = "PR", test_id: str = "test", confirmed: bool = False) -> FiledIssue:
        t = _approved(v)
        if not confirmed:
            raise NotApprovedError("Live Jira filing needs an explicit click on 'File to Jira'.")
        if not self.configured:
            raise JiraError("JIRA_BASE_URL, JIRA_EMAIL, JIRA_API_TOKEN and JIRA_PROJECT_KEY must all be set.")
        body = {"fields": {
            "project": {"key": self.s["project"]},
            "summary": t.summary[:250],
            "issuetype": {"name": self.s.get("issue_type") or "Bug"},
            "priority": {"name": config.PRIORITY_TO_JIRA.get(t.priority, "Medium")},
            "labels": ["wireless-qa-platform", t.component, pr_id],
            "description": to_adf(t),
        }}
        base = self.s["base_url"].rstrip("/")
        r = self.http.post(f"{base}/rest/api/3/issue", json=body, auth=self._auth(), timeout=config.LLM_TIMEOUT_S,
                           headers={"Accept": "application/json"})
        if r.status_code not in (200, 201):
            raise JiraError(f"Jira returned HTTP {r.status_code}: {str(r.text)[:300]}")
        key = r.json()["key"]
        if t.linked_issue_id:
            lr = self.http.post(f"{base}/rest/api/3/issueLink", auth=self._auth(), timeout=config.LLM_TIMEOUT_S,
                                json={"type": {"name": "Duplicate"}, "inwardIssue": {"key": key}, "outwardIssue": {"key": t.linked_issue_id}})
            if lr.status_code not in (200, 201):
                raise JiraError(f"Issue {key} was created but linking to {t.linked_issue_id} failed (HTTP {lr.status_code}).")
        return FiledIssue(key, f"{base}/browse/{key}", self.name, None, t.linked_issue_id)
