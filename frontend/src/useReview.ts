import { useCallback, useRef, useState } from 'react'
import type { Decision, Draft, Policy, Result, TraceItem } from './types'

export const NODES = [
  { id: 'intake', label: 'Intake', hint: 'Parse the FHIR bundle and the service request' },
  { id: 'retrieve_policy', label: 'Retrieve policy', hint: 'Match the service code to a coverage policy' },
  { id: 'gather_evidence', label: 'Gather evidence', hint: 'One chart query per criterion' },
  { id: 'evaluate', label: 'Evaluate criteria', hint: 'Met, not met, or not documented' },
  { id: 'decide', label: 'Decide', hint: 'Ready, missing documentation, or not met' },
  { id: 'draft', label: 'Draft', hint: 'Letter or gap report, then the grounding check' },
]

export interface ReviewState {
  running: boolean
  done: string[]
  trace: TraceItem[]
  policy?: Policy
  results?: Result[]
  decision?: Decision
  draft?: Draft
  llmAudit?: any[]
  error?: string
  ms?: number
}

const empty: ReviewState = { running: false, done: [], trace: [] }

export function useReview() {
  const [s, set] = useState<ReviewState>(empty)
  const ctl = useRef<AbortController | null>(null)

  const reset = useCallback(() => { ctl.current?.abort(); set(empty) }, [])

  const run = useCallback(async (caseId: string, notes: { title: string; text: string }[], pace = 380) => {
    ctl.current?.abort()
    const c = new AbortController()
    ctl.current = c
    const t0 = performance.now()
    set({ ...empty, running: true })
    try {
      const res = await fetch('/api/review', {
        method: 'POST', signal: c.signal, headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ case_id: caseId, extra_notes: notes }),
      })
      if (!res.ok || !res.body) {
        const msg = await res.json().catch(() => ({ detail: res.statusText }))
        throw new Error(typeof msg.detail === 'string' ? msg.detail : `HTTP ${res.status}`)
      }
      const reader = res.body.getReader()
      const dec = new TextDecoder()
      let buf = ''
      for (;;) {
        const { value, done } = await reader.read()
        if (done) break
        buf += dec.decode(value, { stream: true })
        let i
        while ((i = buf.indexOf('\n\n')) >= 0) {
          const block = buf.slice(0, i)
          buf = buf.slice(i + 2)
          const ev = /^event: (.*)$/m.exec(block)?.[1]
          const data = /^data: (.*)$/m.exec(block)?.[1]
          if (!ev || !data) continue
          const d = JSON.parse(data)
          if (ev === 'error') throw new Error(d.message)
          if (ev === 'step') {
            // The review itself takes milliseconds; a short pause makes each agent step readable.
            if (pace) await new Promise(r => setTimeout(r, pace))
            if (c.signal.aborted) return
            set(p => ({
              ...p, done: [...p.done, d.node], trace: [...p.trace, ...(d.trace ?? [])],
              policy: d.policy ?? p.policy, results: d.results ?? p.results, decision: d.decision ?? p.decision,
              draft: d.draft ?? p.draft, llmAudit: d.llm_audit ?? p.llmAudit,
            }))
          }
          if (ev === 'done') set(p => ({ ...p, running: false, ms: Math.round(performance.now() - t0) }))
        }
      }
      set(p => ({ ...p, running: false }))
    } catch (e: any) {
      if (e?.name === 'AbortError') return
      set(p => ({ ...p, running: false, error: e?.message ?? String(e) }))
    }
  }, [])

  return { ...s, run, reset }
}
