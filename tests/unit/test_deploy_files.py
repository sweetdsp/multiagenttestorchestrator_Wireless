import re
import tomllib

from src import config


def _names(specs):
    return sorted(re.split(r"[<>=!~ ]", s, maxsplit=1)[0].lower().replace("-", "_") for s in specs)


def test_requirements_txt_matches_pyproject():
    py = tomllib.loads((config.ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
    req = [ln.strip() for ln in (config.ROOT / "requirements.txt").read_text().splitlines() if ln.strip() and not ln.startswith("#")]
    assert _names(req) == _names(py)
    assert sorted(req) == sorted(py)


def test_streamlit_entrypoint_and_no_committed_secrets():
    assert (config.ROOT / "app" / "Home.py").exists()
    assert not (config.ROOT / ".streamlit" / "secrets.toml").exists()
    assert "secrets.toml" in (config.ROOT / ".gitignore").read_text()
