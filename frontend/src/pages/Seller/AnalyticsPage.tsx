import { useEffect, useRef, useState } from 'react';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { dashboardApi, type DayFigures, type Period } from '@/services/sellerDashboard';
import { FigureGroup, PageHead, Stat } from '@/components/seller/Figures';
import { cn } from '@/utils/cn';
import { formatDate, money } from '@/utils/format';

const PERIODS: { key: Period; label: string }[] = [{ key: '7d', label: '7 days' }, { key: '30d', label: '30 days' }, { key: '90d', label: '90 days' }, { key: '365d', label: '12 months' }];

/** Sales over time. Online earnings and till turnover are different money, so each has its own chart and scale. */
export default function AnalyticsPage() {
  useTitle('Sales analytics');
  const [period, setPeriod] = useState<Period>('30d');
  const { data } = useApi(() => dashboardApi.analytics(period), [period]);

  return (
    <div className="mx-auto w-full max-w-6xl space-y-12 px-4 py-8 sm:px-6">
      <PageHead title="Sales analytics" text="Online orders and in-store sales, kept apart: VEYRA collects online payments, you collect at your till.">
        <div role="radiogroup" aria-label="Period" className="flex border border-line text-sm">
          {PERIODS.map((p) => <button key={p.key} type="button" role="radio" aria-checked={period === p.key} onClick={() => setPeriod(p.key)} className={cn('px-3 py-2', period === p.key ? 'bg-ink text-paper' : 'hover:bg-ivory')}>{p.label}</button>)}
        </div>
      </PageHead>
      {!data ? <div className="space-y-6"><div className="skeleton h-32" /><div className="skeleton h-64" /></div> : (
        <>
          <p className="-mt-8 text-sm text-soft">{formatDate(data.start)} to {formatDate(data.end)}</p>
          <div className="grid gap-12 lg:grid-cols-2">
            <div className="space-y-6">
              <FigureGroup title="Online" className="[&>div]:sm:grid-cols-3 [&>div]:xl:grid-cols-3">
                <Stat label="Paid orders" value={data.online.orders} />
                <Stat label="Units" value={data.online.units} />
                <Stat label="Earned" value={money(data.online.supplierEarnings ?? 0)} note="At your supplier prices" />
              </FigureGroup>
              <Bars title="Earned from online orders each day" series={data.series} value={(d) => d.onlineEarnings} units={(d) => d.onlineUnits} />
            </div>
            <div className="space-y-6">
              <FigureGroup title="In store (POS)" className="[&>div]:sm:grid-cols-3 [&>div]:xl:grid-cols-3">
                <Stat label="Sales" value={data.inStore.sales} />
                <Stat label="Units" value={data.inStore.units} />
                <Stat label="Turnover" value={money(data.inStore.turnover)} note="Collected by you" />
              </FigureGroup>
              <Bars title="Till turnover each day" series={data.series} value={(d) => d.posTurnover} units={(d) => d.posUnits} />
            </div>
          </div>

          <section aria-labelledby="top">
            <div className="border-b border-ink pb-2"><h2 id="top" className="display text-2xl">Best sellers</h2><p className="mt-0.5 text-sm text-soft">By units sold in the period. Cost is worked out from the cost price you entered, where you did.</p></div>
            {!data.topProducts.length ? <p className="py-6 text-soft">Nothing sold in this period.</p> : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[40rem] text-left text-sm">
                  <thead className="text-soft"><tr className="border-b border-line"><th className="py-2 font-normal">Product</th><th className="text-right font-normal">Online units</th><th className="text-right font-normal">Online earnings</th><th className="text-right font-normal">POS units</th><th className="text-right font-normal">POS turnover</th><th className="text-right font-normal">Your cost</th></tr></thead>
                  <tbody>{data.topProducts.map((p) => (
                    <tr key={`${p.id}-${p.name}`} className="border-b border-line tabular-nums">
                      <td className="py-2.5 font-medium">{p.name}</td><td className="text-right">{p.onlineUnits}</td><td className="text-right">{money(p.onlineEarnings)}</td>
                      <td className="text-right">{p.posUnits}</td><td className="text-right">{money(p.posTurnover)}</td><td className="text-right text-soft">{p.costOfUnits != null ? money(p.costOfUnits) : '–'}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}

/** One series per chart, so no legend: the title names it. Hover or focus a day for its figures; a table view follows. */
function Bars({ title, series, value, units }: { title: string; series: DayFigures[]; value: (d: DayFigures) => number; units: (d: DayFigures) => number }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(...series.map(value), 0);
  const top = max > 0 ? niceCeil(max) : 1;
  // Drawn at the container's own width, so text stays at its real size on a phone.
  const box = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(600);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(280, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const H = 200, L = 44, B = 22, T = 8;
  const plotW = W - L, plotH = H - B - T;
  const slot = plotW / series.length;
  const bar = Math.max(1, Math.min(18, slot - 2));
  const d = hover != null ? series[hover] : null;
  const labelEvery = Math.ceil(series.length / Math.max(3, Math.floor(W / 100)));
  return (
    <figure className="space-y-2">
      <figcaption className="flex items-baseline justify-between gap-3 text-sm"><span className="font-medium">{title}</span>
        <span className="text-soft tabular-nums" aria-live="polite">{d ? `${formatDate(d.date)}: ${money(value(d))} · ${units(d)} unit${units(d) === 1 ? '' : 's'}` : max === 0 ? 'No sales yet' : ''}</span></figcaption>
      <div ref={box}><svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} className="block max-w-full" role="img" aria-label={`${title}. Highest day ${money(max)}.`} onMouseLeave={() => setHover(null)}>
        {[0, 0.5, 1].map((t) => {
          const y = T + plotH * (1 - t);
          return <g key={t}><line x1={L} x2={W} y1={y} y2={y} stroke="var(--color-line)" strokeWidth={1} /><text x={L - 6} y={y + 4} textAnchor="end" fontSize={11} fill="var(--color-soft, #6b665f)">{t === 0 ? '0' : `$${Math.round(top * t)}`}</text></g>;
        })}
        {series.map((s, i) => {
          const h = (value(s) / top) * plotH;
          const x = L + i * slot + (slot - bar) / 2;
          return (
            <g key={s.date}>
              {h > 0 && <path d={roundedTop(x, T + plotH - h, bar, h, Math.min(4, bar / 2))} fill="var(--color-ink)" opacity={hover === null || hover === i ? 1 : 0.45} />}
              <rect x={L + i * slot} y={T} width={slot} height={plotH} fill="transparent" onMouseEnter={() => setHover(i)} />
              {i % labelEvery === 0 && <text x={L + i * slot + slot / 2} y={H - 6} textAnchor="middle" fontSize={11} fill="var(--color-soft, #6b665f)">{new Date(s.date).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}</text>}
            </g>
          );
        })}
      </svg></div>
      <details className="text-sm"><summary className="cursor-pointer text-soft">Show as a table</summary>
        <table className="mt-2 w-full text-left tabular-nums"><thead className="text-soft"><tr><th className="font-normal">Day</th><th className="text-right font-normal">Amount</th><th className="text-right font-normal">Units</th></tr></thead>
          <tbody>{series.filter((s) => value(s) > 0 || units(s) > 0).map((s) => <tr key={s.date} className="border-t border-line"><td className="py-1">{formatDate(s.date)}</td><td className="text-right">{money(value(s))}</td><td className="text-right">{units(s)}</td></tr>)}</tbody></table>
      </details>
    </figure>
  );
}

function niceCeil(n: number) {
  const p = 10 ** Math.floor(Math.log10(n));
  return [1, 2, 2.5, 5, 10].map((m) => m * p).find((v) => v >= n) ?? n;
}
function roundedTop(x: number, y: number, w: number, h: number, r: number) {
  const rr = Math.min(r, h);
  return `M${x},${y + h}V${y + rr}Q${x},${y} ${x + rr},${y}H${x + w - rr}Q${x + w},${y} ${x + w},${y + rr}V${y + h}Z`;
}
