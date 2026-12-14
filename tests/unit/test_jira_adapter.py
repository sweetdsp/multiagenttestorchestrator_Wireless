import pytest

from src import config
from src.integrations.jira_adapter import (
    JiraCloudAdapter,
    JiraError,
    MockJiraAdapter,
    NotApprovedError,
    to_adf,
)
from src.orchestrator import PipelineOrchestrator


@pytest.fixture(scope="module")
def verified(tmp_path_factory):
    out = {}
    for pr in ("PR-101", "PR-102", "PR-103"):
        run = PipelineOrchestrator(runs_dir=tmp_path_factory.mktemp(pr)).run_pr_dir(config.SAMPLE_PR_DIR / pr)
        out[pr] = run.outcomes[0].verified
    return out


class FakeResp:
    def __init__(self, code, payload=None, text=""):
        self.status_code, self._p, self.text = code, payload or {}, text

    def json(self):
        return self._p


class FakeHttp:
    def __init__(self, responses):
        self.calls, self._r = [], list(responses)

    def post(self, url, **kw):
        self.calls.append((url, kw))
        return self._r.pop(0)


CFG = {"base_url": "https://demo.atlassian.net/", "email": "a@b.c", "token": "tok", "project": "WCONN", "issue_type": "Bug"}


def test_mock_writes_outbox_for_approved_only(tmp_path, verified):
    a = MockJiraAdapter(tmp_path)
    f = a.file(verified["PR-101"], pr_id="PR-101", test_id="TC_BLE_CONN_0412")
    assert f.key == "MOCK-1" and (tmp_path / "MOCK-1_PR-101_TC_BLE_CONN_0412.json").exists()
    with pytest.raises(NotApprovedError):
        a.file(verified["PR-103"])  # NEEDS_ENGINEER_TRIAGE


def test_cloud_posts_issue_v3_payload(verified):
    http = FakeHttp([FakeResp(201, {"key": "WCONN-501"})])
    f = JiraCloudAdapter(CFG, http).file(verified["PR-101"], pr_id="PR-101", confirmed=True)
    url, kw = http.calls[0]
    assert url == "https://demo.atlassian.net/rest/api/3/issue" and kw["auth"] == ("a@b.c", "tok")
    fields = kw["json"]["fields"]
    assert fields["project"] == {"key": "WCONN"} and fields["priority"] == {"name": "High"} and fields["issuetype"] == {"name": "Bug"}
    assert fields["description"]["type"] == "doc" and fields["description"]["version"] == 1
    assert f.key == "WCONN-501" and f.url.endswith("/browse/WCONN-501") and len(http.calls) == 1


def test_cloud_links_duplicates(verified):
    http = FakeHttp([FakeResp(201, {"key": "WCONN-502"}), FakeResp(201)])
    f = JiraCloudAdapter(CFG, http).file(verified["PR-102"], confirmed=True)
    assert f.linked_to == "WCONN-312"
    url, kw = http.calls[1]
    assert url.endswith("/rest/api/3/issueLink") and kw["json"]["outwardIssue"] == {"key": "WCONN-312"}


def test_cloud_requires_click_config_and_approval(verified):
    http = FakeHttp([])
    with pytest.raises(NotApprovedError):
        JiraCloudAdapter(CFG, http).file(verified["PR-101"], confirmed=False)  # no click
    with pytest.raises(NotApprovedError):
        JiraCloudAdapter(CFG, http).file(verified["PR-103"], confirmed=True)  # not approved
    with pytest.raises(JiraError):
        JiraCloudAdapter({**CFG, "token": ""}, http).file(verified["PR-101"], confirmed=True)  # not configured
    assert http.calls == []


def test_cloud_error_never_leaks_token(verified):
    http = FakeHttp([FakeResp(400, text='{"errors":{"priority":"bad"}}')])
    with pytest.raises(JiraError) as e:
        JiraCloudAdapter(CFG, http).file(verified["PR-101"], confirmed=True)
    assert "400" in str(e.value) and "tok" not in str(e.value)


def test_adf_has_steps_and_evidence(verified):
    adf = to_adf(verified["PR-101"].approved_ticket)
    kinds = [c["type"] for c in adf["content"]]
    assert "orderedList" in kinds and "heading" in kinds and kinds.count("paragraph") >= 5
