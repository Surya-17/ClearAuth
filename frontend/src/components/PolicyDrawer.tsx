import { useEffect, useState } from 'react'
import type { Policy, SearchHit } from '../types'
import { Drawer } from './ui'

export interface PolicyView { pid?: string; section?: string; n: number }

export default function PolicyDrawer({ view, onClose, onOpen }: { view: PolicyView | null; onClose: () => void; onOpen: (pid: string, section?: string) => void }) {
  const [policy, setPolicy] = useState<Policy>()
  const [list, setList] = useState<{ id: string; title: string; version: string; criteria: number; services: Policy['services'] }[]>([])
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<SearchHit[] | null>(null)

  useEffect(() => {
    if (!view) return
    if (!view.pid) { setPolicy(undefined); if (!list.length) fetch('/api/policies').then(r => r.json()).then(setList); return }
    if (policy?.id === view.pid) return
    fetch(`/api/policies/${view.pid}`).then(r => r.json()).then(setPolicy)
  }, [view]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!view?.section || !policy) return
    const t = setTimeout(() => document.getElementById(`sec-${view.section}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 320)
    return () => clearTimeout(t)
  }, [view, policy])

  useEffect(() => {
    if (q.trim().length < 2) { setHits(null); return }
    const t = setTimeout(() => fetch(`/api/policies/search?q=${encodeURIComponent(q)}&k=8`).then(r => r.json()).then(setHits), 180)
    return () => clearTimeout(t)
  }, [q])

  const showPolicy = view?.pid && policy?.id === view.pid
  return (
    <Drawer open={!!view} onClose={onClose} title={
      showPolicy ? (
        <>
          <button onClick={() => onOpen('')} className="mb-1 text-xs font-medium text-teal-700 hover:underline">← Policy library</button>
          <h2 className="text-base font-bold text-slate-900">{policy.title}</h2>
          <p className="text-xs text-slate-500">v{policy.version} · {policy.services.map(s => `${s.system} ${s.code}`).join(', ')}</p>
        </>
      ) : <h2 className="text-base font-bold text-slate-900">Policy library</h2>
    }>
      {showPolicy ? (
        <>
          <p className="mb-4 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900 ring-1 ring-amber-200">
            {policy.payer}. {policy.based_on}.
          </p>
          <div className="space-y-2">
            {policy.sections.map(s => {
              const crit = policy.criteria.filter(c => c.section === s.id)
              const hot = view?.section === s.id
              return (
                <section key={s.id} id={`sec-${s.id}`} className={`rounded-lg border p-3 ${hot ? 'animate-flash border-yellow-300 bg-yellow-50/60' : 'border-slate-200'}`}>
                  <h3 className="text-sm font-bold text-slate-900"><span className="mr-1.5 font-mono text-slate-400">§{s.id}</span>{s.heading}</h3>
                  <p className="mt-1 text-[13px] leading-relaxed text-slate-700">{s.text}</p>
                  {crit.map(c => <p key={c.id} className="mt-1.5 text-xs text-teal-800"><span className="font-mono font-bold">{c.id}</span> checks: {c.text}</p>)}
                </section>
              )
            })}
          </div>
        </>
      ) : (
        <>
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search all policies, e.g. “BMI”, “conservative therapy”, “oxygen saturation”"
            className="mb-3 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:border-teal-500 focus:outline-none" aria-label="Search policies" />
          {hits ? (
            hits.length ? (
              <ul className="space-y-2">
                {hits.map(h => (
                  <li key={h.policy_id + h.id}>
                    <button onClick={() => onOpen(h.policy_id, h.id)} className="w-full rounded-lg border border-slate-200 p-3 text-left hover:border-teal-300 hover:bg-teal-50/40">
                      <div className="flex items-baseline justify-between gap-2 text-xs">
                        <span className="font-semibold text-slate-800">{h.policy} · §{h.id} {h.heading}</span>
                        <span className="font-mono text-slate-400">BM25 {h.score.toFixed(2)}</span>
                      </div>
                      <p className="mt-1 line-clamp-2 text-xs text-slate-600">{h.text}</p>
                    </button>
                  </li>
                ))}
              </ul>
            ) : <p className="py-6 text-center text-sm text-slate-400">No matching sections.</p>
          ) : (
            <ul className="space-y-2">
              {list.map(p => (
                <li key={p.id}>
                  <button onClick={() => onOpen(p.id)} className="w-full rounded-lg border border-slate-200 p-3 text-left hover:border-teal-300 hover:bg-teal-50/40">
                    <div className="text-sm font-semibold text-slate-900">{p.title}</div>
                    <div className="text-xs text-slate-500">v{p.version} · {p.criteria} criteria · {p.services.map(s => `${s.system} ${s.code}`).join(', ')}</div>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p className="mt-4 text-[11px] text-slate-400">Illustrative policies written for this demo and modeled on public coverage criteria. They are not any payer's actual policy.</p>
        </>
      )}
    </Drawer>
  )
}
