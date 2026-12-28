import { CircleAlert, CircleCheck, X } from 'lucide-react'
import { useEffect, useState } from 'react'
type T = { id: number; text: string; kind: 'ok' | 'error' }
let push: (t: T) => void = () => {}
let n = 0
export const toast = (text: string, kind: T['kind'] = 'ok') => push({ id: ++n, text, kind })
export function Toaster() {
  const [list, set] = useState<T[]>([])
  useEffect(() => {
    push = t => { set(l => [...l.slice(-2), t]); setTimeout(() => set(l => l.filter(x => x.id !== t.id)), t.kind === 'error' ? 7000 : 4000) }
  }, [])
  return <div role="status" aria-live="polite" className="pointer-events-none fixed inset-x-4 bottom-4 z-[100] flex flex-col items-center gap-2 sm:items-end">
    {list.map(t => <div key={t.id} className="anim-rise pointer-events-auto flex w-full max-w-sm items-start gap-3 bg-navy px-4 py-3 text-sm text-ivory shadow-lg">
      {t.kind === 'ok' ? <CircleCheck size={18} className="mt-0.5 shrink-0 text-[#a9c4a0]" /> : <CircleAlert size={18} className="mt-0.5 shrink-0 text-[#f0a594]" />}
      <span className="flex-1">{t.text}</span>
      <button aria-label="Close" onClick={() => set(l => l.filter(x => x.id !== t.id))}><X size={16} /></button>
    </div>)}
  </div>
}
