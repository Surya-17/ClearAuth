import { useEffect } from 'react'
import type { Outcome, Status } from '../types'

export const STATUS: Record<Status, { label: string; cls: string; dot: string; icon: string }> = {
  met: { label: 'Met', cls: 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200', dot: 'bg-emerald-500', icon: '✓' },
  not_met: { label: 'Not met', cls: 'bg-rose-50 text-rose-700 ring-1 ring-rose-200', dot: 'bg-rose-500', icon: '✕' },
  insufficient: { label: 'Not documented', cls: 'bg-amber-50 text-amber-800 ring-1 ring-amber-200', dot: 'bg-amber-500', icon: '?' },
}

export const OUTCOME: Record<Outcome, { label: string; cls: string; bar: string }> = {
  approve_ready: { label: 'Ready to submit', cls: 'border-emerald-200 bg-emerald-50 text-emerald-900', bar: 'bg-emerald-500' },
  missing_docs: { label: 'Missing documentation', cls: 'border-amber-200 bg-amber-50 text-amber-900', bar: 'bg-amber-500' },
  not_met: { label: 'Criteria not met', cls: 'border-rose-200 bg-rose-50 text-rose-900', bar: 'bg-rose-500' },
  no_policy: { label: 'No matching policy', cls: 'border-slate-200 bg-slate-50 text-slate-800', bar: 'bg-slate-400' },
}

export function StatusChip({ s }: { s: Status }) {
  const m = STATUS[s]
  return <span className={`chip ${m.cls}`}><span aria-hidden>{m.icon}</span>{m.label}</span>
}

export function Spinner({ className = '' }: { className?: string }) {
  return <span className={`inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent ${className}`} aria-hidden />
}

export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: React.ReactNode; children: React.ReactNode }) {
  useEffect(() => {
    if (!open) return
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [open, onClose])
  return (
    <div className={`fixed inset-0 z-40 ${open ? '' : 'pointer-events-none'}`} aria-hidden={!open}>
      <div className={`absolute inset-0 bg-slate-900/30 transition-opacity ${open ? 'opacity-100' : 'opacity-0'}`} onClick={onClose} />
      <aside role="dialog" aria-label="Policy" className={`absolute right-0 top-0 flex h-full w-full max-w-xl flex-col bg-white shadow-2xl transition-transform duration-300 ${open ? 'translate-x-0' : 'translate-x-full'}`}>
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <div className="min-w-0">{title}</div>
          <button onClick={onClose} className="btn -mr-2 text-slate-500 hover:bg-slate-100" aria-label="Close">✕</button>
        </div>
        <div className="scroll-thin flex-1 overflow-y-auto px-5 py-4">{children}</div>
      </aside>
    </div>
  )
}
