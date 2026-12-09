import { useState } from 'react'
import type { Check, Result } from '../types'
import { NODES, type ReviewState } from '../useReview'
import { OUTCOME, Spinner, STATUS, StatusChip } from './ui'

function Trace({ s }: { s: ReviewState }) {
  const [open, setOpen] = useState<string | null>(null)
  return (
    <ol className="relative space-y-0.5">
      {NODES.map((n, i) => {
        const done = s.done.includes(n.id)
        const active = s.running && !done && s.done.length === i
        const skipped = !s.running && !done && s.done.length > 0
        const items = s.trace.filter(t => t.node === n.id)
        const tools = items.flatMap(t => t.tools ?? [])
        return (
          <li key={n.id} className="flex gap-3">
            <div className="flex flex-col items-center">
              <span className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full text-[10px] font-bold ${done ? 'bg-teal-600 text-white' : active ? 'bg-teal-100 text-teal-700' : 'bg-slate-100 text-slate-400'}`}>
                {done ? '✓' : active ? <Spinner className="h-3 w-3" /> : i + 1}
              </span>
              {i < NODES.length - 1 && <span className={`w-px flex-1 ${done ? 'bg-teal-300' : 'bg-slate-200'}`} />}
            </div>
            <div className="min-w-0 flex-1 pb-2.5">
              <div className="flex items-baseline gap-2">
                <span className={`text-xs font-bold ${done ? 'text-slate-900' : 'text-slate-400'}`}>{n.label}</span>
                <span className="font-mono text-[10px] text-slate-400">{n.id}</span>
                {skipped && <span className="text-[10px] text-slate-400">skipped</span>}
              </div>
              {done && items.map((t, k) => (
                <div key={k} className="text-xs text-slate-600">
                  <span className="font-medium text-slate-700">{t.title}</span>
                  {t.detail && <span className="text-slate-500"> · {t.detail}</span>}
                </div>
              ))}
              {!done && <div className="text-[11px] text-slate-400">{n.hint}</div>}
              {done && tools.length > 0 && (
                <>
                  <button onClick={() => setOpen(open === n.id ? null : n.id)} className="mt-0.5 text-[11px] font-medium text-teal-700 hover:underline">
                    {open === n.id ? 'Hide' : 'Show'} {tools.length} tool calls
                  </button>
                  {open === n.id && (
                    <pre className="scroll-thin mt-1 max-h-40 overflow-auto rounded-md bg-slate-900 p-2 font-mono text-[10.5px] leading-relaxed text-teal-200">{tools.join('\n')}</pre>
                  )}
                </>
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
}

function Evidence({ c, onRef }: { c: Check; onRef: (r: string) => void }) {
  return (
    <>
      {c.evidence.map((e, i) => (
        <button key={i} onClick={() => onRef(e.ref)} title={`Show ${e.ref} in the chart`}
          className="mt-1 flex w-full items-start gap-2 rounded-md bg-slate-50 px-2 py-1 text-left text-xs text-slate-600 ring-1 ring-slate-200 hover:bg-yellow-50 hover:ring-yellow-300">
          <span className="shrink-0 font-mono text-[10px] text-slate-400">{e.ref.split('/')[0].replace('DocumentReference', 'Note').replace('MedicationStatement', 'Med')}</span>
          <span className="min-w-0">{e.text}</span>
        </button>
      ))}
    </>
  )
}

function Child({ c, onRef, depth = 0 }: { c: Check; onRef: (r: string) => void; depth?: number }) {
  return (
    <div className={`border-l-2 pl-2.5 ${depth ? 'mt-1.5' : 'mt-2'}`} style={{ borderColor: 'rgb(226 232 240)' }}>
      <p className="text-xs leading-snug">
        <span className={`mr-1.5 inline-block h-1.5 w-1.5 -translate-y-px rounded-full ${STATUS[c.status].dot}`} />
        <span className="font-semibold text-slate-700">{c.label}</span>
        <span className="text-slate-500"> · {c.reason}</span>
        {c.method === 'llm' && <span className="chip ml-1 bg-violet-50 text-violet-700 ring-1 ring-violet-200">LLM, quote verified</span>}
      </p>
      {!c.children && <Evidence c={c} onRef={onRef} />}
      {c.children?.map((k, i) => <Child key={i} c={k} onRef={onRef} depth={depth + 1} />)}
    </div>
  )
}

function Criterion({ r, onRef, onSection, flash }: { r: Result; onRef: (r: string) => void; onSection: (s: string) => void; flash: boolean }) {
  const [open, setOpen] = useState(r.status !== 'met')
  return (
    <li id={`crit-${r.id}`} className={`rounded-lg border border-slate-200 p-3 ${flash ? 'animate-flash' : ''}`}>
      <button onClick={() => setOpen(!open)} className="flex w-full items-start gap-2 text-left" aria-expanded={open}>
        <span className="mt-0.5 font-mono text-xs font-bold text-slate-400">{r.id}</span>
        <span className="flex-1 text-sm font-medium text-slate-800">{r.text}</span>
        <StatusChip s={r.status} />
      </button>
      {open && (
        <div className="mt-1 pl-6">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span>{r.reason}</span>
            <button onClick={() => onSection(r.section)} className="font-semibold text-teal-700 hover:underline">Policy §{r.section}</button>
            {r.method === 'llm' && <span className="chip bg-violet-50 text-violet-700 ring-1 ring-violet-200">LLM, quote verified</span>}
          </div>
          {r.children ? r.children.map((c, i) => <Child key={i} c={c} onRef={onRef} />) : <Evidence c={r} onRef={onRef} />}
        </div>
      )}
    </li>
  )
}

function DraftText({ text, onCite, onSection }: { text: string; onCite: (id: string) => void; onSection: (s: string) => void }) {
  const parts = text.split(/(\[C\d+\]|§\d+(?:\.\d+)*)/g)
  return (
    <div className="whitespace-pre-wrap text-[13px] leading-relaxed text-slate-700">
      {parts.map((p, i) => {
        const c = /^\[(C\d+)\]$/.exec(p)
        if (c) return <button key={i} onClick={() => onCite(c[1])} className="mx-0.5 rounded bg-teal-50 px-1 font-mono text-[11px] font-semibold text-teal-700 ring-1 ring-teal-200 hover:bg-teal-100">{c[1]}</button>
        if (p.startsWith('§')) return <button key={i} onClick={() => onSection(p.slice(1))} className="font-semibold text-teal-700 hover:underline">{p}</button>
        return <span key={i}>{p}</span>
      })}
    </div>
  )
}

export default function ReviewPanel({ s, onRun, canRun, onRef, onSection }: {
  s: ReviewState; onRun: () => void; canRun: boolean; onRef: (r: string) => void; onSection: (sec: string) => void
}) {
  const [flash, setFlash] = useState<string>()
  const [copied, setCopied] = useState(false)
  const cite = (id: string) => {
    document.getElementById(`crit-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    setFlash(id)
    setTimeout(() => setFlash(undefined), 1700)
  }
  const o = s.decision && OUTCOME[s.decision.outcome]
  const tally = s.results && (['met', 'not_met', 'insufficient'] as const).map(k => [k, s.results!.filter(r => r.status === k).length] as const)

  return (
    <div className="space-y-3">
      <div className="card p-4">
        <div className="mb-3 flex items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Review agent</h2>
            <p className="text-[11px] text-slate-500">LangGraph · 6 nodes · streamed over SSE{s.ms != null && ` · ${s.ms} ms`}</p>
          </div>
          <button onClick={onRun} disabled={!canRun || s.running} className="btn bg-slate-900 text-white hover:bg-slate-700">
            {s.running ? <><Spinner /> Reviewing…</> : s.done.length ? '↻ Re-run' : '▶ Run review'}
          </button>
        </div>
        <Trace s={s} />
        {s.error && <p className="mt-2 rounded-md bg-rose-50 px-3 py-2 text-xs text-rose-700 ring-1 ring-rose-200">{s.error}</p>}
      </div>

      {s.decision && o && (
        <div className={`card overflow-hidden border ${o.cls}`}>
          <div className={`h-1 ${o.bar}`} />
          <div className="p-4">
            <div className="text-[11px] font-bold uppercase tracking-wider opacity-70">{o.label}</div>
            <div className="mt-0.5 text-base font-bold">{s.decision.headline}</div>
            {tally && (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {tally.map(([k, n]) => n > 0 && <span key={k} className={`chip ${STATUS[k].cls}`}>{n} {STATUS[k].label.toLowerCase()}</span>)}
              </div>
            )}
          </div>
        </div>
      )}

      {s.results && (
        <div className="card p-4">
          <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="text-sm font-bold text-slate-900">Coverage criteria</h3>
            {s.policy && <button onClick={() => onSection('')} className="text-xs font-medium text-teal-700 hover:underline">{s.policy.title} v{s.policy.version}</button>}
          </div>
          <ul className="space-y-2">{s.results.map(r => <Criterion key={r.id + r.status} r={r} onRef={onRef} onSection={onSection} flash={flash === r.id} />)}</ul>
        </div>
      )}

      {s.draft && (
        <div className="card p-4">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-bold text-slate-900">{s.draft.kind === 'letter' ? 'Letter of medical necessity' : 'Gap report for the care team'}</h3>
            <span className={`chip ${s.draft.grounding.ok ? 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200' : 'bg-rose-50 text-rose-700 ring-1 ring-rose-200'}`}
              title="Every number in the draft must appear in the cited evidence or the policy, and every claim must cite a criterion">
              {s.draft.grounding.ok ? `✓ Grounded · ${s.draft.grounding.citations} citations` : `✕ Ungrounded: ${s.draft.grounding.unsupported.join(', ')}`}
            </span>
            <span className="chip bg-slate-100 text-slate-600">{s.draft.source === 'llm' ? 'LLM draft' : 'template'}</span>
            <button onClick={() => { navigator.clipboard?.writeText(s.draft!.text); setCopied(true); setTimeout(() => setCopied(false), 1200) }}
              className="ml-auto text-xs font-medium text-teal-700 hover:underline">{copied ? 'Copied' : 'Copy'}</button>
          </div>
          <div className="rounded-lg bg-slate-50 p-3 ring-1 ring-slate-200">
            <DraftText text={s.draft.text} onCite={cite} onSection={onSection} />
          </div>
        </div>
      )}
    </div>
  )
}
