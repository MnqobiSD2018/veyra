/* eslint-disable @typescript-eslint/no-explicit-any -- the admin reads many API shapes; each screen picks the fields it shows. */
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { NavLink } from 'react-router-dom';
import { Search as SearchIcon, X } from 'lucide-react';
import { api, ApiError, type Page } from '@/services/api';
import { useToast } from '@/context/ToastContext';
import { useDialog } from '@/hooks/useDialog';
import { Button } from '@/components/common/Button';
import { Field, Select, TextArea } from '@/components/common/Field';
import { formatDate, money } from '@/utils/format';
import { cn } from '@/utils/cn';

export type Row = Record<string, any>;
type Query = Record<string, string | number | boolean | undefined>;

export const errorText = (err: unknown, fallback = 'That didn’t work. Please try again.') => {
  if (!(err instanceof ApiError)) return fallback;
  const first = Object.entries(err.fields).find(([k]) => k !== 'detail' && k !== 'nonFieldErrors');
  return first ? `${first[0] === 'detail' ? '' : `${first[0]}: `}${first[1][0]}` : err.message;
};

/** Loads one API resource and keeps it fresh: `reload()` after any change. */
export function useData<T = Row>(path: string | null, query?: Query) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const key = JSON.stringify(query ?? {});
  const seq = useRef(0);
  const load = useCallback(async () => {
    if (!path) return;
    const n = ++seq.current;
    setLoading(true);
    try {
      const d = await api.get<T>(path, JSON.parse(key));
      if (n === seq.current) { setData(d); setError(null); }
    } catch (err) {
      if (n === seq.current) setError(errorText(err, 'We couldn’t load this. Check your connection and try again.'));
    } finally {
      if (n === seq.current) setLoading(false);
    }
  }, [path, key]);
  useEffect(() => { void load(); }, [load]);
  return { data, error, loading, reload: load, setData };
}

/** A paged list with search, filters and page number, all kept in one query object. */
export function useList<T = Row>(path: string, initial: Query = {}) {
  const [query, setQuery] = useState<Query>({ page: 1, ...initial });
  const res = useData<Page<T>>(path, query);
  const set = (patch: Query) => setQuery((q) => ({ ...q, page: 1, ...patch }));
  return { ...res, query, set, page: (page: number) => setQuery((q) => ({ ...q, page })) };
}

export const usd = (v: unknown) => (v === null || v === undefined || v === '' ? '–' : money(Number(v)));
export const when = (v?: string | null, time = true) => (v ? formatDate(v, time) : '–');
export const num = (v: unknown) => (v === null || v === undefined ? '–' : Number(v).toLocaleString('en-GB'));

const TONE: Record<string, string> = {
  pending: 'bg-champagne', submitted: 'bg-champagne', requested: 'bg-champagne', open: 'bg-champagne', pending_moderation: 'bg-champagne',
  awaiting_payment: 'bg-ivory', draft: 'bg-ivory', invited: 'bg-ivory', scheduled: 'bg-beige', ready: 'bg-beige', approved: 'bg-beige',
  published: 'bg-ink text-paper', paid: 'bg-ink text-paper', active: 'bg-ink text-paper', verified: 'bg-ink text-paper',
  delivered: 'bg-ink text-paper', resolved: 'bg-ink text-paper',
  rejected: 'bg-sale text-paper', suspended: 'bg-sale text-paper', restricted: 'bg-sale text-paper', failed: 'bg-sale text-paper',
  needs_attention: 'bg-sale text-paper', on_hold: 'bg-sale text-paper', disputed: 'bg-sale text-paper', removed: 'bg-sale text-paper',
  cancelled: 'border border-line text-soft', expired: 'border border-line text-soft', archived: 'border border-line text-soft',
  closed: 'border border-line text-soft', ended: 'border border-line text-soft',
};
export function Tag({ status, label }: { status: string; label?: string }) {
  return <span className={cn('inline-block px-1.5 py-0.5 text-[0.65rem] whitespace-nowrap uppercase tracking-wide', TONE[status] ?? 'bg-ivory')}>{label ?? status.replace(/_/g, ' ')}</span>;
}

export function Head({ title, text, children }: { title: string; text?: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0"><h1 className="display text-3xl sm:text-4xl">{title}</h1>{text && <p className="mt-1 max-w-3xl text-soft">{text}</p>}</div>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </div>
  );
}

/** Links between the pages of one section, e.g. Payments · Settlements · Payouts. */
export function SubNav({ items }: { items: { to: string; label: string; end?: boolean }[] }) {
  return (
    <nav aria-label="In this section" className="no-scrollbar -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
      <ul className="flex min-w-max gap-1 border-b border-line text-sm">
        {items.map((i) => (
          <li key={i.to}><NavLink to={i.to} end={i.end ?? true} className={({ isActive }) => cn('-mb-px block border-b-2 px-3 py-2.5', isActive ? 'border-ink font-medium' : 'border-transparent text-soft hover:text-ink')}>{i.label}</NavLink></li>
        ))}
      </ul>
    </nav>
  );
}

export function Chips({ value, onChange, options, label = 'Show' }: { value: string; onChange: (v: string) => void; options: { value: string; label: string; count?: number }[]; label?: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="no-scrollbar -mx-4 flex gap-1.5 overflow-x-auto px-4 pb-1 sm:mx-0 sm:flex-wrap sm:px-0">
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} onClick={() => onChange(o.value)}
          className={cn('shrink-0 border px-3 py-1.5 text-sm whitespace-nowrap transition-colors', value === o.value ? 'border-ink bg-ink text-paper' : 'border-line hover:border-ink')}>
          {o.label}{o.count !== undefined && <span className="ml-1.5 tabular-nums opacity-70">{o.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Search({ value, onChange, placeholder = 'Search' }: { value: string; onChange: (v: string) => void; placeholder?: string }) {
  const [text, setText] = useState(value);
  useEffect(() => { const t = setTimeout(() => { if (text !== value) onChange(text); }, 350); return () => clearTimeout(t); }, [text, value, onChange]);
  return (
    <label className="relative block w-full sm:w-72">
      <span className="sr-only">{placeholder}</span>
      <SearchIcon size={16} strokeWidth={1.5} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-soft" />
      <input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder={placeholder}
        className="h-10 w-full border border-line bg-paper pr-3 pl-9 text-sm focus:border-ink focus:outline-none" />
    </label>
  );
}

export interface Column<T> { key: string; label: string; render?: (row: T) => ReactNode; className?: string; align?: 'right' }

/** A professional table that scrolls sideways on small screens rather than squeezing its columns. */
export function Table<T extends Row>({ columns, rows, onOpen, loading, empty = 'Nothing here yet.', rowKey = 'id', caption }: {
  columns: Column<T>[]; rows: T[] | undefined | null; onOpen?: (row: T) => void; loading?: boolean; empty?: string; rowKey?: string; caption?: string;
}) {
  if (loading && !rows) return <div className="space-y-2" aria-busy="true">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-11" />)}</div>;
  if (!rows?.length) return <p className="border border-dashed border-line px-4 py-10 text-center text-soft">{empty}</p>;
  return (
    <div className={cn('-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0', loading && 'opacity-60')}>
      <table className="w-full min-w-[40rem] border-collapse text-sm">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead><tr className="border-b border-ink text-left">
          {columns.map((c) => <th key={c.key} scope="col" className={cn('px-3 py-2 font-medium whitespace-nowrap first:pl-0', c.align === 'right' && 'text-right')}>{c.label}</th>)}
        </tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={String(r[rowKey] ?? i)} onClick={onOpen ? () => onOpen(r) : undefined}
              className={cn('border-b border-line align-top', onOpen && 'cursor-pointer hover:bg-ivory')}>
              {columns.map((c, j) => (
                <td key={c.key} className={cn('px-3 py-2.5 first:min-w-28 first:pl-0', c.align === 'right' && 'text-right tabular-nums', c.className)}>
                  {j === 0 && onOpen ? <button type="button" className="text-left font-medium hover:underline" onClick={(e) => { e.stopPropagation(); onOpen(r); }}>{c.render ? c.render(r) : String(r[c.key] ?? '–')}</button>
                    : c.render ? c.render(r) : (r[c.key] ?? '–')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Pager({ page, count, size = 24, onPage }: { page: number; count: number; size?: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(count / size));
  if (pages <= 1) return <p className="text-sm text-soft">{num(count)} {count === 1 ? 'item' : 'items'}</p>;
  return (
    <div className="flex items-center justify-between gap-3 text-sm">
      <p className="text-soft">{num(count)} items · page {page} of {pages}</p>
      <div className="flex gap-2">
        <button type="button" disabled={page <= 1} onClick={() => onPage(page - 1)} className="border border-line px-3 py-1.5 disabled:opacity-40 hover:border-ink">Previous</button>
        <button type="button" disabled={page >= pages} onClick={() => onPage(page + 1)} className="border border-line px-3 py-1.5 disabled:opacity-40 hover:border-ink">Next</button>
      </div>
    </div>
  );
}

/** A wide panel from the right for one record's details; full screen on phones. */
export function Panel({ open, onClose, title, children, footer }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; footer?: ReactNode }) {
  if (!open) return null;
  return createPortal(<PanelBody onClose={onClose} title={title} footer={footer}>{children}</PanelBody>, document.body);
}

function PanelBody({ onClose, title, children, footer }: { onClose: () => void; title: ReactNode; children: ReactNode; footer?: ReactNode }) {
  const ref = useDialog<HTMLDivElement>(onClose);
  return (
    <div className="fixed inset-0 z-50">
      <div className="absolute inset-0 bg-ink/40" onClick={onClose} />
      <div ref={ref} role="dialog" aria-modal="true" aria-label={typeof title === 'string' ? title : 'Details'} tabIndex={-1}
        className="absolute inset-y-0 right-0 flex w-full max-w-3xl flex-col bg-paper shadow-xl outline-none">
        <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-4 sm:px-8">
          <div className="min-w-0 text-xl">{title}</div>
          <button type="button" onClick={onClose} aria-label="Close" className="-mr-2 grid size-10 shrink-0 place-items-center hover:bg-ivory"><X size={20} strokeWidth={1.5} /></button>
        </div>
        <div className="flex-1 space-y-8 overflow-y-auto px-5 py-6 sm:px-8">{children}</div>
        {footer && <div className="flex flex-wrap gap-2 border-t border-line px-5 py-4 sm:px-8">{footer}</div>}
      </div>
    </div>
  );
}

/** Label–value pairs for a record. */
export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
      {items.filter(([, v]) => v !== undefined && v !== null && v !== '').map(([k, v]) => (
        <div key={k} className="min-w-0"><dt className="text-soft">{k}</dt><dd className="mt-0.5 break-words">{v}</dd></div>
      ))}
    </dl>
  );
}

export function Block({ title, children, aside }: { title: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section aria-label={title}>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-b border-ink pb-1.5"><h2 className="display text-2xl">{title}</h2>{aside}</div>
      {children}
    </section>
  );
}

export function Figures({ items, cols = 4 }: { items: { label: string; value: ReactNode; note?: ReactNode; tone?: 'alert'; to?: string }[]; cols?: 2 | 3 | 4 }) {
  return (
    <div className={cn('grid grid-cols-2 border-t border-l border-line', cols >= 3 && 'sm:grid-cols-3', cols === 4 && 'xl:grid-cols-4')}>
      {items.map((s) => {
        const body = <><p className="text-sm text-soft">{s.label}</p><p className={cn('display mt-1 text-2xl tabular-nums sm:text-3xl', s.tone === 'alert' && 'text-sale')}>{s.value}</p>{s.note && <p className="mt-1 text-xs text-soft">{s.note}</p>}</>;
        return s.to ? <NavLink key={s.label} to={s.to} className="block border-r border-b border-line p-4 hover:bg-ivory">{body}</NavLink>
          : <div key={s.label} className="border-r border-b border-line p-4">{body}</div>;
      })}
    </div>
  );
}

export function Notice({ children, tone = 'info' }: { children: ReactNode; tone?: 'info' | 'alert' }) {
  return <p className={cn('border-l-2 px-4 py-3 text-sm', tone === 'alert' ? 'border-sale bg-sale/5' : 'border-champagne bg-ivory')}>{children}</p>;
}

// ------------------------------------------------------------------ actions

export interface Ask {
  title: string;
  text?: ReactNode;
  /** The input to collect before acting, sent as this key. */
  field?: string;
  fieldLabel?: string;
  required?: boolean;
  options?: { value: string; label: string }[];
  /** Extra free-text note sent beside a chosen option. */
  note?: string;
  confirm?: string;
}

/** A button that runs one API action, asking first (with a reason where needed) and saying what happened. */
export function Act({ label, run, ask, done, onDone, variant = 'outline', disabled, small }: {
  label: string; run: (input: Record<string, string>) => Promise<unknown>; ask?: Ask; done?: string; onDone?: (r: any) => void;
  variant?: 'primary' | 'outline'; disabled?: boolean; small?: boolean;
}) {
  const { toast } = useToast();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const go = async (input: Record<string, string>) => {
    setBusy(true);
    try {
      const r = await run(input);
      toast(done ?? `${label}: done.`);
      setOpen(false);
      onDone?.(r);
    } catch (err) {
      toast(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  const cls = small ? cn('border px-3 py-1.5 text-sm transition-colors disabled:opacity-40', variant === 'primary' ? 'border-ink bg-ink text-paper hover:bg-ink/85' : 'border-line hover:border-ink') : undefined;
  return (
    <>
      {small ? <button type="button" className={cls} disabled={disabled || busy} onClick={() => (ask ? setOpen(true) : void go({}))}>{busy ? 'Working' : label}</button>
        : <Button variant={variant} disabled={disabled || busy} className="min-h-10 px-5" onClick={() => (ask ? setOpen(true) : void go({}))}>{busy ? 'Working' : label}</Button>}
      {open && ask && <AskDialog ask={ask} busy={busy} onClose={() => setOpen(false)} onSubmit={go} />}
    </>
  );
}

function AskDialog({ ask, busy, onClose, onSubmit }: { ask: Ask; busy: boolean; onClose: () => void; onSubmit: (v: Record<string, string>) => void }) {
  const [value, setValue] = useState(ask.options?.[0]?.value ?? '');
  const [note, setNote] = useState('');
  const [err, setErr] = useState('');
  const ref = useDialog<HTMLFormElement>(onClose);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (ask.field && ask.required && !value.trim()) return setErr('Please fill this in. It is shown to the person affected and kept in the audit log.');
    onSubmit({ ...(ask.field ? { [ask.field]: value.trim() } : {}), ...(ask.note && note.trim() ? { [ask.note]: note.trim() } : {}) });
  };
  return createPortal(
    <div className="fixed inset-0 z-[60] grid place-items-center bg-ink/40 p-4" onClick={onClose}>
      <form ref={ref} onSubmit={submit} onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label={ask.title} className="w-full max-w-md space-y-4 bg-paper p-6">
        <h2 className="display text-2xl">{ask.title}</h2>
        {ask.text && <div className="text-sm text-soft">{ask.text}</div>}
        {ask.field && (ask.options
          ? <Select label={ask.fieldLabel ?? 'Reason'} value={value} onChange={(e) => setValue(e.target.value)}>{ask.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</Select>
          : <TextArea label={ask.fieldLabel ?? 'Reason'} autoFocus value={value} error={err || undefined} optional={!ask.required} onChange={(e) => { setValue(e.target.value); setErr(''); }} />)}
        {ask.note && <TextArea label="Note" optional value={note} onChange={(e) => setNote(e.target.value)} />}
        <div className="flex gap-3"><Button type="submit" disabled={busy} className="min-h-11">{busy ? 'Working' : ask.confirm ?? 'Confirm'}</Button><Button variant="outline" className="min-h-11" onClick={onClose}>Cancel</Button></div>
      </form>
    </div>, document.body);
}

// ------------------------------------------------------------------ simple forms

export interface FieldSpec {
  name: string; label: string;
  type?: 'text' | 'textarea' | 'number' | 'bool' | 'select' | 'datetime' | 'date' | 'list' | 'json';
  options?: { value: string; label: string }[]; hint?: string; optional?: boolean; wide?: boolean;
}

const toInput = (f: FieldSpec, v: any) => {
  if (v === null || v === undefined) return f.type === 'bool' ? false : '';
  if (f.type === 'datetime' && typeof v === 'string') return v.slice(0, 16);
  if (f.type === 'list' && Array.isArray(v)) return v.join(', ');
  if (f.type === 'json') return JSON.stringify(v, null, 2);
  return v;
};
const fromInput = (f: FieldSpec, v: any) => {
  if (f.type === 'bool') return !!v;
  if (f.type === 'json') return v === '' ? null : JSON.parse(v);
  if (v === '' || v === undefined) return f.type === 'number' || f.type === 'datetime' || f.type === 'date' || f.type === 'select' ? null : '';
  if (f.type === 'number') return Number(v);
  if (f.type === 'datetime') return new Date(v).toISOString();
  if (f.type === 'list') return String(v).split(',').map((s) => s.trim()).filter(Boolean);
  return v;
};

/** A form built from a list of fields; returns the values the API expects. */
export function SpecForm({ fields, value, onSubmit, submitLabel = 'Save', onCancel, extra }: {
  fields: FieldSpec[]; value: Row; onSubmit: (v: Row) => Promise<unknown>; submitLabel?: string; onCancel?: () => void; extra?: ReactNode;
}) {
  const [form, setForm] = useState<Row>(() => Object.fromEntries(fields.map((f) => [f.name, toInput(f, value[f.name])])));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState('');
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setErrors({}); setFormError('');
    const bad = fields.find((f) => { if (f.type !== 'json' || form[f.name] === '') return false; try { JSON.parse(form[f.name]); return false; } catch { return true; } });
    if (bad) { setErrors({ [bad.name]: 'This isn’t valid JSON. Check the brackets, commas and quotes.' }); setBusy(false); return; }
    try {
      await onSubmit(Object.fromEntries(fields.map((f) => [f.name, fromInput(f, form[f.name])])));
    } catch (err) {
      if (err instanceof ApiError) {
        const known = Object.fromEntries(Object.entries(err.fields).filter(([k]) => fields.some((f) => f.name === k)).map(([k, v]) => [k, v[0]]));
        setErrors(known);
        if (!Object.keys(known).length) setFormError(errorText(err));
      } else setFormError(errorText(err));
    } finally { setBusy(false); }
  };
  const set = (k: string, v: any) => setForm((f) => ({ ...f, [k]: v }));
  return (
    <form onSubmit={submit} className="space-y-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        {fields.map((f) => {
          const common = { label: f.label, hint: f.hint, optional: f.optional, error: errors[f.name], className: cn((f.wide || f.type === 'textarea') && 'sm:col-span-2') };
          if (f.type === 'bool') return (
            <label key={f.name} className={cn('flex items-center gap-3 text-sm', common.className)}>
              <input type="checkbox" className="size-4 accent-ink" checked={!!form[f.name]} onChange={(e) => set(f.name, e.target.checked)} />{f.label}
              {errors[f.name] && <span className="text-sale">{errors[f.name]}</span>}
            </label>);
          if (f.type === 'json') return <TextArea key={f.name} {...common} className="font-mono text-xs sm:col-span-2" rows={8} value={form[f.name]} onChange={(e) => set(f.name, e.target.value)} />;
          if (f.type === 'textarea') return <TextArea key={f.name} {...common} rows={4} value={form[f.name]} onChange={(e) => set(f.name, e.target.value)} />;
          if (f.type === 'select') return (
            <Select key={f.name} {...common} value={form[f.name]} onChange={(e) => set(f.name, e.target.value)}>
              {f.optional && <option value="">–</option>}{f.options?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </Select>);
          return <Field key={f.name} {...common} type={f.type === 'number' ? 'number' : f.type === 'datetime' ? 'datetime-local' : f.type === 'date' ? 'date' : 'text'}
            step={f.type === 'number' ? 'any' : undefined} value={form[f.name]} onChange={(e) => set(f.name, e.target.value)} />;
        })}
      </div>
      {extra}
      {formError && <p role="alert" className="text-sm text-sale">{formError}</p>}
      <div className="flex gap-3"><Button type="submit" disabled={busy} className="min-h-11">{busy ? 'Saving' : submitLabel}</Button>{onCancel && <Button variant="outline" className="min-h-11" onClick={onCancel}>Cancel</Button>}</div>
    </form>
  );
}

/** Create, edit and (optionally) delete simple records such as banners, FAQs or delivery zones. */
export function Resource({ path, fields, columns, title, newLabel = 'Add', canDelete = true, describe, paged = false, filter, lookup = 'id' }: {
  path: string; fields: FieldSpec[]; columns: Column<Row>[]; title: (r: Row) => string; newLabel?: string; canDelete?: boolean;
  describe?: ReactNode; paged?: boolean; filter?: (r: Row) => boolean; lookup?: string;
}) {
  const { toast } = useToast();
  const { data, loading, error, reload } = useData<Row[] | Page<Row>>(path, paged ? { page_size: 100 } : undefined);
  const [editing, setEditing] = useState<Row | null>(null);
  const rows = (Array.isArray(data) ? data : data?.results ?? []).filter(filter ?? (() => true));
  const save = async (v: Row) => {
    if (editing?.id) await api.patch(`${path}${editing[lookup]}/`, v); else await api.post(path, v);
    toast('Saved.'); setEditing(null); void reload();
  };
  const remove = async () => {
    if (!editing?.id || !confirm(`Delete “${title(editing)}”? This can’t be undone.`)) return;
    try { await api.delete(`${path}${editing[lookup]}/`); toast('Deleted.'); setEditing(null); void reload(); } catch (err) { toast(errorText(err)); }
  };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">{describe && <div className="max-w-2xl text-sm text-soft">{describe}</div>}
        <Button className="min-h-10 px-5" onClick={() => setEditing({})}>{newLabel}</Button></div>
      {error && <Notice tone="alert">{error}</Notice>}
      <Table columns={columns} rows={rows} loading={loading} onOpen={(r) => setEditing(r)} />
      <Panel open={!!editing} onClose={() => setEditing(null)} title={editing?.id ? title(editing) : newLabel}
        footer={editing?.id && canDelete ? <button type="button" onClick={() => void remove()} className="text-sm text-sale underline">Delete</button> : undefined}>
        {editing && <SpecForm key={editing.id ?? 'new'} fields={fields} value={editing} onSubmit={save} onCancel={() => setEditing(null)} />}
      </Panel>
    </div>
  );
}

/** One settings object read with GET and saved with PUT. */
export function SettingsForm({ path, fields, title, text }: { path: string; fields: FieldSpec[]; title: string; text?: ReactNode }) {
  const { toast } = useToast();
  const { data, error, reload } = useData<Row>(path);
  return (
    <Block title={title}>
      {text && <p className="mb-4 max-w-2xl text-sm text-soft">{text}</p>}
      {error && <Notice tone="alert">{error}</Notice>}
      {data ? <SpecForm key={data.updatedAt ?? 'x'} fields={fields} value={data} onSubmit={async (v) => { await api.put(path, v); toast(`${title} saved.`); void reload(); }} />
        : !error && <div className="skeleton h-40" />}
    </Block>
  );
}
