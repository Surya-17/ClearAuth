"""Read-only view over a FHIR R4 Bundle, with citable one-line summaries."""
from __future__ import annotations

import base64
import re
from datetime import date


def _d(s: str | None) -> date | None:
    return date.fromisoformat(s[:10]) if s else None


def _codes(concept: dict | None) -> list[str]:
    return [c.get("code") for c in (concept or {}).get("coding", []) if c.get("code")]


def _text(concept: dict | None) -> str:
    concept = concept or {}
    return concept.get("text") or next((c.get("display") for c in concept.get("coding", []) if c.get("display")), "")


class Chart:
    def __init__(self, bundle: dict, as_of: date | str):
        if bundle.get("resourceType") != "Bundle":
            raise ValueError("Expected a FHIR Bundle")
        self.as_of = _d(as_of) if isinstance(as_of, str) else as_of
        self.resources = [e["resource"] for e in bundle.get("entry", []) if "resource" in e]
        self.by_id = {r.get("id"): r for r in self.resources}

    def of(self, rtype: str) -> list[dict]:
        return [r for r in self.resources if r.get("resourceType") == rtype]

    # --- patient & request -------------------------------------------------------
    @property
    def patient(self) -> dict:
        pts = self.of("Patient")
        if not pts:
            raise ValueError("Bundle has no Patient")
        return pts[0]

    @property
    def patient_name(self) -> str:
        n = (self.patient.get("name") or [{}])[0]
        return " ".join([*n.get("given", []), n.get("family", "")]).strip()

    @property
    def age(self) -> int | None:
        b = _d(self.patient.get("birthDate"))
        if not b:
            return None
        a = self.as_of
        return a.year - b.year - ((a.month, a.day) < (b.month, b.day))

    @property
    def service_request(self) -> dict | None:
        srs = self.of("ServiceRequest")
        return srs[0] if srs else None

    def service(self) -> dict:
        sr = self.service_request
        if not sr:
            raise ValueError("Bundle has no ServiceRequest describing the requested service")
        coding = (sr.get("code", {}).get("coding") or [{}])[0]
        return {
            "id": sr.get("id"),
            "code": coding.get("code"),
            "display": _text(sr.get("code")),
            "reason": "; ".join(_text(r) for r in sr.get("reasonCode", [])),
            "requester": sr.get("requester", {}).get("display", ""),
            "date": sr.get("authoredOn"),
        }

    # --- clinical lookups --------------------------------------------------------
    def conditions(self, codes: list[str]) -> list[dict]:
        return [c for c in self.of("Condition") if set(_codes(c.get("code"))) & set(codes)]

    def observations(self, code: str) -> list[dict]:
        obs = [o for o in self.of("Observation") if code in _codes(o.get("code"))]
        return sorted(obs, key=lambda o: o.get("effectiveDateTime", ""), reverse=True)

    def medications(self, codes: list[str]) -> list[dict]:
        return [m for m in self.of("MedicationStatement") if set(_codes(m.get("medicationCodeableConcept"))) & set(codes)]

    def procedures(self, codes: list[str]) -> list[dict]:
        return [p for p in self.of("Procedure") if set(_codes(p.get("code"))) & set(codes) and p.get("status") == "completed"]

    def notes(self) -> list[dict]:
        out = []
        for d in self.of("DocumentReference"):
            for c in d.get("content", []):
                att = c.get("attachment", {})
                text = att.get("data")
                text = base64.b64decode(text).decode("utf-8", "replace") if text else att.get("text", "")
                out.append({"id": d.get("id"), "title": _text(d.get("type")) or "Note", "date": d.get("date", "")[:10],
                            "author": (d.get("author") or [{}])[0].get("display", ""), "text": text})
        return out

    def days_ago(self, s: str | None) -> int | None:
        d = _d(s)
        return (self.as_of - d).days if d else None

    def med_days(self, m: dict) -> int:
        p = m.get("effectivePeriod", {})
        start, end = _d(p.get("start")), _d(p.get("end")) or self.as_of
        return (min(end, self.as_of) - start).days if start else 0

    # --- citations ---------------------------------------------------------------
    def summary(self, r: dict) -> str:
        t = r.get("resourceType")
        if t == "Condition":
            return f"{_text(r.get('code'))} ({', '.join(_codes(r.get('code')))}), onset {r.get('onsetDateTime', '?')[:10]}"
        if t == "Observation":
            q = r.get("valueQuantity", {})
            return f"{_text(r.get('code'))}: {q.get('value')} {q.get('unit', '')} on {r.get('effectiveDateTime', '')[:10]}".strip()
        if t == "MedicationStatement":
            p = r.get("effectivePeriod", {})
            return f"{_text(r.get('medicationCodeableConcept'))} since {p.get('start', '?')}{' to ' + p['end'] if p.get('end') else ''} ({self.med_days(r)} days)"
        if t == "Procedure":
            return f"{_text(r.get('code'))} on {r.get('performedDateTime', '')[:10]}"
        if t == "Patient":
            return f"{self.patient_name}, born {r.get('birthDate')} (age {self.age})"
        return t or "Resource"


SENT = re.compile(r"(?<=[.!?])\s+")
