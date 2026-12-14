import json

from src import config


def test_web_export_has_every_pr_and_gates():
    d = json.loads((config.ROOT / "web" / "data.json").read_text())
    expected = {p.name for p in config.SAMPLE_PR_DIR.glob("PR-*")} | {p.name for p in (config.DATA_DIR / "eval_prs").glob("PR-E*")}
    assert set(d["prs"]) == expected and d["default_pr"] in expected
    assert len(d["gates"]) == 5 and all(g["passed"] for g in d["gates"])
    p102 = d["prs"]["PR-102"]
    assert p102["plan"]["selected"] == 214 and p102["outcomes"][0]["classification"] == "DUPLICATE"
    assert d["prs"]["PR-103"]["outcomes"][0]["gate_status"] == "NEEDS_ENGINEER_TRIAGE"
    assert "/tmp/" not in json.dumps(d)  # no machine-specific paths


def test_vercel_config_is_static():
    v = json.loads((config.ROOT / "web" / "vercel.json").read_text())
    assert v["framework"] is None and v["buildCommand"] is None
