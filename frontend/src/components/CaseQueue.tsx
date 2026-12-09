import type { CaseSummary } from '../types'

const ICON: Record<string, string> = { E0601: '😴', E1390: '🫁', '72148': '🦴', '27447': '🦵', '1991302': '💉' }

export default function CaseQueue({ cases, active, onPick }: { cases: CaseSummary[]; active?: string; onPick: (id: string) => void }) {
  return (
    <div className="card overflow-hidden">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <h2 className="text-sm font-bold text-slate-900">Request queue</h2>
        <span className="text-xs text-slate-500">{cases.length} pending</span>
      </div>
      <ul className="scroll-thin flex gap-2 overflow-x-auto p-2 lg:block lg:space-y-1 lg:overflow-visible">
        {cases.map(c => (
          <li key={c.id} className="min-w-[240px] lg:min-w-0">
            <button onClick={() => onPick(c.id)}
              className={`w-full rounded-lg px-3 py-2.5 text-left transition ${active === c.id ? 'bg-teal-50 ring-1 ring-teal-300' : 'hover:bg-slate-50'}`}>
              <div className="flex items-center gap-2">
                <span className="text-base" aria-hidden>{ICON[c.service.code] ?? '📄'}</span>
                <span className="truncate text-sm font-semibold text-slate-900">{c.service.display}</span>
              </div>
              <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-500">
                <span className="truncate">{c.patient}, {c.age}</span>
                <span className="ml-auto shrink-0 font-mono text-[10px] text-slate-400">{c.service.code}</span>
              </div>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
