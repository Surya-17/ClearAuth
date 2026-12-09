"""ClearAuth API: prior-authorization review over FHIR, streamed as Server-Sent Events."""
from __future__ import annotations

import base64
import copy
import json
import time
from collections import defaultdict, deque
from datetime import date
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import graph, llm, policies
from .fhir import Chart

DATA = Path(__file__).resolve().parents[2] / "data"
app = FastAPI(title="ClearAuth", description="Prior-authorization copilot over FHIR. Synthetic data only.")


@lru_cache
def cases() -> dict[str, dict]:
    return {c["id"]: c for c in (json.loads(f.read_text(encoding="utf-8")) for f in sorted((DATA / "cases").glob("*.json")))}


def _case(cid: str) -> dict:
    c = cases().get(cid)
    if not c:
        raise HTTPException(404, "Unknown case")
    return c


_hits: dict[str, deque] = defaultdict(deque)


def limit(request: Request, n: int = 20, per: float = 60) -> None:
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    q, now = _hits[ip], time.monotonic()
    while q and now - q[0] > per:
        q.popleft()
    if len(q) >= n:
        raise HTTPException(429, "Too many reviews, try again in a minute", headers={"Retry-After": str(int(per))})
    q.append(now)


@app.get("/health")
def health():
    return {"status": "ok", "cases": len(cases()), "policies": len(policies.load_policies()), "llm": bool(llm.config())}


@app.get("/api/cases")
def list_cases():
    out = []
    for c in cases().values():
        ch = Chart(c["bundle"], c["request_date"])
        svc = ch.service()
        pol = policies.for_service(svc["code"])
        out.append({"id": c["id"], "title": c["title"], "summary": c["summary"], "patient": ch.patient_name, "age": ch.age,
                    "service": svc, "policy_id": pol["id"] if pol else None})
    return out


@app.get("/api/cases/{cid}")
def get_case(cid: str):
    c = _case(cid)
    ch = Chart(c["bundle"], c["request_date"])
    return {**{k: c[k] for k in ("id", "title", "summary", "request_date")}, "bundle": c["bundle"], "notes": ch.notes(),
            "patient": {"name": ch.patient_name, "age": ch.age, "gender": ch.patient.get("gender"), "birthDate": ch.patient.get("birthDate")},
            "service": ch.service()}


@app.get("/api/policies")
def list_policies():
    return [{k: p[k] for k in ("id", "title", "version", "payer", "based_on", "services")} | {"criteria": len(p["criteria"])}
            for p in policies.load_policies().values()]


@app.get("/api/policies/search")
def search_policies(q: str, k: int = 6):
    return policies.search(q, k=min(k, 20))


@app.get("/api/policies/{pid}")
def get_policy(pid: str):
    p = policies.load_policies().get(pid)
    if not p:
        raise HTTPException(404, "Unknown policy")
    return p


class ExtraNote(BaseModel):
    title: str = Field("Addendum", max_length=120)
    text: str = Field(..., min_length=3, max_length=5000)


class ReviewRequest(BaseModel):
    case_id: str | None = None
    bundle: dict | None = None
    as_of: str | None = None
    extra_notes: list[ExtraNote] = Field(default_factory=list, max_length=5)


def _prepare(body: ReviewRequest) -> tuple[dict, str]:
    if body.case_id:
        c = _case(body.case_id)
        bundle, as_of = copy.deepcopy(c["bundle"]), c["request_date"]
    elif body.bundle:
        if len(json.dumps(body.bundle)) > 1_000_000:
            raise HTTPException(413, "Bundle too large (1 MB max)")
        bundle, as_of = copy.deepcopy(body.bundle), body.as_of or date.today().isoformat()
    else:
        raise HTTPException(422, "Provide case_id or bundle")
    try:
        ch = Chart(bundle, as_of)
        ch.patient, ch.service()
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(422, f"Invalid bundle: {e}")
    pid = ch.patient["id"]
    for i, n in enumerate(body.extra_notes):
        bundle.setdefault("entry", []).append({"resource": {
            "resourceType": "DocumentReference", "id": f"addendum-{i + 1}", "status": "current", "type": {"text": n.title},
            "date": as_of, "author": [{"display": "Added in ClearAuth"}], "subject": {"reference": f"Patient/{pid}"},
            "content": [{"attachment": {"contentType": "text/plain", "data": base64.b64encode(n.text.encode()).decode()}}]}})
    return bundle, as_of


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@app.post("/api/review")
def review(body: ReviewRequest, request: Request):
    """Run the review agent; stream each LangGraph node's update as an SSE event."""
    limit(request)
    bundle, as_of = _prepare(body)

    def events():
        final: dict = {}
        try:
            for node, update in graph.stream(bundle, as_of):
                final.update({k: v for k, v in update.items() if k != "trace"})
                payload = {k: v for k, v in update.items() if k in ("trace", "results", "decision", "draft", "policy", "service", "patient", "llm_audit")}
                yield _sse("step", {"node": node, **payload})
            yield _sse("done", {"outcome": final.get("decision", {}).get("outcome", "no_policy")})
        except Exception as e:  # surface failures to the client instead of a broken stream
            yield _sse("error", {"message": f"{type(e).__name__}: {e}"})

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.post("/api/review/sync")
def review_sync(body: ReviewRequest, request: Request):
    """Same review, returned as one JSON object (for scripts and the MCP server)."""
    limit(request)
    bundle, as_of = _prepare(body)
    out = graph.run(bundle, as_of)
    return {k: out.get(k) for k in ("patient", "service", "results", "decision", "draft", "trace", "llm_audit")} | {"policy_id": (out.get("policy") or {}).get("id")}


DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = DIST / path
        return FileResponse(f if path and f.is_file() else DIST / "index.html")
