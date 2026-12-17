import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { cn } from '@/utils/cn';

/** A labelled number. Money and counts read the same way everywhere in the seller area. */
export function Stat({ label, value, note, to, tone }: { label: string; value: ReactNode; note?: ReactNode; to?: string; tone?: 'alert' }) {
  const body = (
    <>
      <p className="text-sm text-soft">{label}</p>
      <p className={cn('display mt-1 text-3xl tabular-nums', tone === 'alert' && 'text-sale')}>{value}</p>
      {note && <p className="mt-1 text-xs text-soft">{note}</p>}
    </>
  );
  return to ? <Link to={to} className="block border-b border-r border-line bg-paper p-4 transition-colors hover:bg-ivory">{body}</Link> : <div className="border-b border-r border-line bg-paper p-4">{body}</div>;
}

/** A titled group of figures, with a short line saying where the money is and who collected it. */
export function FigureGroup({ title, text, children, className }: { title: string; text?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={className} aria-label={title}>
      <div className="border-b border-ink pb-2"><h2 className="display text-2xl">{title}</h2>{text && <p className="mt-0.5 text-sm text-soft">{text}</p>}</div>
      <div className="grid grid-cols-2 border-l border-line sm:grid-cols-3 xl:grid-cols-4">{children}</div>
    </section>
  );
}

export function PageHead({ title, text, children }: { title: string; text?: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div><h1 className="display text-4xl">{title}</h1>{text && <p className="mt-1 max-w-2xl text-soft">{text}</p>}</div>
      {children}
    </div>
  );
}

export const STATUS_TONE: Record<string, string> = {
  draft: 'bg-ivory text-ink', pending: 'bg-champagne text-ink', approved: 'bg-champagne text-ink', rejected: 'bg-sale text-paper',
  published: 'bg-ink text-paper', archived: 'border border-line text-soft',
};
export function StatusTag({ status, label }: { status: string; label: string }) {
  return <span className={cn('inline-block whitespace-nowrap px-1.5 py-0.5 text-[0.65rem] uppercase tracking-wide', STATUS_TONE[status] ?? 'bg-ivory')}>{label}</span>;
}
