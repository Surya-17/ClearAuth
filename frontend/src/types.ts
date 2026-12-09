export type Status = 'met' | 'not_met' | 'insufficient'
export type Outcome = 'approve_ready' | 'missing_docs' | 'not_met' | 'no_policy'

export interface Evidence { ref: string; text: string }
export interface Check {
  status: Status; label: string; reason: string; evidence: Evidence[]; children?: Check[]; method?: string
}
export interface Result extends Check { id: string; text: string; section: string }
export interface Decision { outcome: Outcome; headline: string; detail: string[] }
export interface Draft { kind: 'letter' | 'gap_report'; text: string; source: string; grounding: { ok: boolean; unsupported: string[]; citations: number } }
export interface TraceItem { node: string; title: string; detail: string; tools?: string[] }
export interface Section { id: string; heading: string; text: string }
export interface Policy {
  id: string; title: string; version: string; payer: string; based_on: string
  services: { system: string; code: string; display: string }[]
  sections: Section[]; criteria: { id: string; section: string; text: string }[]
}
export interface Service { id: string; code: string; display: string; reason: string; requester: string; date: string }
export interface CaseSummary { id: string; title: string; summary: string; patient: string; age: number; service: Service; policy_id: string | null }
export interface Note { id: string; title: string; date: string; author: string; text: string }
export interface CaseDetail {
  id: string; title: string; summary: string; request_date: string
  bundle: { entry: { resource: any }[] }
  notes: Note[]
  patient: { name: string; age: number; gender: string; birthDate: string }
  service: Service
}
export interface SearchHit { policy_id: string; policy: string; id: string; heading: string; text: string; score: number }
