"""Optional LLM layer (any OpenAI-compatible endpoint).

Two guarded uses:
  * note_judge: decide a free-text criterion from clinical notes. The model must
    return a quote; the quote must appear verbatim in the cited note or the
    verdict is discarded and the deterministic matcher is used instead.
  * draft_letter: write the medical-necessity letter; the caller grounding-checks it.
"""
from __future__ import annotations

import json
import os
import re

import httpx


def config() -> dict | None:
    key = os.getenv("LLM_API_KEY")
    if not key:
        return None
    return {
        "base_url": os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai").rstrip("/"),
        "model": os.getenv("LLM_MODEL", "gemini-3.1-flash-lite"),
        "key": key,
    }


def chat(cfg: dict, prompt: str, json_mode: bool = False) -> str:
    body = {"model": cfg["model"], "temperature": 0, "messages": [{"role": "user", "content": prompt}]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    r = httpx.post(f"{cfg['base_url']}/chat/completions", headers={"Authorization": f"Bearer {cfg['key']}"}, json=body, timeout=40)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower().strip("“”\"'")


def make_note_judge(cfg: dict, audit: list):
    def judge(check: dict, notes: list[dict]) -> dict | None:
        if not notes:
            return None
        corpus = "\n\n".join(f"[{n['id']}] {n['title']} ({n['date']}):\n{n['text']}" for n in notes)
        prompt = (
            "You review clinical notes for a prior-authorization criterion.\n"
            f"Criterion: {check.get('label')} (examples of what counts: {', '.join(check['patterns'])}).\n"
            "Answer in JSON: {\"status\": \"met\"|\"not_met\"|\"insufficient\", \"note_id\": \"...\", \"quote\": \"exact sentence copied from the note\"}.\n"
            "Use met only if the note affirms it; not_met if the note explicitly says it is absent; insufficient if not mentioned. "
            "The quote must be copied verbatim.\n\n" + corpus
        )
        try:
            v = json.loads(chat(cfg, prompt, json_mode=True))
        except Exception as e:  # provider/network/JSON errors -> deterministic fallback
            audit.append({"check": check.get("label"), "accepted": False, "why": f"LLM error: {type(e).__name__}"})
            return None
        note = next((n for n in notes if n["id"] == v.get("note_id")), None)
        status = v.get("status")
        quote = v.get("quote") or ""
        if status == "insufficient":
            audit.append({"check": check.get("label"), "accepted": True, "status": status})
            return {"status": "insufficient", "label": check.get("label"), "reason": "LLM: not documented in clinical notes", "evidence": [], "method": "llm"}
        if status not in ("met", "not_met") or not note or _norm(quote) not in _norm(note["text"]) or len(_norm(quote)) < 8:
            audit.append({"check": check.get("label"), "accepted": False, "why": "quote not found verbatim in the cited note"})
            return None
        audit.append({"check": check.get("label"), "accepted": True, "status": status})
        return {"status": status, "label": check.get("label"), "method": "llm",
                "reason": "LLM: " + ("documented in clinical notes" if status == "met" else "documented as absent"),
                "evidence": [{"ref": f"DocumentReference/{note['id']}", "text": f"“{quote.strip()}” ({note['title']}, {note['date']})"}]}

    return judge
