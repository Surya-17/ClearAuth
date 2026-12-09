"""Generate the synthetic FHIR R4 case bundles in data/cases/.

Every patient, clinician, and note here is fictional. Each case is designed to
exercise a different path through the review: approve-ready, missing
documentation, a hard criterion failure, and negated red flags in a note.

    python scripts/generate_cases.py
"""
import base64
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "cases"
REQUEST_DATE = "2026-11-16"

ICD = "http://hl7.org/fhir/sid/icd-10-cm"
LOINC = "http://loinc.org"
LOCAL = "urn:clearauth:local"  # used where no LOINC code is asserted
RXNORM = "http://www.nlm.nih.gov/research/umls/rxnorm"
SNOMED = "http://snomed.info/sct"
SERVICE_SYSTEMS = {"HCPCS": "https://www.cms.gov/Medicare/Coding/HCPCSReleaseCodeSets", "CPT": "http://www.ama-assn.org/go/cpt", "RxNorm": RXNORM}


class B:
    def __init__(self, cid: str):
        self.cid = cid
        self.entries = []
        self.n = 0

    def add(self, res: dict) -> str:
        self.n += 1
        res["id"] = f"{res['resourceType'][:3].lower()}-{self.n}"
        if res["resourceType"] != "Patient":
            res["subject"] = {"reference": f"Patient/{self.cid}-pt"}
        else:
            res["id"] = f"{self.cid}-pt"
        self.entries.append({"fullUrl": f"urn:uuid:{self.cid}-{res['id']}", "resource": res})
        return res["id"]

    def patient(self, given, family, gender, birth):
        return self.add({"resourceType": "Patient", "name": [{"given": [given], "family": family}], "gender": gender, "birthDate": birth})

    def condition(self, code, display, onset):
        return self.add({
            "resourceType": "Condition",
            "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical", "code": "active"}]},
            "code": {"coding": [{"system": ICD, "code": code, "display": display}], "text": display},
            "onsetDateTime": onset,
        })

    def obs(self, system, code, display, value, unit, date, note=None):
        r = {
            "resourceType": "Observation", "status": "final",
            "code": {"coding": [{"system": system, "code": code, "display": display}], "text": display},
            "valueQuantity": {"value": value, "unit": unit}, "effectiveDateTime": date,
        }
        if note:
            r["note"] = [{"text": note}]
        return self.add(r)

    def med(self, code, display, start, end=None, dose=""):
        period = {"start": start}
        if end:
            period["end"] = end
        return self.add({
            "resourceType": "MedicationStatement", "status": "active" if not end else "completed",
            "medicationCodeableConcept": ({"coding": [{"system": RXNORM, "code": code, "display": display}], "text": display} if code else {"text": display}),
            "effectivePeriod": period, "dosage": [{"text": dose}] if dose else [],
        })

    def pt(self, dates):
        for d in dates:
            self.add({
                "resourceType": "Procedure", "status": "completed",
                "code": {"coding": [{"system": SNOMED, "code": "91251008", "display": "Physical therapy procedure"}], "text": "Physical therapy session"},
                "performedDateTime": d,
            })

    def note(self, title, date, author, text):
        return self.add({
            "resourceType": "DocumentReference", "status": "current",
            "type": {"text": title}, "date": date, "author": [{"display": author}],
            "content": [{"attachment": {"contentType": "text/plain", "data": base64.b64encode(text.encode()).decode()}}],
        })

    def request(self, system, code, display, reason, requester):
        return self.add({
            "resourceType": "ServiceRequest", "status": "draft", "intent": "order",
            "code": {"coding": [{"system": SERVICE_SYSTEMS[system], "code": code, "display": display}], "text": display},
            "reasonCode": [{"text": reason}], "authoredOn": REQUEST_DATE, "requester": {"display": requester},
        })

    def write(self, title, summary, expected):
        bundle = {"resourceType": "Bundle", "type": "collection", "id": self.cid, "entry": self.entries}
        meta = {"id": self.cid, "title": title, "summary": summary, "expected": expected, "request_date": REQUEST_DATE, "bundle": bundle}
        (OUT / f"{self.cid}.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def weekly(start_month: int, start_day: int, n: int, year=2026):
    import datetime as dt
    d0 = dt.date(year, start_month, start_day)
    return [(d0 + dt.timedelta(days=7 * i)).isoformat() for i in range(n)]


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    # 1. CPAP, approve-ready
    b = B("case-cpap-ready")
    b.patient("Harper", "Lindqvist", "male", "1972-03-14")
    b.condition("G47.33", "Obstructive sleep apnea", "2026-10-22")
    b.obs(LOCAL, "AHI", "Apnea-hypopnea index (polysomnogram)", 22.4, "events/h", "2026-10-20", "Attended in-lab PSG")
    b.obs(LOINC, "39156-5", "Body mass index", 31.2, "kg/m2", "2026-10-22")
    b.note("Sleep medicine consult", "2026-10-22", "Dr. Imani Rhodes",
           "54-year-old man referred for loud snoring and witnessed apneas reported by his partner. He reports excessive daytime sleepiness "
           "and falls asleep while reading. Epworth Sleepiness Scale 14. In-lab polysomnogram on 10/20 showed AHI 22.4 events/h with "
           "oxygen nadir 84%. Assessment: moderate obstructive sleep apnea. Plan: CPAP trial, auto-titrating, mask fitting, follow-up in 12 weeks.")
    b.request("HCPCS", "E0601", "CPAP device", "Moderate obstructive sleep apnea", "Dr. Imani Rhodes")
    b.write("CPAP: moderate OSA", "AHI 22.4 on in-lab PSG with daytime sleepiness.", "Approve-ready")

    # 2. CPAP, mild OSA with symptoms not documented -> missing documentation
    b = B("case-cpap-missing")
    b.patient("Noor", "Castellanos", "female", "1985-07-02")
    b.condition("G47.33", "Obstructive sleep apnea", "2026-11-03")
    b.obs(LOCAL, "AHI", "Apnea-hypopnea index (home sleep test)", 9.1, "events/h", "2026-10-30", "Type III home sleep apnea test")
    b.note("Primary care visit", "2026-11-03", "Dr. Owen Becker",
           "41-year-old woman with habitual snoring. Home sleep test shows AHI 9.1 events/h, consistent with mild obstructive sleep apnea. "
           "Blood pressure 118/76. Plan: discussed positional therapy and CPAP; patient prefers CPAP.")
    b.request("HCPCS", "E0601", "CPAP device", "Mild obstructive sleep apnea", "Dr. Owen Becker")
    b.write("CPAP: mild OSA", "AHI 9.1 on home test; note does not yet document symptoms.", "Missing documentation")

    # 3. Home oxygen, approve-ready
    b = B("case-oxygen-ready")
    b.patient("Walter", "Okonkwo", "male", "1949-12-09")
    b.condition("J44.9", "Chronic obstructive pulmonary disease", "2019-04-01")
    b.obs(LOINC, "59408-5", "Oxygen saturation by pulse oximetry (at rest, room air)", 86, "%", "2026-11-10", "At rest, room air, 10 minutes")
    b.med(None, "Tiotropium inhalation spray", "2025-02-01", dose="2 puffs daily")
    b.note("Pulmonology follow-up", "2026-11-10", "Dr. Selin Arslan",
           "77-year-old with severe COPD (FEV1 38% predicted). Resting SpO2 86% on room air today after 10 minutes seated. "
           "Already on optimized bronchodilator therapy with tiotropium and completed pulmonary rehab in 2025 without improvement in "
           "resting saturation. Plan: start home oxygen 2 L/min continuous via concentrator.")
    b.request("HCPCS", "E1390", "Oxygen concentrator", "Chronic hypoxemic respiratory failure due to COPD", "Dr. Selin Arslan")
    b.write("Home oxygen: COPD", "Resting SpO2 86% on room air; bronchodilators optimized.", "Approve-ready")

    # 4. Lumbar MRI, too early, red flags explicitly negated -> not met
    b = B("case-mri-early")
    b.patient("Priya", "Venkataraman", "female", "1990-05-21")
    b.condition("M54.50", "Low back pain, unspecified", "2026-11-02")
    b.med("5640", "Ibuprofen 400 mg tablet", "2026-11-03", dose="400 mg every 8 hours as needed")
    b.note("Urgent care visit", "2026-11-04", "Dr. Marcus Feld",
           "36-year-old with low back pain for 2 days after lifting boxes. Pain is non-radiating. She denies saddle anesthesia, "
           "denies bowel or bladder changes, no fever, no history of cancer, and no unexplained weight loss. Neuro exam normal. "
           "Plan: ibuprofen, activity as tolerated, return if worse. Patient asks for an MRI.")
    b.request("CPT", "72148", "MRI lumbar spine without contrast", "Low back pain", "Dr. Marcus Feld")
    b.write("Lumbar MRI: 2 weeks of pain", "Uncomplicated back pain, no conservative therapy yet; red flags negated.", "Criteria not met")

    # 5. Total knee, BMI 43 -> not met on one criterion
    b = B("case-knee-bmi")
    b.patient("Gloria", "Fairbanks", "female", "1958-09-30")
    b.condition("M17.11", "Unilateral primary osteoarthritis, right knee", "2022-06-15")
    b.obs(LOCAL, "KL-GRADE", "Kellgren-Lawrence grade, right knee radiograph", 4, "grade", "2026-09-12", "Bone-on-bone medial compartment")
    b.obs(LOINC, "39156-5", "Body mass index", 43.1, "kg/m2", "2026-10-28")
    b.med("7258", "Naproxen 500 mg tablet", "2026-03-01", dose="500 mg twice daily")
    b.pt(weekly(4, 6, 8))
    b.note("Orthopedic consult", "2026-10-28", "Dr. Hiro Tanabe",
           "68-year-old with end-stage right knee osteoarthritis. Has difficulty walking more than one block and cannot manage stairs "
           "without a rail. Completed 8 weeks of physical therapy this spring and has taken naproxen since March with limited relief. "
           "BMI 43.1. Plan: total knee arthroplasty.")
    b.request("CPT", "27447", "Total knee arthroplasty, right", "End-stage osteoarthritis right knee", "Dr. Hiro Tanabe")
    b.write("Total knee: BMI 43", "Strong clinical case, but BMI is above the policy limit.", "Criteria not met")

    # 6. Semaglutide, approve-ready
    b = B("case-glp1-ready")
    b.patient("Dmitri", "Halvorsen", "male", "1965-01-17")
    b.condition("E11.9", "Type 2 diabetes mellitus without complications", "2021-08-10")
    b.obs(LOINC, "4548-4", "Hemoglobin A1c", 8.4, "%", "2026-09-30")
    b.obs(LOINC, "39156-5", "Body mass index", 33.8, "kg/m2", "2026-09-30")
    b.med("6809", "Metformin 1000 mg tablet", "2026-01-10", dose="1000 mg twice daily")
    b.note("Diabetes follow-up", "2026-09-30", "Dr. Amara Nwosu",
           "61-year-old with type 2 diabetes. On metformin 1000 mg twice daily since January with good adherence. A1c 8.4%, up from 7.9%. "
           "Discussed adding a GLP-1 receptor agonist for glycemic control and cardiovascular risk reduction.")
    b.request("RxNorm", "1991302", "Semaglutide", "Type 2 diabetes, inadequate control on metformin", "Dr. Amara Nwosu")
    b.write("Semaglutide: T2D on metformin", "A1c 8.4% after 8+ months of metformin.", "Approve-ready")

    print(f"Wrote {len(list(OUT.glob('*.json')))} cases to {OUT}")


if __name__ == "__main__":
    main()
