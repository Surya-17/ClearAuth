"""Policy library: load policy-as-code files, match a service, and BM25 search over sections."""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"
STOP = set("a an the and or of to in on for with at by from is are be must as this that any such may".split())


def _tok(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", s.lower()) if t not in STOP and len(t) > 1]


@lru_cache
def load_policies() -> dict[str, dict]:
    return {p["id"]: p for p in (json.loads(f.read_text(encoding="utf-8")) for f in sorted((DATA / "policies").glob("*.json")))}


def for_service(code: str) -> dict | None:
    return next((p for p in load_policies().values() if any(s["code"] == code for s in p["services"])), None)


@lru_cache
def _index():
    docs = [{"policy_id": p["id"], "policy": p["title"], **s} for p in load_policies().values() for s in p["sections"]]
    toks = [_tok(f"{d['policy']} {d['heading']} {d['text']}") for d in docs]
    df: dict[str, int] = {}
    for t in toks:
        for w in set(t):
            df[w] = df.get(w, 0) + 1
    avg = sum(map(len, toks)) / len(toks)
    return docs, toks, df, avg


def search(query: str, k: int = 5, policy_id: str | None = None) -> list[dict]:
    docs, toks, df, avg = _index()
    q = set(_tok(query))
    n = len(docs)
    scored = []
    for d, t in zip(docs, toks):
        if policy_id and d["policy_id"] != policy_id:
            continue
        s = 0.0
        for w in q:
            f = t.count(w)
            if f:
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                s += idf * f * 2.4 / (f + 1.4 * (0.25 + 0.75 * len(t) / avg))
        if s > 0:
            scored.append({**d, "score": round(s, 3)})
    return sorted(scored, key=lambda x: -x["score"])[:k]
