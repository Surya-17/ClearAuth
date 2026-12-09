import asyncio
import json
from pathlib import Path

import pytest

from app import graph, letter, llm
from app.criteria import evaluate, find_mentions
from app.fhir import Chart

CASES = Path(__file__).resolve().parents[2] / "data" / "cases"
EXPECTED = {
    "case-cpap-ready": "approve_ready",
    "case-cpap-missing": "missing_docs",
    "case-oxygen-ready": "approve_ready",
    "case-mri-early": "not_met",
    "case-knee-bmi": "not_met",
    "case-glp1-ready": "approve_ready",
}


def load(cid):
    return json.loads((CASES / f"{cid}.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)


@pytest.mark.parametrize("cid,outcome", EXPECTED.items())
def test_case_outcomes_and_grounding(cid, outcome):
    c = load(cid)
    out = graph.run(c["bundle"], c["request_date"])
    assert out["decision"]["outcome"] == outcome
    assert out["draft"]["grounding"]["ok"], out["draft"]["grounding"]
    for r in out["results"]:
        if r["status"] != "insufficient":
            assert r["evidence"], f"{r['id']} has a status but no evidence"


def test_negation_detection():
    text = "She denies saddle anesthesia, no fever, and no unexplained weight loss. Reports fever since Tuesday."
    hits = find_mentions(text, ["saddle anesthesia", "fever", "unexplained weight loss"])
    by = {(h["pattern"], h["negated"]) for h in hits}
    assert ("saddle anesthesia", True) in by
    assert ("unexplained weight loss", True) in by
    assert ("fever", True) in by and ("fever", False) in by
    assert find_mentions("No chest pain but has fever.", ["fever"])[0]["negated"] is False


def test_mri_red_flags_are_negated_not_met():
    c = load("case-mri-early")
    out = graph.run(c["bundle"], c["request_date"])
    red = out["results"][1]["children"][0]
    assert red["status"] == "not_met" and "negated" in red["reason"]


def test_addendum_fixes_missing_documentation():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as cl:
        base = cl.post("/api/review/sync", json={"case_id": "case-cpap-missing"}).json()
        assert base["decision"]["outcome"] == "missing_docs"
        fixed = cl.post("/api/review/sync", json={"case_id": "case-cpap-missing", "extra_notes": [
            {"title": "Sleep symptoms", "text": "Patient reports excessive daytime sleepiness, Epworth 13."}]}).json()
        assert fixed["decision"]["outcome"] == "approve_ready"
        assert fixed["draft"]["kind"] == "letter"


def test_llm_judge_rejects_unverifiable_quote(monkeypatch):
    c = load("case-cpap-missing")
    ch = Chart(c["bundle"], c["request_date"])
    check = {"type": "note", "label": "Documented OSA symptoms", "patterns": ["daytime sleepiness"]}
    note_id = ch.notes()[0]["id"]
    audit = []
    monkeypatch.setattr(llm, "chat", lambda *a, **k: json.dumps({"status": "met", "note_id": note_id, "quote": "Patient has severe daytime sleepiness."}))
    r = evaluate(check, ch, llm.make_note_judge({"model": "x"}, audit))
    assert r["status"] == "insufficient" and r["method"] == "pattern"   # hallucinated quote -> fallback
    assert audit[0]["accepted"] is False

    audit.clear()
    real = "41-year-old woman with habitual snoring."
    monkeypatch.setattr(llm, "chat", lambda *a, **k: json.dumps({"status": "met", "note_id": note_id, "quote": real}))
    r = evaluate(check, ch, llm.make_note_judge({"model": "x"}, audit))
    assert r["method"] == "llm" and audit[0]["accepted"] is True


def test_grounding_check():
    src = "Apnea-hypopnea index: 22.4 events/h on 2026-10-20"
    assert letter.grounding_check("AHI 22.4 [C2]", src)["ok"]
    bad = letter.grounding_check("AHI 31 events/h [C2]", src)
    assert not bad["ok"] and bad["unsupported"] == ["31"]
    assert not letter.grounding_check("AHI 22.4", src)["ok"]  # no citation


def test_api_streams_review():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as cl:
        assert cl.get("/health").json()["cases"] == 6
        assert len(cl.get("/api/cases").json()) == 6
        assert cl.get("/api/policies/cpap-osa").json()["criteria"]
        assert cl.get("/api/policies/search", params={"q": "BMI joint replacement"}).json()[0]["policy_id"] == "total-knee"
        r = cl.post("/api/review", json={"case_id": "case-oxygen-ready"})
        nodes = [l.split('"node": "')[1].split('"')[0] for l in r.text.splitlines() if l.startswith("data:") and '"node"' in l]
        assert nodes == ["intake", "retrieve_policy", "gather_evidence", "evaluate", "decide", "draft"]
        assert "event: done" in r.text
        assert cl.post("/api/review", json={"bundle": {"resourceType": "Patient"}}).status_code == 422


def test_mcp_server_tools():
    import mcp_server

    tools = asyncio.run(mcp_server.server.list_tools())
    assert {t.name for t in tools} >= {"list_cases", "list_policies", "search_policies", "review_case"}
    out = mcp_server.review_case("case-cpap-missing", "Reports excessive daytime sleepiness.")
    assert out["decision"]["outcome"] == "approve_ready" and out["grounded"]
