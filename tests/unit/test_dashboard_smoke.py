"""Phase 9 acceptance: every page loads without an exception (Streamlit's headless AppTest)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[2] / "app"
PAGES = [APP / "Home.py", *sorted((APP / "pages").glob("*.py"))]


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_page_loads(page):
    at = AppTest.from_file(str(page), default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]


def test_home_shows_pr102_duplicate():
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=60).run()
    text = " ".join(m.value for m in at.markdown)
    assert "DUPLICATE" in text and "READY_FOR_FILING" in text


def test_pr103_jira_button_disabled():
    at = AppTest.from_file(str(APP / "pages" / "3_Jira_Review.py"), default_timeout=60)
    at.session_state["pr_id"] = "PR-103"
    at.run()
    assert not at.exception
    assert all(b.disabled for b in at.button if b.label == "File to Jira")
