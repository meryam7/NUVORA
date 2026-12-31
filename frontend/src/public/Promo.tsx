import { Check, Copy, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useCart } from '../lib/booking'
import { useI18n } from '../lib/i18n'
import { cx } from '../ui/kit'

const LOOK: Record<string, string> = { classic: 'bg-ivory text-navy', split: 'bg-ivory text-navy', midnight: 'bg-navy text-ivory', coastal: 'bg-[#dfe5da] text-navy' }

/** One promotion, drawn exactly the same on the website and in the designer preview. */
export function PromoCard({ p, onClose, preview }: { p: any; onClose?: () => void; preview?: boolean }) {
  const { t, loc } = useI18n()
  const cart = useCart()
  const [used, setUsed] = useState(false)
  const dark = p.template === 'midnight'
  const text = p.i18n ? { title: loc(p, 'title'), description: loc(p, 'description'), cta: loc(p, 'cta_label') } : { title: p.title, description: p.description, cta: p.cta_label }
  const cta = text.cta && p.cta_url ? (() => {
    const c = cx('inline-flex min-h-11 items-center px-5 font-medium', dark ? 'bg-gold text-navy hover:bg-[#c8ab83]' : 'bg-navy text-ivory hover:bg-navy-2')
    return preview ? <span className={c}>{t(text.cta)}</span> : p.cta_url.startsWith('/') ? <Link to={p.cta_url} onClick={onClose} className={c}>{t(text.cta)}</Link> : <a href={p.cta_url} className={c}>{t(text.cta)}</a>
  })() : null
  if (p.kind === 'banner') return <div className={cx('w-full', LOOK[p.template], !dark && 'border-t border-line')}>
    <div className="wrap flex flex-wrap items-center gap-x-6 gap-y-3 py-4 pe-14">
      {p.image && (p.template === 'split' || p.template === 'coastal') && <img src={p.image} alt="" className="hidden h-14 w-24 object-cover sm:block" />}
      <p className="min-w-0 flex-1 basis-60"><strong className="font-display text-lg font-normal">{text.title || t('Title')}</strong>{p.discount_percent && <span className="ms-3 font-semibold">−{p.discount_percent}%</span>}<span className={cx('mt-0.5 block text-sm', dark ? 'text-ivory/80' : 'text-mute')}>{text.description}</span></p>
      {p.promo_code && <Code />}{cta}
    </div></div>
  function Code() {
    return <button type="button" onClick={() => { if (!preview) { cart.setPromo(p.promo_code); setUsed(true) } }} className={cx('inline-flex min-h-11 items-center gap-2 border border-dashed px-4 font-medium tracking-wider', dark ? 'border-ivory/50' : 'border-navy/50')}>{p.promo_code}{used ? <Check size={16} /> : <Copy size={16} />}<span className="text-sm font-normal tracking-normal">{used ? t('Added') : t('Use code')}</span></button>
  }
  const image = p.image && <img src={p.image} alt="" className={p.template === 'split' ? 'h-52 w-full object-cover sm:h-full' : 'h-52 w-full object-cover sm:h-60'} />
  return <div className={cx('w-full max-w-3xl overflow-hidden', LOOK[p.template], p.template === 'split' && 'sm:grid sm:grid-cols-2', p.template !== 'split' && 'sm:max-w-lg')}>
    {p.template !== 'midnight' && image}
    <div className={cx('p-7 sm:p-10', p.template === 'classic' && 'text-center')}>
      {p.discount_percent && <p className={cx('font-display text-6xl', dark ? 'text-gold' : 'text-bronze')}>−{p.discount_percent}%</p>}
      <h2 className="mt-3 font-display text-3xl leading-tight">{text.title || t('Title')}</h2>
      <p className={cx('mt-3 leading-relaxed', dark ? 'text-ivory/80' : 'text-mute')}>{text.description}</p>
      <div className={cx('mt-6 flex flex-wrap gap-3', p.template === 'classic' && 'justify-center')}>{p.promo_code && <Code />}{cta}</div>
    </div>
    {p.template === 'midnight' && image}
  </div>
}

export function Promotions({ list, path }: { list: any[]; path: string }) {
  const { t } = useI18n()
  const here = list.filter(p => p.placement === 'all' || (p.placement === 'home' && path === '/') || (p.placement === 'rooms' && path.startsWith('/rooms')))
  const seen = (id: string) => sessionStorage.getItem('promo:' + id)
  const [, tick] = useState(0)
  const [ready, setReady] = useState(false)
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => { const h = setTimeout(() => setReady(true), 2500); return () => clearTimeout(h) }, [])
  const popup = ready ? here.find(p => p.kind === 'popup' && !seen(p.id)) : undefined
  const banner = here.find(p => p.kind === 'banner' && !seen(p.id))
  const close = (p: any) => { sessionStorage.setItem('promo:' + p.id, '1'); tick(n => n + 1) }
  useEffect(() => { if (popup && !ref.current?.open) ref.current?.showModal() }, [popup?.id])
  // Publishes the banner height so the page can keep its own bottom controls clear of it.
  const bar = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const root = document.documentElement.style, el = bar.current
    if (!el) { root.setProperty('--banner', '0px'); return }
    const o = new ResizeObserver(() => root.setProperty('--banner', el.offsetHeight + 'px')); o.observe(el)
    return () => { o.disconnect(); root.setProperty('--banner', '0px') }
  }, [banner?.id])
  const X_ = ({ p, className }: { p: any; className: string }) => <button aria-label={t('Close')} onClick={() => close(p)} className={cx('absolute z-10 grid size-11 place-items-center', className)}><X size={20} /></button>
  return <>
    {banner && <div ref={bar} role="region" aria-label={t('Announcement')} className="sticky bottom-0 z-30"><X_ p={banner} className={cx('end-2 top-1/2 -translate-y-1/2', banner.template === 'midnight' ? 'text-ivory' : 'text-navy')} /><PromoCard p={banner} /></div>}
    {popup && <dialog ref={ref} aria-label={popup.title} onCancel={() => close(popup)} onClick={e => e.target === ref.current && close(popup)} className="anim-rise fixed inset-0 m-auto w-[calc(100%-2rem)] max-w-fit bg-transparent p-0 shadow-2xl backdrop:bg-navy/60">
      <X_ p={popup} className="end-2 top-2 bg-ivory/90 text-navy" /><PromoCard p={popup} onClose={() => close(popup)} /></dialog>}
  </>
}
