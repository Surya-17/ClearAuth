"""Submission drafts: a letter of medical necessity (all criteria met) or a gap report.

Every claim cites a criterion [C#] backed by FHIR resources, and a grounding check
rejects LLM drafts that contain numbers absent from the evidence.
"""
from __future__ import annotations

import re

from . import llm

_NUM = re.compile(r"(?<![A-Za-z0-9.])\d+(?:\.\d+)?")


def evidence_text(results: list[dict]) -> str:
    return " ".join(e["text"] + " " + r["reason"] for r in results for e in r["evidence"]) + " " + " ".join(r["reason"] for r in results)


def grounding_check(text: str, allowed_source: str) -> dict:
    allowed = set(_NUM.findall(allowed_source))
    body = re.sub(r"\[C\d+\]", "", text)
    unsupported = sorted({n for n in _NUM.findall(body) if n not in allowed})
    cites = len(re.findall(r"\[C\d+\]", text))
    return {"ok": not unsupported and cites > 0, "unsupported": unsupported, "citations": cites}


def template_letter(ctx: dict) -> str:
    p, s, pol, results = ctx["patient"], ctx["service"], ctx["policy"], ctx["results"]
    lines = [
        "To: Utilization Management",
        f"Re: Prior authorization for {s['display']} ({s['code']})",
        f"Member: {p['name']}, DOB {p['birthDate']}",
        f"Policy: {pol['title']} (v{pol['version']})",
        "",
        f"I am requesting authorization of {s['display']} for {p['name']} for {s['reason'].lower() or 'the documented indication'}. "
        f"The request meets each criterion of the policy:",
        "",
    ]
    for r in results:
        ev = "; ".join(e["text"] for e in r["evidence"][:2]) or r["reason"]
        lines.append(f"- {r['text']} (policy §{r['section']}) [{r['id']}]: {ev}.")
    lines += ["", "Supporting records are attached. Please contact my office with any questions.", "", f"{s['requester']}"]
    return "\n".join(lines)


def gap_report(ctx: dict) -> str:
    s, results = ctx["service"], ctx["results"]
    lines = [f"Pre-submission review for {s['display']} ({s['code']}): not ready to submit.", ""]
    for r in results:
        if r["status"] == "met":
            continue
        what = "Criterion not met" if r["status"] == "not_met" else "Documentation needed"
        lines.append(f"- {what}: {r['text']} (policy §{r['section']}) [{r['id']}]. Finding: {r['reason']}.")
    lines += ["", "Met criteria: " + (", ".join(f"[{r['id']}]" for r in results if r["status"] == "met") or "none") + "."]
    return "\n".join(lines)


def draft(ctx: dict, outcome: str) -> dict:
    source = (evidence_text(ctx["results"]) + f" {ctx['policy']['version']} {ctx['service']['code']} {ctx['patient']['birthDate']} "
              + " ".join(f"{r['section']} {r['text']}" for r in ctx["results"]))
    if outcome != "approve_ready":
        text = gap_report(ctx)
        return {"kind": "gap_report", "text": text, "source": "template", "grounding": grounding_check(text, source + " " + text)}
    fallback = template_letter(ctx)
    cfg = llm.config()
    if not cfg:
        return {"kind": "letter", "text": fallback, "source": "template", "grounding": grounding_check(fallback, source)}
    crit = "\n".join(f"[{r['id']}] {r['text']} — evidence: " + "; ".join(e["text"] for e in r["evidence"]) for r in ctx["results"])
    prompt = (
        "Draft a concise letter of medical necessity for a prior authorization (under 220 words). "
        "Cite each criterion like [C1]. Use only facts and numbers from the evidence below; do not add diagnoses, dates, or values.\n\n"
        f"Member: {ctx['patient']['name']}, DOB {ctx['patient']['birthDate']}\nService: {ctx['service']['display']} ({ctx['service']['code']})\n"
        f"Policy: {ctx['policy']['title']} v{ctx['policy']['version']}\nRequester: {ctx['service']['requester']}\n\nCriteria and evidence:\n{crit}"
    )
    try:
        text = llm.chat(cfg, prompt)
    except Exception as e:
        return {"kind": "letter", "text": fallback, "source": "template", "note": f"LLM unavailable ({type(e).__name__})",
                "grounding": grounding_check(fallback, source)}
    g = grounding_check(text, source)
    if not g["ok"]:
        return {"kind": "letter", "text": fallback, "source": "template", "grounding": grounding_check(fallback, source),
                "note": f"LLM draft rejected (unsupported numbers: {', '.join(g['unsupported']) or 'none'}; citations: {g['citations']})"}
    return {"kind": "letter", "text": text, "source": f"llm:{cfg['model']}", "grounding": g}
