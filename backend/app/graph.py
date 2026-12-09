"""The review agent as a LangGraph state machine.

intake → retrieve_policy → gather_evidence → evaluate → decide → draft
Each node appends a trace entry (what it did, which tools it called) that the UI
streams live. Routing is deterministic: an unmatched service short-circuits to END.
"""
from __future__ import annotations

import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from . import letter, llm, policies
from .criteria import decide as decide_outcome
from .criteria import evaluate as eval_check
from .fhir import Chart


class ReviewState(TypedDict, total=False):
    bundle: dict
    as_of: str
    patient: dict
    service: dict
    policy: dict | None
    context: list[dict]
    tool_calls: list[dict]
    results: list[dict]
    decision: dict
    draft: dict
    llm_audit: list[dict]
    trace: Annotated[list[dict], operator.add]


def _chart(s: ReviewState) -> Chart:
    return Chart(s["bundle"], s["as_of"])


def intake(s: ReviewState) -> dict:
    ch = _chart(s)
    svc = ch.service()
    pt = {"name": ch.patient_name, "birthDate": ch.patient.get("birthDate"), "age": ch.age, "gender": ch.patient.get("gender")}
    counts = {t: len(ch.of(t)) for t in ["Condition", "Observation", "MedicationStatement", "Procedure", "DocumentReference"]}
    return {"patient": pt, "service": svc,
            "trace": [{"node": "intake", "title": "Parsed FHIR bundle",
                       "detail": f"{pt['name']} ({pt['age']}) · requesting {svc['display']} ({svc['code']}) · "
                                 + ", ".join(f"{v} {k}" for k, v in counts.items() if v)}]}


def retrieve_policy(s: ReviewState) -> dict:
    svc = s["service"]
    pol = policies.for_service(svc["code"])
    if not pol:
        return {"policy": None, "trace": [{"node": "retrieve_policy", "title": "No policy found", "detail": f"No policy covers code {svc['code']}"}]}
    ctx = policies.search(f"{svc['display']} {svc['reason']}", k=3, policy_id=pol["id"])
    return {"policy": pol, "context": ctx,
            "trace": [{"node": "retrieve_policy", "title": f"Matched policy: {pol['title']}",
                       "detail": f"service code {svc['code']} → {pol['id']} v{pol['version']}; {len(pol['criteria'])} criteria; "
                                 f"top sections: {', '.join('§' + c['id'] for c in ctx)}",
                       "tools": [f"policies.for_service('{svc['code']}')", f"policies.search('{svc['display']}')"]}]}


def _tools_for(check: dict) -> list[str]:
    t = check["type"]
    if t in ("any_of", "all_of"):
        return [x for c in check["checks"] for x in _tools_for(c)]
    return {
        "condition": [f"get_conditions({check.get('codes')})"],
        "condition_duration": [f"get_conditions({check.get('codes')})"],
        "observation": [f"get_observations('{check.get('code')}')"],
        "medication": [f"get_medications({check.get('codes')})"],
        "procedure": [f"get_procedures({check.get('codes')})"],
        "age": ["get_patient()"],
        "note": ["search_notes(" + ", ".join(repr(p) for p in check.get("patterns", [])[:3]) + ", …)"],
    }[t]


def gather_evidence(s: ReviewState) -> dict:
    calls = [{"criterion": c["id"], "tools": sorted(set(_tools_for(c["check"])))} for c in s["policy"]["criteria"]]
    n = sum(len(c["tools"]) for c in calls)
    return {"tool_calls": calls,
            "trace": [{"node": "gather_evidence", "title": f"Queried the chart with {n} tool calls", "detail": "one evidence plan per criterion",
                       "tools": [f"{c['criterion']}: {t}" for c in calls for t in c["tools"]]}]}


def evaluate(s: ReviewState) -> dict:
    ch = _chart(s)
    cfg = llm.config()
    audit: list = []
    judge = llm.make_note_judge(cfg, audit) if cfg else None
    results = []
    for c in s["policy"]["criteria"]:
        r = eval_check(c["check"], ch, judge)
        results.append({"id": c["id"], "text": c["text"], "section": c["section"], **r})
    tally = {k: sum(r["status"] == k for r in results) for k in ("met", "not_met", "insufficient")}
    return {"results": results, "llm_audit": audit,
            "trace": [{"node": "evaluate", "title": "Evaluated criteria",
                       "detail": f"{tally['met']} met · {tally['not_met']} not met · {tally['insufficient']} need documentation"
                                 + (f" · note criteria judged by LLM ({sum(a['accepted'] for a in audit)}/{len(audit)} verdicts passed quote check)" if audit else " · note criteria via negation-aware matching")}]}


def decide(s: ReviewState) -> dict:
    d = decide_outcome(s["results"])
    return {"decision": d, "trace": [{"node": "decide", "title": d["headline"], "detail": "; ".join(d["detail"]) or "no gaps"}]}


def draft(s: ReviewState) -> dict:
    d = letter.draft({"patient": s["patient"], "service": s["service"], "policy": s["policy"], "results": s["results"]}, s["decision"]["outcome"])
    g = d["grounding"]
    return {"draft": d, "trace": [{"node": "draft", "title": "Drafted letter of medical necessity" if d["kind"] == "letter" else "Drafted gap report",
                                   "detail": f"source {d['source']} · grounding {'passed' if g['ok'] else 'FAILED'} ({g['citations']} citations)"
                                             + (f" · {d['note']}" if d.get("note") else "")}]}


def _route(s: ReviewState) -> str:
    return "gather_evidence" if s.get("policy") else END


def build():
    g = StateGraph(ReviewState)
    for name, fn in [("intake", intake), ("retrieve_policy", retrieve_policy), ("gather_evidence", gather_evidence),
                     ("evaluate", evaluate), ("decide", decide), ("draft", draft)]:
        g.add_node(name, fn)
    g.add_edge(START, "intake")
    g.add_edge("intake", "retrieve_policy")
    g.add_conditional_edges("retrieve_policy", _route, ["gather_evidence", END])
    g.add_edge("gather_evidence", "evaluate")
    g.add_edge("evaluate", "decide")
    g.add_edge("decide", "draft")
    g.add_edge("draft", END)
    return g.compile()


GRAPH = build()


def run(bundle: dict, as_of: str) -> dict:
    return GRAPH.invoke({"bundle": bundle, "as_of": as_of, "trace": []})


def stream(bundle: dict, as_of: str):
    """Yield (node, update) pairs as each node finishes."""
    for chunk in GRAPH.stream({"bundle": bundle, "as_of": as_of, "trace": []}, stream_mode="updates"):
        for node, update in chunk.items():
            yield node, update
