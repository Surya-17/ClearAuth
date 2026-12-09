"""Policy-as-code evaluator.

Each criterion carries a machine-checkable spec. Every check returns one of:
  met            the chart documents that the requirement is satisfied
  not_met        the chart documents that it is NOT satisfied
  insufficient   the chart doesn't contain what's needed to decide
plus the FHIR resources it relied on, so every status is traceable.
"""
from __future__ import annotations

import operator
import re
from typing import Callable

from .fhir import SENT, Chart

OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt}
NEGATIONS = {"no", "not", "denies", "denied", "without", "negative", "absent", "free", "never"}
TERMINATORS = {"but", "however", "although", "except", "though"}

NoteJudge = Callable[[dict, list[dict]], dict | None]


def _ev(chart: Chart, r: dict) -> dict:
    return {"ref": f"{r['resourceType']}/{r['id']}", "text": chart.summary(r)}


def find_mentions(text: str, patterns: list[str]) -> list[dict]:
    """Pattern hits with a light NegEx-style check: a negation cue within the five
    words before the hit, in the same sentence and not past a 'but'/'however', negates it."""
    hits = []
    for sentence in SENT.split(text):
        low = sentence.lower()
        for p in patterns:
            for m in re.finditer(re.escape(p.lower()), low):
                before = re.findall(r"[a-z']+", low[: m.start()])
                window = []
                for w in reversed(before[-5:]):
                    if w in TERMINATORS:
                        break
                    window.append(w)
                hits.append({"pattern": p, "sentence": sentence.strip(), "negated": any(w in NEGATIONS for w in window)})
    return hits


def evaluate(check: dict, chart: Chart, judge: NoteJudge | None = None) -> dict:
    t = check["type"]
    label = check.get("label", "")

    if t in ("any_of", "all_of"):
        kids = [evaluate(c, chart, judge) for c in check["checks"]]
        sts = [k["status"] for k in kids]
        if t == "any_of":
            status = "met" if "met" in sts else "insufficient" if "insufficient" in sts else "not_met"
        else:
            status = "not_met" if "not_met" in sts else "insufficient" if "insufficient" in sts else "met"
        evidence, seen = [], set()
        for k in kids:
            if k["status"] != status:
                continue
            for e in k["evidence"]:
                if e["ref"] not in seen:
                    seen.add(e["ref"])
                    evidence.append(e)
        reason = "; ".join(f"{k['label']}: {k['reason']}" for k in kids if k["status"] == status) or "see sub-checks"
        return {"status": status, "label": label or ("Any of" if t == "any_of" else "All of"), "reason": reason, "evidence": evidence, "children": kids}

    if t == "condition":
        found = chart.conditions(check["codes"])
        if found:
            return {"status": "met", "label": label or "Diagnosis", "reason": "documented diagnosis", "evidence": [_ev(chart, c) for c in found]}
        return {"status": "insufficient", "label": label or "Diagnosis", "reason": f"no condition coded {', '.join(check['codes'])}", "evidence": []}

    if t == "condition_duration":
        found = chart.conditions(check["codes"])
        if not found:
            return {"status": "insufficient", "label": label, "reason": "no matching condition with an onset date", "evidence": []}
        c = max(found, key=lambda c: chart.days_ago(c.get("onsetDateTime")) or 0)
        days = chart.days_ago(c.get("onsetDateTime")) or 0
        ok = days >= check["min_days"]
        return {"status": "met" if ok else "not_met", "label": label,
                "reason": f"onset {days} days before request (needs ≥ {check['min_days']})", "evidence": [_ev(chart, c)]}

    if t == "observation":
        obs = chart.observations(check["code"])
        if not obs:
            return {"status": "insufficient", "label": label, "reason": f"no {label or check['code']} result in the chart", "evidence": []}
        latest = obs[0]
        age = chart.days_ago(latest.get("effectiveDateTime"))
        if age is not None and age > check.get("within_days", 10**6):
            return {"status": "insufficient", "label": label, "evidence": [_ev(chart, latest)],
                    "reason": f"most recent result is {age} days old (needs within {check['within_days']})"}
        v = latest.get("valueQuantity", {}).get("value")
        ok = OPS[check["op"]](v, check["value"])
        return {"status": "met" if ok else "not_met", "label": label, "evidence": [_ev(chart, latest)],
                "reason": f"{v} {latest.get('valueQuantity', {}).get('unit', '')} (needs {check['op']} {check['value']})".replace("  ", " ")}

    if t == "medication":
        meds = chart.medications(check["codes"])
        if not meds:
            return {"status": "insufficient", "label": label, "reason": "no qualifying medication documented", "evidence": []}
        m = max(meds, key=chart.med_days)
        days = chart.med_days(m)
        ok = days >= check["min_days"]
        return {"status": "met" if ok else "not_met", "label": label, "evidence": [_ev(chart, m)],
                "reason": f"{days} days of therapy (needs ≥ {check['min_days']})"}

    if t == "procedure":
        procs = [p for p in chart.procedures(check["codes"]) if (chart.days_ago(p.get("performedDateTime")) or 0) <= check.get("within_days", 10**6)]
        if not procs:
            return {"status": "insufficient", "label": label, "reason": "no qualifying sessions documented", "evidence": []}
        ok = len(procs) >= check["min_count"]
        return {"status": "met" if ok else "not_met", "label": label, "evidence": [_ev(chart, p) for p in procs[:3]],
                "reason": f"{len(procs)} sessions in window (needs ≥ {check['min_count']})"}

    if t == "age":
        age = chart.age
        if age is None:
            return {"status": "insufficient", "label": label or "Age", "reason": "birth date missing", "evidence": []}
        ok = OPS[check["op"]](age, check["value"])
        return {"status": "met" if ok else "not_met", "label": label or "Age", "reason": f"age {age} (needs {check['op']} {check['value']})",
                "evidence": [_ev(chart, chart.patient)]}

    if t == "note":
        notes = chart.notes()
        if judge:
            verdict = judge(check, notes)
            if verdict:
                return verdict
        pos, neg = [], []
        for n in notes:
            for h in find_mentions(n["text"], check["patterns"]):
                (neg if h["negated"] else pos).append({"ref": f"DocumentReference/{n['id']}", "text": f"“{h['sentence']}” ({n['title']}, {n['date']})"})
        if pos:
            return {"status": "met", "label": label, "reason": "documented in clinical notes", "evidence": pos[:2], "method": "pattern"}
        if neg:
            return {"status": "not_met", "label": label, "reason": "explicitly documented as absent (negated)", "evidence": neg[:2], "method": "pattern"}
        return {"status": "insufficient", "label": label, "reason": "not documented in any clinical note", "evidence": [], "method": "pattern"}

    raise ValueError(f"Unknown check type {t}")


def decide(results: list[dict]) -> dict:
    not_met = [r for r in results if r["status"] == "not_met"]
    missing = [r for r in results if r["status"] == "insufficient"]
    if not_met:
        return {"outcome": "not_met", "headline": "Criteria not met: likely denial as submitted",
                "detail": [f"{r['id']}: {r['text']} ({r['reason']})" for r in not_met] + [f"{r['id']}: missing documentation ({r['reason']})" for r in missing]}
    if missing:
        return {"outcome": "missing_docs", "headline": "Missing documentation: add before submitting",
                "detail": [f"{r['id']}: {r['text']} ({r['reason']})" for r in missing]}
    return {"outcome": "approve_ready", "headline": "All criteria met: ready to submit", "detail": []}
