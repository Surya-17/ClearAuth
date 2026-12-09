export interface Row { ref: string; type: string; title: string; value?: string; date?: string; meta?: string }

const cc = (c: any) => c?.text || c?.coding?.[0]?.display || c?.coding?.[0]?.code || 'Unknown'
const code = (c: any) => c?.coding?.[0]?.code

function period(p: any) {
  if (!p) return undefined
  return p.end ? `${p.start} → ${p.end}` : `since ${p.start}`
}

export function rows(bundle: { entry: { resource: any }[] }): Record<string, Row[]> {
  const out: Record<string, Row[]> = { Condition: [], Observation: [], MedicationStatement: [], Procedure: [] }
  for (const { resource: r } of bundle.entry) {
    const ref = `${r.resourceType}/${r.id}`
    if (r.resourceType === 'Condition')
      out.Condition.push({ ref, type: 'Condition', title: cc(r.code), meta: code(r.code), date: r.onsetDateTime && `onset ${r.onsetDateTime}` })
    else if (r.resourceType === 'Observation') {
      const v = r.valueQuantity ? `${r.valueQuantity.value} ${r.valueQuantity.unit ?? ''}`.trim() : r.valueString ?? cc(r.valueCodeableConcept)
      out.Observation.push({ ref, type: 'Observation', title: cc(r.code), value: v, date: r.effectiveDateTime, meta: r.note?.[0]?.text })
    } else if (r.resourceType === 'MedicationStatement' || r.resourceType === 'MedicationRequest')
      out.MedicationStatement.push({ ref, type: r.resourceType, title: cc(r.medicationCodeableConcept), meta: r.dosage?.[0]?.text, date: period(r.effectivePeriod) ?? r.authoredOn })
    else if (r.resourceType === 'Procedure')
      out.Procedure.push({ ref, type: 'Procedure', title: cc(r.code), date: r.performedDateTime ?? period(r.performedPeriod) })
  }
  out.Observation.sort((a, b) => (b.date ?? '').localeCompare(a.date ?? ''))
  return out
}
