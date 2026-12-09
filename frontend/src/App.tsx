import { useCallback, useEffect, useMemo, useState } from 'react'
import CaseQueue from './components/CaseQueue'
import ChartPanel, { type Focus } from './components/ChartPanel'
import PolicyDrawer, { type PolicyView } from './components/PolicyDrawer'
import ReviewPanel from './components/ReviewPanel'
import type { CaseDetail, CaseSummary, Check, Evidence, Note } from './types'
import { useReview } from './useReview'

// Example addenda for the two cases that documentation can fix (BMI and symptom duration cannot be fixed by a note).
const HINTS: Record<string, string> = {
  'case-cpap-missing': 'Patient reports excessive daytime sleepiness and has fallen asleep while driving. Epworth Sleepiness Scale 13.',
  'case-mri-early': 'New urinary retention and saddle anesthesia since yesterday; concern for cauda equina syndrome.',
}

function collect(cs: Check[], into: Map<string, Evidence[]>) {
  for (const c of cs) {
    for (const e of c.evidence) into.set(e.ref, [...(into.get(e.ref) ?? []), e])
    if (c.children) collect(c.children, into)
  }
  return into
}

export default function App() {
  const [cases, setCases] = useState<CaseSummary[]>([])
  const [active, setActive] = useState<string>()
  const [detail, setDetail] = useState<CaseDetail>()
  const [addenda, setAddenda] = useState<Record<string, { title: string; text: string }[]>>({})
  const [focus, setFocus] = useState<Focus>()
  const [policy, setPolicy] = useState<PolicyView | null>(null)
  const [llm, setLlm] = useState<boolean | null>(null)
  const [loadErr, setLoadErr] = useState<string>()
  const review = useReview()

  useEffect(() => {
    fetch('/api/cases').then(r => r.json()).then((cs: CaseSummary[]) => { setCases(cs); setActive(cs.find(c => c.id === 'case-cpap-missing')?.id ?? cs[0]?.id) })
      .catch(() => setLoadErr('Could not reach the ClearAuth API.'))
    fetch('/health').then(r => r.json()).then(h => setLlm(h.llm)).catch(() => {})
  }, [])

  const notes = active ? addenda[active] ?? [] : []
  const { run, reset } = review

  useEffect(() => {
    if (!active) return
    let live = true
    setDetail(undefined)
    reset()
    fetch(`/api/cases/${active}`).then(r => r.json()).then(d => { if (live) { setDetail(d); run(active, addenda[active] ?? []) } })
    return () => { live = false }
  }, [active]) // eslint-disable-line react-hooks/exhaustive-deps

  const setNotes = useCallback((next: { title: string; text: string }[]) => {
    if (!active) return
    setAddenda(a => ({ ...a, [active]: next }))
    run(active, next)
  }, [active, run])

  const addendaNotes: Note[] = useMemo(() => notes.map((n, i) => ({
    id: `addendum-${i + 1}`, title: n.title, text: n.text, date: detail?.request_date ?? '', author: 'Added in ClearAuth',
  })), [notes, detail])

  const cited = useMemo(() => collect(review.results ?? [], new Map()), [review.results])
  const openSection = (sec: string) => {
    const pid = review.policy?.id
    if (pid) setPolicy({ pid, section: sec || undefined, n: Date.now() })
  }

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-[1500px] flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5">
          <div className="flex items-center gap-2">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-teal-700 text-white">
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
            </span>
            <div>
              <h1 className="text-base font-extrabold leading-none tracking-tight text-slate-900">ClearAuth</h1>
              <p className="text-[11px] text-slate-500">Prior-authorization copilot</p>
            </div>
          </div>
          <span className="chip bg-amber-50 text-amber-800 ring-1 ring-amber-200" title="Every patient, chart and note is synthetic; policies are illustrative">Synthetic data · illustrative policies</span>
          <div className="ml-auto flex items-center gap-2">
            {llm !== null && (
              <span className={`chip ${llm ? 'bg-violet-50 text-violet-700 ring-1 ring-violet-200' : 'bg-slate-100 text-slate-600'}`}
                title={llm ? 'An LLM reads notes (its quotes are verified) and drafts letters (grounding-checked)' : 'No LLM key set: deterministic note matching and template letters'}>
                {llm ? 'LLM on' : 'Deterministic mode'}
              </span>
            )}
            <button onClick={() => setPolicy({ n: Date.now() })} className="btn border border-slate-200 bg-white text-slate-700 hover:bg-slate-50">📚 Policies</button>
            <a href="https://github.com/Surya-17/ClearAuth" target="_blank" rel="noreferrer" className="btn border border-slate-200 bg-white text-slate-700 hover:bg-slate-50">GitHub</a>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-[1500px] grid-cols-[minmax(0,1fr)] gap-3 p-3 lg:grid-cols-[250px_minmax(0,1fr)_minmax(0,1.15fr)] lg:items-start">
        <div className="min-w-0 space-y-3 lg:sticky lg:top-[68px]">
          <CaseQueue cases={cases} active={active} onPick={setActive} />
          <div className="card hidden p-4 text-xs leading-relaxed text-slate-600 lg:block">
            <p className="font-bold text-slate-800">How it works</p>
            <p className="mt-1">The agent reads a FHIR R4 chart, finds the coverage policy for the requested service, checks every criterion against coded data and notes, and cites both the chart and the policy section.</p>
            <p className="mt-2">Missing something? Add a note to the chart and watch the review change.</p>
          </div>
        </div>

        <div className="lg:sticky lg:top-[68px] lg:flex lg:max-h-[calc(100vh-80px)] lg:flex-col">
          {loadErr ? <div className="card p-6 text-sm text-rose-700">{loadErr}</div>
            : detail ? (
              <ChartPanel detail={detail} addenda={addendaNotes} cited={cited} focus={focus} busy={review.running} hint={active ? HINTS[active] : undefined}
                onAddNote={n => setNotes([...notes, n])} onRemoveNote={i => setNotes(notes.filter((_, k) => k !== i))} />
            ) : <div className="card h-64 animate-pulse" />}
        </div>

        <ReviewPanel s={review} canRun={!!active} onRun={() => active && run(active, notes)}
          onRef={ref => setFocus({ ref, n: Date.now() })} onSection={openSection} />
      </main>

      <footer className="mx-auto max-w-[1500px] px-4 pb-6 pt-2 text-[11px] text-slate-400">
        Demonstration only. Not medical advice and not a coverage determination. All patients are fictional; policies are illustrative and modeled on public criteria such as CMS NCDs.
      </footer>

      <PolicyDrawer view={policy} onClose={() => setPolicy(null)} onOpen={(pid, section) => setPolicy({ pid: pid || undefined, section, n: Date.now() })} />
    </div>
  )
}
