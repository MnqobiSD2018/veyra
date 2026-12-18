/* eslint-disable @typescript-eslint/no-explicit-any -- chart rows come straight from the analytics API. */
import { useId, useState, type ReactNode } from 'react';
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { money } from '@/utils/format';
import { cn } from '@/utils/cn';

/**
 * Charts for the admin analytics. Colours are checked for colour-blind separation and contrast on white:
 * online is always navy and in-store (POS) always bronze, so a channel keeps its colour on every chart. A third series,
 * when a chart needs one, is aqua. No chart draws more than three series, and every chart can be read as a table.
 */
export const SERIES = { online: '#2b62a0', pos: '#b5793a', third: '#00a07e' } as const;
const GRID = '#ece8e1';
const AXIS = '#cfc8bd';
const INK_SOFT = '#5e5b57';

export type Interval = 'day' | 'week' | 'month' | 'year';
export interface Series { key: string; label: string; color: string }

const compact = new Intl.NumberFormat('en-GB', { notation: 'compact', maximumFractionDigits: 1 });
export const formatValue = (v: unknown, isMoney: boolean) => {
  const n = Number(v ?? 0);
  return isMoney ? money(n) : n.toLocaleString('en-GB');
};
const axisValue = (v: number, isMoney: boolean) => {
  const body = Math.abs(v) >= 10000 ? compact.format(v) : v.toLocaleString('en-GB');
  return isMoney ? `$${body}` : body;
};

export function periodLabel(date: string, interval: Interval, long = false) {
  const d = new Date(`${date}T00:00:00`);
  if (interval === 'year') return String(d.getFullYear());
  if (interval === 'month') return d.toLocaleDateString('en-GB', { month: long ? 'long' : 'short', year: 'numeric' });
  const day = d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', ...(long ? { year: 'numeric' } : {}) });
  return interval === 'week' ? (long ? `Week from ${day}` : day) : day;
}

/** The card every chart sits in: title, a short note, the chart, and the same numbers as a table on request. */
export function ChartCard({ title, note, children, table, empty, legend }: {
  title: string; note?: ReactNode; children: ReactNode; table?: ReactNode; empty?: boolean; legend?: Series[];
}) {
  const [asTable, setAsTable] = useState(false);
  const id = useId();
  return (
    <figure className="min-w-0 border border-line bg-paper p-4 sm:p-5" aria-labelledby={id}>
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <figcaption id={id} className="min-w-0"><h3 className="font-medium">{title}</h3>{note && <p className="text-sm text-soft">{note}</p>}</figcaption>
        {table && !empty && (
          <button type="button" onClick={() => setAsTable((v) => !v)} aria-pressed={asTable} className="shrink-0 text-sm text-soft underline underline-offset-4 hover:text-ink">
            {asTable ? 'Show chart' : 'Show table'}
          </button>
        )}
      </div>
      {legend && legend.length > 1 && !empty && !asTable && (
        <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-soft" aria-label="Key">
          {legend.map((s) => <li key={s.key} className="flex items-center gap-1.5"><span aria-hidden className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: s.color }} />{s.label}</li>)}
        </ul>
      )}
      <div className="mt-4">
        {empty ? <p className="flex h-40 items-center justify-center border border-dashed border-line px-4 text-center text-sm text-soft">Nothing recorded in this range.</p>
          : asTable ? <div className="max-h-80 overflow-auto">{table}</div> : children}
      </div>
    </figure>
  );
}

function TipBox({ active, payload, label, interval, isMoney, series }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="border border-line bg-paper px-3 py-2 text-sm shadow-sm">
      <p className="mb-1 font-medium">{periodLabel(label, interval, true)}</p>
      {series.map((s: Series) => {
        const p = payload.find((x: any) => x.dataKey === s.key);
        return p ? <p key={s.key} className="flex items-center gap-2 tabular-nums"><span aria-hidden className="inline-block h-2 w-2 rounded-full" style={{ background: s.color }} /><span className="text-soft">{s.label}</span><span className="ml-auto pl-4">{formatValue(p.value, isMoney)}</span></p> : null;
      })}
    </div>
  );
}

/** Lines for trends, areas for amounts building up, columns for counts per period. One axis, never two. */
export function TrendChart({ data, series, interval, isMoney = false, kind = 'line', height = 240, stacked = false }: {
  data: any[]; series: Series[]; interval: Interval; isMoney?: boolean; kind?: 'line' | 'area' | 'bar'; height?: number; stacked?: boolean;
}) {
  const rows = data.map((r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, k === 'date' ? v : Number(v ?? 0)])));
  const axes = [
    <CartesianGrid key="g" vertical={false} stroke={GRID} />,
    <XAxis key="x" dataKey="date" tickFormatter={(d) => periodLabel(d, interval)} interval="preserveStartEnd" tickLine={false} axisLine={{ stroke: AXIS }}
      tick={{ fontSize: 11, fill: INK_SOFT }} minTickGap={24} />,
    <YAxis key="y" tickFormatter={(v) => axisValue(v, isMoney)} tickLine={false} axisLine={false} width={isMoney ? 58 : 40}
      tick={{ fontSize: 11, fill: INK_SOFT }} allowDecimals={!isMoney ? false : true} />,
    <Tooltip key="t" cursor={kind === 'bar' ? { fill: '#f8f7f4' } : { stroke: AXIS }} content={<TipBox interval={interval} isMoney={isMoney} series={series} />} />,
  ];
  return (
    <div style={{ height }} className="w-full text-xs">
      <ResponsiveContainer width="100%" height="100%">
        {kind === 'bar' ? (
          <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barGap={2} barCategoryGap="20%">
            {axes}
            {series.map((s, i) => <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} maxBarSize={24} stackId={stacked ? 'a' : undefined}
              radius={stacked ? (i === series.length - 1 ? [4, 4, 0, 0] : [0, 0, 0, 0]) : [4, 4, 0, 0]} stroke={stacked ? '#ffffff' : undefined} strokeWidth={stacked ? 1 : 0} isAnimationActive={false} />)}
          </BarChart>
        ) : kind === 'area' ? (
          <AreaChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            {axes}
            {series.map((s) => <Area key={s.key} type="linear" dataKey={s.key} name={s.label} stroke={s.color} strokeWidth={2} fill={s.color} fillOpacity={0.1}
              dot={false} activeDot={{ r: 4, stroke: '#ffffff', strokeWidth: 2 }} isAnimationActive={false} />)}
          </AreaChart>
        ) : (
          <LineChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            {axes}
            {series.map((s) => <Line key={s.key} type="linear" dataKey={s.key} name={s.label} stroke={s.color} strokeWidth={2}
              dot={rows.length <= 1 ? { r: 4, fill: s.color, stroke: '#ffffff', strokeWidth: 2 } : false} activeDot={{ r: 4, stroke: '#ffffff', strokeWidth: 2 }}
              strokeLinecap="round" strokeLinejoin="round" isAnimationActive={false} />)}
          </LineChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}

/** The trend's numbers as a table, for the table view. */
export function TrendTable({ data, series, interval, isMoney = false }: { data: any[]; series: Series[]; interval: Interval; isMoney?: boolean }) {
  return (
    <table className="w-full text-sm">
      <thead className="sticky top-0 bg-paper"><tr className="border-b border-line text-left text-soft">
        <th className="py-1.5 pr-3 font-normal">Period</th>{series.map((s) => <th key={s.key} className="py-1.5 pl-3 text-right font-normal">{s.label}</th>)}
      </tr></thead>
      <tbody>{data.map((r) => (
        <tr key={r.date} className="border-b border-line/60"><td className="py-1.5 pr-3">{periodLabel(r.date, interval, true)}</td>
          {series.map((s) => <td key={s.key} className="py-1.5 pl-3 text-right tabular-nums">{formatValue(r[s.key], isMoney)}</td>)}</tr>
      ))}</tbody>
    </table>
  );
}

/** Horizontal bars for rankings: one colour, the value at the tip. */
export function RankBars({ rows, isMoney = false, color = SERIES.online, unit, link }: {
  rows: { id?: number | string | null; name: string; value: number | string; note?: ReactNode }[]; isMoney?: boolean; color?: string; unit?: string; link?: (r: any) => string | undefined;
}) {
  const top = Math.max(...rows.map((r) => Number(r.value) || 0), 0);
  return (
    <ol className="space-y-2.5">
      {rows.map((r, i) => {
        const v = Number(r.value) || 0;
        const href = link?.(r);
        const name = href ? <a href={href} className="hover:underline">{r.name}</a> : r.name;
        return (
          <li key={`${r.id ?? r.name}-${i}`} className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-3 text-sm">
            <span className="truncate" title={r.name}>{name}{r.note && <span className="ml-2 text-xs text-soft">{r.note}</span>}</span>
            <span className="tabular-nums">{formatValue(v, isMoney)}{unit && <span className="text-soft"> {v === 1 ? unit.replace(/s$/, '') : unit}</span>}</span>
            <span className="col-span-2 mt-1 block h-2 bg-ivory" aria-hidden>
              <span className="block h-2 rounded-r-[4px]" style={{ width: `${top ? Math.max(1.5, (v / top) * 100) : 0}%`, background: color }} />
            </span>
          </li>
        );
      })}
    </ol>
  );
}

/** Two bars per row (online and in store) on one shared scale, for comparing sellers across channels. */
export function PairBars({ rows, isMoney = false }: { rows: { id: number; name: string; online: number; pos: number }[]; isMoney?: boolean }) {
  const top = Math.max(...rows.flatMap((r) => [Number(r.online) || 0, Number(r.pos) || 0]), 0);
  return (
    <ol className="space-y-3">
      {rows.map((r) => (
        <li key={r.id} className="text-sm">
          <p className="truncate" title={r.name}>{r.name}</p>
          {([['online', 'Online', SERIES.online], ['pos', 'In store', SERIES.pos]] as const).map(([k, label, c]) => {
            const v = Number(r[k]) || 0;
            return (
              <div key={k} className="mt-1 grid grid-cols-[4.5rem_minmax(0,1fr)_auto] items-center gap-2">
                <span className="text-xs text-soft">{label}</span>
                <span className="block h-2 bg-ivory" aria-hidden><span className="block h-2 rounded-r-[4px]" style={{ width: `${top ? (v ? Math.max(1.5, (v / top) * 100) : 0) : 0}%`, background: c }} /></span>
                <span className="text-right text-xs tabular-nums">{formatValue(v, isMoney)}</span>
              </div>
            );
          })}
        </li>
      ))}
    </ol>
  );
}

/** A headline figure with its change from the previous period. Direction alone isn't good or bad: `upIsGood` says which. */
export function Stat({ label, value, change, previous, note, upIsGood = true, className }: {
  label: string; value: ReactNode; change?: number | null; previous?: ReactNode; note?: ReactNode; upIsGood?: boolean; className?: string;
}) {
  const good = change != null && change !== 0 && (change > 0) === upIsGood;
  return (
    <div className={cn('border-r border-b border-line p-4', className)}>
      <p className="text-sm text-soft">{label}</p>
      <p className="display mt-1 text-2xl sm:text-3xl">{value}</p>
      <p className="mt-1 text-xs text-soft">
        {change == null ? (previous !== undefined ? <>No earlier figure to compare</> : null)
          : <><span className={cn('font-medium', change === 0 ? '' : good ? 'text-[#1f6b33]' : 'text-sale')}>{change > 0 ? '▲' : change < 0 ? '▼' : '■'} {Math.abs(change).toLocaleString('en-GB')}%</span> on the previous period{previous !== undefined && <> ({previous})</>}</>}
        {note && <span className="block">{note}</span>}
      </p>
    </div>
  );
}

export function StatGrid({ children, cols = 4 }: { children: ReactNode; cols?: 2 | 3 | 4 }) {
  return <div className={cn('grid grid-cols-2 border-t border-l border-line', cols >= 3 && 'sm:grid-cols-3', cols === 4 && 'xl:grid-cols-4')}>{children}</div>;
}
