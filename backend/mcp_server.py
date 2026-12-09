"""ClearAuth as an MCP server, so an assistant (e.g. Claude Desktop) can review prior-auth cases.

Run:  python mcp_server.py            (stdio transport)
Claude Desktop config:
  {"mcpServers": {"clearauth": {"command": "<path>/.venv/Scripts/python", "args": ["<path>/backend/mcp_server.py"]}}}
"""
from __future__ import annotations

import base64
import copy
import json
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from app import graph, policies

DATA = Path(__file__).resolve().parents[1] / "data"
server = MCPServer("clearauth", instructions="Prior-authorization review over synthetic FHIR cases and illustrative policies.")


def _cases() -> dict[str, dict]:
    return {c["id"]: c for c in (json.loads(f.read_text(encoding="utf-8")) for f in sorted((DATA / "cases").glob("*.json")))}


@server.tool()
def list_cases() -> list[dict]:
    """List the synthetic prior-authorization cases (id, title, summary)."""
    return [{"id": c["id"], "title": c["title"], "summary": c["summary"]} for c in _cases().values()]


@server.tool()
def list_policies() -> list[dict]:
    """List coverage policies with the service codes they cover."""
    return [{"id": p["id"], "title": p["title"], "services": p["services"]} for p in policies.load_policies().values()]


@server.tool()
def search_policies(query: str, k: int = 5) -> list[dict]:
    """BM25 search over policy sections. Returns policy id, section id, heading, text, and score."""
    return policies.search(query, k=k)


@server.tool()
def review_case(case_id: str, additional_note: str | None = None) -> dict:
    """Review a case against its policy. Optionally append a clinical note first (e.g. missing documentation).
    Returns per-criterion status with FHIR evidence, the decision, and a grounded letter or gap report."""
    c = _cases().get(case_id)
    if not c:
        return {"error": f"unknown case {case_id}"}
    bundle = copy.deepcopy(c["bundle"])
    if additional_note:
        pid = next(e["resource"]["id"] for e in bundle["entry"] if e["resource"]["resourceType"] == "Patient")
        bundle["entry"].append({"resource": {
            "resourceType": "DocumentReference", "id": "mcp-addendum", "status": "current", "type": {"text": "Addendum"},
            "date": c["request_date"], "subject": {"reference": f"Patient/{pid}"},
            "content": [{"attachment": {"contentType": "text/plain", "data": base64.b64encode(additional_note.encode()).decode()}}]}})
    out = graph.run(bundle, c["request_date"])
    return {
        "decision": out["decision"],
        "criteria": [{"id": r["id"], "text": r["text"], "status": r["status"], "reason": r["reason"],
                      "evidence": [e["ref"] for e in r["evidence"]]} for r in out["results"]],
        "draft": out["draft"]["text"],
        "grounded": out["draft"]["grounding"]["ok"],
    }


if __name__ == "__main__":
    server.run("stdio")
