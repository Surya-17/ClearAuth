import { useEffect, useMemo, useRef, useState } from 'react'
import { rows, type Row } from '../fhir'
import type { CaseDetail, Evidence, Note } from '../types'

const TABS = [
  { id: 'DocumentReference', label: 'Notes' },
  { id: 'Condition', label: 'Problems' },
  { id: 'Observation', label: 'Results' },
  { id: 'MedicationStatement', label: 'Meds' },
  { id: 'Procedure', label: 'Procedures' },
] as const
type Tab = (typeof TABS)[number]['id']

export interface Focus { ref: string; n: number }

const typeOf = (ref: string): Tab => {
  const t = ref.split('/')[0]
  return (t === 'MedicationRequest' ? 'MedicationStatement' : t) as Tab
}

function highlight(text: string, quotes: string[]) {
  const spans: [number, number][] = []
  for (const q of quotes) {
    const clean = q.replace(/^[\s"“…]+|[\s"”…]+$/g, '').replace(/…/g, '').trim()
    if (clean.length < 4) continue
    const i = text.toLowerCase().indexOf(clean.toLowerCase())
    if (i >= 0) spans.push([i, i + clean.length])
  }
  if (!spans.length) return text
  spans.sort((a, b) => a[0] - b[0])
  const out: React.ReactNode[] = []
  let at = 0
  spans.forEach(([s, e], k) => {
    if (s < at) return
    out.push(text.slice(at, s), <mark key={k} className="rounded bg-yellow-200/80 px-0.5 text-slate-900">{text.slice(s, e)}</mark>)
    at = e
  })
  out.push(text.slice(at))
  return out
}

export default function ChartPanel({ detail, addenda, cited, focus, onAddNote, onRemoveNote, busy, hint }: {
  detail: CaseDetail; addenda: Note[]; cited: Map<string, Evidence[]>; focus?: Focus
  onAddNote: (n: { title: string; text: string }) => void; onRemoveNote: (i: number) => void; busy: boolean; hint?: string
}) {
  const [tab, setTab] = useState<Tab>('DocumentReference')
  const [flash, setFlash] = useState<string>()
  const [title, setTitle] = useState('Clinical addendum')
  const [text, setText] = useState('')
  const box = useRef<HTMLDivElement>(null)
  const data = useMemo(() => rows(detail.bundle), [detail])
  const notes = useMemo(() => [...detail.notes, ...addenda], [detail, addenda])

  useEffect(() => { setTab('DocumentReference'); setText('') }, [detail.id])

  useEffect(() => {
    if (!focus) return
    setTab(typeOf(focus.ref))
    setFlash(focus.ref)
    const t = setTimeout(() => {
      box.current?.querySelector(`[data-ref="${CSS.escape(focus.ref)}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    }, 60)
    const u = setTimeout(() => setFlash(undefined), 1700)
    return () => { clearTimeout(t); clearTimeout(u) }
  }, [focus])

  const count = (t: Tab) => (t === 'DocumentReference' ? notes.length : data[t].length)
  const citedIn = (t: Tab) => [...cited.keys()].filter(r => typeOf(r) === t).length
  const ring = (ref: string) =>
    `${cited.has(ref) ? 'border-yellow-300 bg-yellow-50/60' : 'border-slate-200'} ${flash === ref ? 'animate-flash ring-2 ring-yellow-400' : ''}`

  const p = detail.patient
  return (
    <div className="card flex min-h-0 flex-col">
      <div className="border-b border-slate-200 px-4 py-3">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <h2 className="text-base font-bold text-slate-900">{p.name}</h2>
          <span className="text-xs text-slate-500">{p.age} y · {p.gender} · DOB {p.birthDate}</span>
        </div>
        <div className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600 ring-1 ring-slate-200">
          <div className="font-semibold text-slate-800">Requested: {detail.service.display} <span className="font-mono font-normal text-slate-500">({detail.service.code})</span></div>
          <div className="mt-0.5">Reason: {detail.service.reason} · {detail.service.requester} · {detail.service.date}</div>
        </div>
      </div>

      <div role="tablist" className="scroll-thin flex gap-1 overflow-x-auto border-b border-slate-200 px-2 pt-2">
        {TABS.map(t => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}
            className={`relative shrink-0 rounded-t-lg px-3 py-1.5 text-xs font-semibold ${tab === t.id ? 'bg-white text-teal-700 shadow-[inset_0_-2px_0] shadow-teal-600' : 'text-slate-500 hover:text-slate-800'}`}>
            {t.label} <span className="text-slate-400">{count(t.id)}</span>
            {citedIn(t.id) > 0 && <span className="ml-1 rounded bg-yellow-200 px-1 text-[10px] text-yellow-900" title="Cited as evidence">{citedIn(t.id)}</span>}
          </button>
        ))}
      </div>

      <div ref={box} className="scroll-thin max-h-[420px] min-h-[200px] flex-1 space-y-2 overflow-y-auto p-3 lg:max-h-none">
        {tab === 'DocumentReference'
          ? notes.map(n => {
              const ref = `DocumentReference/${n.id}`
              return (
                <article key={n.id} data-ref={ref} className={`rounded-lg border p-3 transition ${ring(ref)}`}>
                  <header className="mb-1 flex flex-wrap items-center gap-x-2 text-xs">
                    <span className="font-semibold text-slate-800">{n.title}</span>
                    <span className="text-slate-500">{n.date} · {n.author}</span>
                    {n.id.startsWith('addendum') && <span className="chip bg-teal-50 text-teal-700 ring-1 ring-teal-200">added by you</span>}
                  </header>
                  <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-slate-700">{highlight(n.text, (cited.get(ref) ?? []).map(e => e.text))}</p>
                </article>
              )
            })
          : data[tab].length === 0
            ? <p className="py-8 text-center text-sm text-slate-400">Nothing recorded.</p>
            : data[tab].map((r: Row) => (
                <div key={r.ref} data-ref={r.ref} className={`flex items-start gap-3 rounded-lg border px-3 py-2 transition ${ring(r.ref)}`}>
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium text-slate-800">{r.title}</div>
                    <div className="text-xs text-slate-500">{[r.meta, r.date].filter(Boolean).join(' · ')}</div>
                  </div>
                  {r.value && <div className="shrink-0 font-mono text-sm font-semibold text-slate-900">{r.value}</div>}
                </div>
              ))}
      </div>

      <form className="border-t border-slate-200 p-3" onSubmit={e => { e.preventDefault(); if (text.trim().length >= 3) { onAddNote({ title, text: text.trim() }); setText('') } }}>
        <div className="mb-1.5 flex items-center justify-between">
          <label htmlFor="note" className="text-xs font-bold text-slate-700">Add clinical documentation</label>
          {addenda.length > 0 && (
            <div className="flex gap-1">
              {addenda.map((a, i) => (
                <button type="button" key={i} onClick={() => onRemoveNote(i)} className="chip bg-slate-100 text-slate-600 hover:bg-rose-50 hover:text-rose-700" title="Remove this addendum">
                  addendum {i + 1} ✕
                </button>
              ))}
            </div>
          )}
        </div>
        <input value={title} onChange={e => setTitle(e.target.value)} maxLength={120} aria-label="Note title"
          className="mb-1.5 w-full rounded-md border border-slate-200 px-2 py-1 text-xs focus:border-teal-500 focus:outline-none" />
        <textarea id="note" value={text} onChange={e => setText(e.target.value)} rows={2} maxLength={5000}
          placeholder="Type what the chart is missing, then re-run the review"
          className="w-full resize-none rounded-md border border-slate-200 px-2 py-1.5 text-[13px] focus:border-teal-500 focus:outline-none" />
        <div className="mt-1.5 flex items-center gap-2">
          {hint && !text && !addenda.length && <button type="button" onClick={() => setText(hint)} className="text-xs font-medium text-teal-700 hover:underline">Use suggested note</button>}
          <button disabled={busy || text.trim().length < 3 || addenda.length >= 5} className="btn ml-auto bg-teal-600 text-white hover:bg-teal-700">Add &amp; re-run review</button>
        </div>
      </form>
    </div>
  )
}
