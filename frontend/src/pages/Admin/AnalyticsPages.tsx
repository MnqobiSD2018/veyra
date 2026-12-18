/* eslint-disable @typescript-eslint/no-explicit-any -- the analytics API returns many shapes; each chart picks its fields. */
import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { Navigate, useSearchParams } from 'react-router-dom';
import { Download } from 'lucide-react';
import { buildUrl } from '@/services/api';
import { Select } from '@/components/common/Field';
import { buttonClass } from '@/components/common/Button';
import { Block, Chips, Head, Notice, SubNav, Table, num, usd, useData, when, type Row } from '@/components/admin/kit';
import { ChartCard, PairBars, RankBars, SERIES, Stat, StatGrid, TrendChart, TrendTable, formatValue, periodLabel, type Interval, type Series } from '@/components/admin/charts';
import { cn } from '@/utils/cn';
import { CAP, REPORT_NAV, useCan } from './AdminLayout';


const PERIODS = [
  { value: '7d', label: '7 days' }, { value: '30d', label: '30 days' }, { value: '90d', label: '90 days' }, { value: '365d', label: '12 months' },
  { value: 'mtd', label: 'This month' }, { value: 'ytd', label: 'This year' }, { value: 'custom', label: 'Choose dates' },
];
const INTERVALS = [{ value: '', label: 'Automatic' }, { value: 'day', label: 'Daily' }, { value: 'week', label: 'Weekly' }, { value: 'month', label: 'Monthly' }, { value: 'year', label: 'Yearly' }];
const SECTIONS = [
  { value: 'summary', label: 'Summary' }, { value: 'sales', label: 'Sales' }, { value: 'customers', label: 'Customers' }, { value: 'sellers', label: 'Sellers' },
  { value: 'products', label: 'Products' }, { value: 'orders', label: 'Orders' }, { value: 'inventory', label: 'Inventory' },
];
const FILTER_KEYS = ['period', 'start', 'end', 'interval', 'seller', 'category', 'product', 'order_status', 'payment_status'] as const;

/** Range and filters live in the address, so a view can be bookmarked or shared and the exports page picks them up. */
function useFilters() {
  const [params, setParams] = useSearchParams();
  const query = useMemo(() => {
    const q: Record<string, string> = {};
    for (const k of FILTER_KEYS) { const v = params.get(k); if (v) q[k] = v; }
    if (!q.period) q.period = '30d';
    if (q.period === 'custom' && !q.start) q.period = '30d';
    return q;
  }, [params]);
  const set = (patch: Record<string, string | undefined>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(patch)) { if (v) next.set(k, v); else next.delete(k); }
    setParams(next, { replace: true });
  };
  return { query, set, params };
}

function useOptions() {
  return useData<Row>('manage/analytics/options/').data;
}

function FilterBar({ options, show = ['seller', 'category'], query, set }: { options: Row | null; show?: string[]; query: Record<string, string>; set: (p: Record<string, string | undefined>) => void }) {
  const today = new Date().toISOString().slice(0, 10);
  const [start, setStart] = useState(query.start ?? '');
  const [end, setEnd] = useState(query.end ?? today);
  const [custom, setCustom] = useState(query.period === 'custom');
  useEffect(() => { setCustom(query.period === 'custom'); }, [query.period]);
  const pick = (v: string) => (v === 'custom' ? setCustom(true) : (setCustom(false), set({ period: v, start: undefined, end: undefined })));
  return (
    <div className="space-y-3 border-y border-line py-4">
      <Chips label="Date range" value={custom ? 'custom' : query.period} onChange={pick} options={PERIODS} />
      {custom && (
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); if (start) set({ period: 'custom', start, end: end || today }); }}>
          <label className="text-sm"><span className="mb-1 block text-soft">From</span><input type="date" required value={start} max={end || today} onChange={(e) => setStart(e.target.value)} className="h-10 border border-line px-2" /></label>
          <label className="text-sm"><span className="mb-1 block text-soft">To</span><input type="date" required value={end} min={start} max={today} onChange={(e) => setEnd(e.target.value)} className="h-10 border border-line px-2" /></label>
          <button type="submit" className={buttonClass('primary', 'h-10 px-5 text-sm')}>Show</button>
        </form>
      )}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Select label="Show by" value={query.interval ?? ''} onChange={(e) => set({ interval: e.target.value })}>
          {INTERVALS.map((i) => <option key={i.value} value={i.value}>{i.label}</option>)}
        </Select>
        {show.includes('seller') && <Select label="Seller" value={query.seller ?? ''} onChange={(e) => set({ seller: e.target.value })}>
          <option value="">All sellers</option>{options?.sellers.map((s: Row) => <option key={s.id} value={s.id}>{s.name}{s.status === 'suspended' ? ' (suspended)' : ''}</option>)}
        </Select>}
        {show.includes('category') && <Select label="Category" value={query.category ?? ''} onChange={(e) => set({ category: e.target.value })}>
          <option value="">All categories</option>{options?.categories.map((c: Row) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>}
        {show.includes('product') && <ProductPicker value={query.product} onChange={(v) => set({ product: v })} />}
        {show.includes('order_status') && <Select label="Order status" value={query.order_status ?? ''} onChange={(e) => set({ order_status: e.target.value })}>
          <option value="">Any</option>{options?.orderStatuses.map((s: Row) => <option key={s.value} value={s.value}>{s.label}</option>)}
        </Select>}
        {show.includes('payment_status') && <Select label="Payment status" value={query.payment_status ?? ''} onChange={(e) => set({ payment_status: e.target.value })}>
          <option value="">Any</option>{options?.paymentStatuses.map((s: Row) => <option key={s.value} value={s.value}>{s.label}</option>)}
        </Select>}
      </div>
    </div>
  );
}

function ProductPicker({ value, onChange }: { value?: string; onChange: (v: string | undefined) => void }) {
  const [q, setQ] = useState('');
  const [term, setTerm] = useState('');
  useEffect(() => { const t = setTimeout(() => setTerm(q.trim()), 300); return () => clearTimeout(t); }, [q]);
  const { data } = useData<Row>(term.length >= 2 ? 'manage/analytics/options/' : null, { q: term });
  return (
    <div className="text-sm">
      <span className="mb-1.5 block">Product</span>
      {value ? (
        <p className="flex h-12 items-center justify-between border border-line px-3"><span>Product #{value}</span><button type="button" className="text-soft underline" onClick={() => onChange(undefined)}>Clear</button></p>
      ) : (
        <div className="relative">
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or style code" className="h-12 w-full border border-line px-3" aria-label="Find a product" />
          {term.length >= 2 && data?.products && (
            <ul className="absolute z-10 mt-1 max-h-60 w-full overflow-auto border border-line bg-paper shadow-sm">
              {data.products.length === 0 && <li className="px-3 py-2 text-soft">No products found.</li>}
              {data.products.map((p: Row) => <li key={p.id}><button type="button" onClick={() => { onChange(String(p.id)); setQ(''); }} className="block w-full px-3 py-2 text-left hover:bg-ivory">{p.name} <span className="text-soft">{p.styleCode}</span></button></li>)}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

function RangeLine({ range }: { range: Row }) {
  return <p className="text-sm text-soft">{when(range.start, false)} to {when(range.end, false)} ({num(range.days)} days), compared with {when(range.previousStart, false)} to {when(range.previousEnd, false)}.</p>;
}

const t = (totals: Row | undefined, key: string) => totals?.[key] ?? { value: null, change: null, previous: null };
function Compare({ totals, k, label, isMoney = false, upIsGood = true, note }: { totals: Row; k: string; label: string; isMoney?: boolean; upIsGood?: boolean; note?: ReactNode }) {
  const v = t(totals, k);
  if (v.value === null || v.value === undefined) return null;
  return <Stat label={label} value={formatValue(v.value, isMoney)} change={v.change} previous={formatValue(v.previous, isMoney)} upIsGood={upIsGood} note={note} />;
}

const allZero = (rows: Row[], keys: string[]) => !rows?.length || rows.every((r) => keys.every((k) => !Number(r[k])));

function Trend({ title, note, data, series, interval, isMoney, kind, stacked }: { title: string; note?: ReactNode; data: Row[]; series: Series[]; interval: Interval; isMoney?: boolean; kind?: 'line' | 'area' | 'bar'; stacked?: boolean }) {
  return (
    <ChartCard title={title} note={note} legend={series} empty={allZero(data, series.map((s) => s.key))}
      table={<TrendTable data={data} series={series} interval={interval} isMoney={isMoney} />}>
      <TrendChart data={data} series={series} interval={interval} isMoney={isMoney} kind={kind} stacked={stacked} />
    </ChartCard>
  );
}

function Ranking({ title, note, rows, isMoney, unit, color }: { title: string; note?: ReactNode; rows: Row[]; isMoney?: boolean; unit?: string; color?: string }) {
  return (
    <ChartCard title={title} note={note} empty={!rows?.length}
      table={<table className="w-full text-sm"><tbody>{rows?.map((r, i) => <tr key={i} className="border-b border-line/60"><td className="py-1.5 pr-3">{r.name}</td><td className="py-1.5 text-right tabular-nums">{formatValue(r.value, !!isMoney)}</td></tr>)}</tbody></table>}>
      <RankBars rows={(rows ?? []) as any[]} isMoney={isMoney} unit={unit} color={color} />
    </ChartCard>
  );
}

// ------------------------------------------------------------------ the analytics page

export default function AnalyticsPage() {
  const can = useCan();
  const { query, set, params } = useFilters();
  const options = useOptions();
  const section = params.get('view') ?? 'summary';
  const { data, error, loading } = useData<Row>(can(CAP.reports) ? `manage/analytics/${section}/` : null, query);
  if (!can(CAP.reports)) return <Navigate to="/admin/reports/pos" replace />;
  const finance = !!data?.finance;
  return (
    <div className="space-y-6">
      <Head title="Reports and analytics" text="Counted from VEYRA’s records each time you look. Online sales are paid to VEYRA; in-store (POS) sales are paid to the seller at their till, so the two are always shown apart." />
      <SubNav items={REPORT_NAV} />
      <FilterBar options={options} query={query} set={set} />
      <Chips label="Section" value={section} onChange={(v) => set({ view: v === 'summary' ? undefined : v })} options={SECTIONS} />
      {error && <Notice tone="alert">{error}</Notice>}
      {!data ? <div className="space-y-4"><div className="skeleton h-28" /><div className="skeleton h-72" /></div> : (
        <div className={cn('space-y-8 transition-opacity', loading && 'opacity-50')} aria-busy={loading}>
          <RangeLine range={data.range} />
          {!finance && <Notice>Your role doesn’t include finance, so amounts of money are left out and sales are counted in units.</Notice>}
          {section === 'summary' && <Summary d={data} finance={finance} />}
          {section === 'sales' && <Sales d={data} finance={finance} />}
          {section === 'customers' && <Customers d={data} finance={finance} />}
          {section === 'sellers' && <Sellers d={data} finance={finance} />}
          {section === 'products' && <Products d={data} />}
          {section === 'orders' && <Orders d={data} finance={finance} />}
          {section === 'inventory' && <Inventory d={data} />}
        </div>
      )}
    </div>
  );
}

const ONLINE = (key: string, label = 'Online'): Series => ({ key, label, color: SERIES.online });
const POS = (key: string, label = 'In store (POS)'): Series => ({ key, label, color: SERIES.pos });
const THIRD = (key: string, label: string): Series => ({ key, label, color: SERIES.third });

function Summary({ d, finance }: { d: Row; finance: boolean }) {
  const i = d.range.interval as Interval;
  const tt = d.totals;
  return (
    <>
      <Block title="Sales by channel">
        <StatGrid>
          {finance ? <>
            <Compare totals={tt} k="onlineSales" label="Online sales (paid to VEYRA)" isMoney note={`${num(tt.onlineOrders.value)} paid orders`} />
            <Compare totals={tt} k="posSales" label="In-store takings (paid to sellers)" isMoney note={`${num(tt.posTransactions.value)} till sales`} />
            <Compare totals={tt} k="totalVolume" label="Total marketplace volume" isMoney note="Online and in store added together" />
          </> : <>
            <Compare totals={tt} k="onlineOrders" label="Paid online orders" />
            <Compare totals={tt} k="posTransactions" label="Till sales" />
          </>}
          <Compare totals={tt} k="onlineUnits" label="Units sold online" />
          <Compare totals={tt} k="posUnits" label="Units sold in store" />
        </StatGrid>
      </Block>
      <Trend title={finance ? 'Online and in-store sales' : 'Units sold online and in store'} interval={i} isMoney={finance}
        note={finance ? 'Online at the price customers paid; in store, what sellers took at the till.' : undefined}
        data={d.series} series={finance ? [ONLINE('onlineSales'), POS('posSales')] : [ONLINE('onlineUnits'), POS('posUnits')]} />
      {finance && <>
        <Block title="VEYRA’s money">
          <StatGrid>
            <Compare totals={tt} k="markupRevenue" label="VEYRA markup revenue" isMoney note="Net of reversals, from the ledger" />
            <Compare totals={tt} k="discounts" label="Discounts paid by VEYRA" isMoney upIsGood={false} />
            <Compare totals={tt} k="paymentFees" label="Payment processing fees" isMoney upIsGood={false} />
            <Compare totals={tt} k="refunds" label="Refunds approved" isMoney upIsGood={false} note={`${num(tt.refundCount.value)} refunds`} />
            <Compare totals={tt} k="sellerEarnings" label="Earned by sellers online" isMoney note="Supplier prices of paid orders" />
            <Compare totals={tt} k="sellerPaid" label="Paid to sellers" isMoney />
            <Stat label="Owed to sellers now" value={usd(d.outstandingToSellers)} note="Today, whatever the range" />
          </StatGrid>
        </Block>
        <div className="grid gap-6 lg:grid-cols-2">
          <Trend title="VEYRA markup revenue" note="Markup on paid orders, less any reversed" interval={i} isMoney kind="area" data={d.revenueSeries} series={[ONLINE('markupRevenue', 'Markup revenue')]} />
          <Trend title="Sellers’ online earnings and payouts" interval={i} isMoney kind="bar" data={d.revenueSeries}
            series={[ONLINE('sellerEarnings', 'Earned'), THIRD('sellerPaid', 'Paid out')]} />
        </div>
      </>}
    </>
  );
}

function Sales({ d, finance }: { d: Row; finance: boolean }) {
  const i = d.range.interval as Interval;
  const unit = finance ? undefined : 'units';
  return (
    <>
      <StatGrid>
        <Compare totals={d.totals} k="onlineOrders" label="Paid online orders" />
        <Compare totals={d.totals} k="onlineUnits" label="Units sold online" />
        {finance && <Compare totals={d.totals} k="onlineSales" label="Online sales" isMoney />}
        <Compare totals={d.totals} k="posUnits" label="Units sold in store" />
        {finance && <Compare totals={d.totals} k="posSales" label="In-store takings" isMoney />}
      </StatGrid>
      <div className="grid gap-6 lg:grid-cols-2">
        <Trend title="Paid online orders" kind="bar" interval={i} data={d.series} series={[ONLINE('onlineOrders', 'Orders')]} />
        <Trend title="Units sold" kind="bar" interval={i} data={d.series} series={[ONLINE('onlineUnits'), POS('posUnits')]} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Ranking title="Online sales by category" rows={d.byCategory} isMoney={finance} unit={unit} />
        <Ranking title="Online sales by seller" rows={d.bySeller} isMoney={finance} unit={unit} />
        <Ranking title="Best-selling products online" note="By units" rows={d.bestSellers.map((r: Row) => ({ ...r, value: r.units }))} unit="units" />
        <Ranking title="Best-selling sizes and colours online" rows={d.byVariant.map((r: Row) => ({ ...r, value: r.units }))} unit="units" />
        <Ranking title="In-store sales by store" rows={d.posByStore} isMoney={finance} unit={unit} color={SERIES.pos} />
        <Ranking title="Best sellers in store" note="By units" rows={d.posBestSellers.map((r: Row) => ({ ...r, value: r.units }))} unit="units" color={SERIES.pos} />
      </div>
    </>
  );
}

function Customers({ d, finance }: { d: Row; finance: boolean }) {
  const i = d.range.interval as Interval;
  return (
    <>
      <StatGrid>
        <Compare totals={d.totals} k="newCustomers" label="New customers" />
        <Compare totals={d.totals} k="activeCustomers" label="Customers who bought" note="With an account" />
        <Compare totals={d.totals} k="returningCustomers" label="Returning customers" note="Had bought before this range" />
        <Compare totals={d.totals} k="totalCustomers" label="Customers at the end" />
      </StatGrid>
      {d.guestOrders > 0 && <p className="text-sm text-soft">{num(d.guestOrders)} paid orders in this range were placed without an account and aren’t counted as customers.</p>}
      <div className="grid gap-6 lg:grid-cols-2">
        <Trend title="New customer accounts" kind="bar" interval={i} data={d.series} series={[ONLINE('newCustomers', 'New accounts')]} />
        <Trend title="Customer growth" note="Accounts in total" kind="area" interval={i} data={d.series} series={[ONLINE('totalCustomers', 'Customers')]} />
        <Trend title="Purchasing" note="Paid orders, and how many different account holders placed them" interval={i} data={d.series}
          series={[ONLINE('orders', 'Paid orders'), THIRD('buyers', 'Account holders buying')]} />
        {finance && <Trend title="Merchandise bought online" kind="area" isMoney interval={i} data={d.series} series={[ONLINE('sales', 'Sales')]} />}
      </div>
    </>
  );
}

function Sellers({ d, finance }: { d: Row; finance: boolean }) {
  const i = d.range.interval as Interval;
  return (
    <>
      <Trend title="Seller applications" kind="bar" interval={i} data={d.series} series={[ONLINE('applications', 'Submitted'), THIRD('approved', 'Approved')]} />
      <ChartCard title={finance ? 'Top sellers: online sales and in-store takings' : 'Top sellers: units online and in store'} legend={[ONLINE('o'), POS('p')]}
        note="Online sales are paid to VEYRA; in-store takings are the seller’s own." empty={!d.comparison.length}
        table={<Table rowKey="id" rows={d.comparison} columns={[{ key: 'name', label: 'Seller' },
          { key: 'onlineValue', label: 'Online', align: 'right', render: (r) => formatValue(r.onlineValue, finance) },
          { key: 'posValue', label: 'In store', align: 'right', render: (r) => formatValue(r.posValue, finance) },
          { key: 'rating', label: 'Rating', align: 'right', render: (r) => (r.rating ? `${r.rating} (${r.reviews})` : '–') }]} />}>
        <PairBars isMoney={finance} rows={d.comparison.map((r: Row) => ({ id: r.id, name: r.rating ? `${r.name} · ★ ${r.rating}` : r.name, online: r.onlineValue, pos: r.posValue }))} />
      </ChartCard>
      <Block title="Fulfilment">
        <Table rowKey="sellerId" rows={d.fulfilment} empty="No paid shipments in this range." columns={[
          { key: 'store', label: 'Seller', render: (r) => <>{r.store}{r.alert && <span className="ml-2 text-xs text-sale">Needs attention</span>}</> },
          { key: 'shipments', label: 'Shipments', align: 'right' }, { key: 'delivered', label: 'Delivered', align: 'right' },
          { key: 'late', label: 'Late', align: 'right' }, { key: 'notFulfilled', label: 'Not fulfilled', align: 'right' },
          { key: 'averageHoursToAccept', label: 'Hours to accept', align: 'right', render: (r) => (r.averageHoursToAccept ?? '–') }]} />
      </Block>
    </>
  );
}

function Products({ d }: { d: Row }) {
  return (
    <>
      <StatGrid>
        <Stat label="Live products" value={num(d.liveProducts)} />
        <Stat label="Out of stock" value={num(d.outOfStockCount)} />
        <Stat label="Low on stock" value={num(d.lowStockCount)} />
        <Stat label="Not sold in this range" value={num(d.slowMovingCount)} note="Live, in stock, no sales" />
      </StatGrid>
      <div className="grid gap-6 lg:grid-cols-2">
        <Ranking title="Most viewed" unit="views" rows={d.mostViewed}
          note={d.viewsRecordedSince ? `Product page visits by shoppers, counted since ${when(d.viewsRecordedSince, false)}` : 'Product page visits by shoppers. None recorded yet.'} />
        <Ranking title="Best-selling online" unit="units" rows={d.bestSelling} />
        <Ranking title="Most wishlisted" unit="saves" note="All time" rows={d.mostWishlisted.map((r: Row) => ({ ...r, note: r.recent ? `${r.recent} in range` : undefined }))} />
        <Ranking title="Slow-moving" note="Live and in stock, nothing sold in this range" unit="available" rows={d.slowMoving} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Block title="Low on stock"><SimpleList rows={d.lowStock} empty="Nothing is running low." value={(r) => `${num(r.lowVariants)} ${r.lowVariants === 1 ? 'size' : 'sizes'} low · ${num(r.value)} in stock`} /></Block>
        <Block title="Out of stock"><SimpleList rows={d.outOfStock} empty="Every live product has stock." /></Block>
      </div>
    </>
  );
}

function SimpleList({ rows, empty, value }: { rows: Row[]; empty: string; value?: (r: Row) => ReactNode }) {
  if (!rows.length) return <p className="text-sm text-soft">{empty}</p>;
  return <ul className="divide-y divide-line text-sm">{rows.map((r) => <li key={r.id} className="flex justify-between gap-3 py-2"><span>{r.name}</span>{value && <span className="tabular-nums text-soft">{value(r)}</span>}</li>)}</ul>;
}

function Orders({ d, finance }: { d: Row; finance: boolean }) {
  const i = d.range.interval as Interval;
  return (
    <>
      <StatGrid>
        <Compare totals={d.totals} k="placed" label="Orders placed" />
        <Compare totals={d.totals} k="paid" label="Orders paid" />
        <Compare totals={d.totals} k="awaitingPayment" label="Still awaiting payment" upIsGood={false} />
        <Compare totals={d.totals} k="cancelled" label="Cancelled or expired" upIsGood={false} />
        {finance && <Compare totals={d.totals} k="averageOrderValue" label="Average order value" isMoney note="Merchandise, before delivery" />}
        <Stat label="Shipments delivered" value={num(d.completedShipments)} note="Of orders paid in this range" />
        <Stat label="Shipments still open" value={num(d.openShipments)} />
      </StatGrid>
      <div className="grid gap-6 lg:grid-cols-2">
        <Trend title="Orders over time" interval={i} data={d.series} series={[ONLINE('placed', 'Placed'), THIRD('paid', 'Paid')]} />
        <Trend title="Fulfilment" note="Shipments dispatched and delivered" interval={i} kind="bar" data={d.series} series={[ONLINE('dispatched', 'Dispatched'), THIRD('delivered', 'Delivered')]} />
        <Ranking title="Orders by status" note="Orders placed in this range" rows={d.byStatus.map((r: Row) => ({ id: r.status, name: r.label, value: r.value }))} unit="orders" />
        <Ranking title="Shipments by status" note="Of orders paid in this range" rows={d.shipmentsByStatus.map((r: Row) => ({ id: r.status, name: r.label, value: r.value }))} unit="shipments" />
      </div>
    </>
  );
}

function Inventory({ d }: { d: Row }) {
  const i = d.range.interval as Interval;
  const tt = d.totals;
  return (
    <>
      <StatGrid>
        <Stat label="Units sold" value={num(tt.unitsSold)} note={`${num(tt.soldOnline)} online · ${num(tt.soldPos)} in store, from stock movements`} />
        <Stat label="On hand now" value={num(tt.onHand)} />
        <Stat label="Stock turnover" value={tt.turnover == null ? '–' : `${tt.turnover}%`} note="Units sold in the range as a share of units on hand now" />
        <Stat label="Manual adjustments" value={num(tt.adjustments)} note={`${tt.unitsAdjusted > 0 ? '+' : ''}${num(tt.unitsAdjusted)} units`} />
      </StatGrid>
      <div className="grid gap-6 lg:grid-cols-2">
        <Trend title="Units leaving the shelf" kind="bar" interval={i} data={d.series} series={[ONLINE('soldOnline', 'Sold online'), POS('soldPos', 'Sold in store')]} />
        <Trend title="Stock added and adjusted" note="Adjustments include damage and count corrections" interval={i} data={d.series}
          series={[ONLINE('stocked', 'Added'), THIRD('adjusted', 'Adjusted')]} />
      </div>
      <Block title="Stock movements by type">
        <Table rowKey="type" rows={d.byType} empty="No stock movements in this range." columns={[
          { key: 'label', label: 'Movement' }, { key: 'count', label: 'Times', align: 'right' },
          { key: 'in', label: 'Units in', align: 'right', render: (r) => num(r.in) }, { key: 'out', label: 'Units out', align: 'right', render: (r) => num(r.out) }]} />
      </Block>
    </>
  );
}

// ------------------------------------------------------------------ reports and exports (Part 13)

export function ExportsPage() {
  const can = useCan();
  const { query, set, params } = useFilters();
  const options = useOptions();
  const reports: Row[] = options?.reports ?? [];
  const key = params.get('report') ?? reports[0]?.key;
  const report = reports.find((r) => r.key === key);
  const filters = report ? (report.filters as string[]) : [];
  const used = Object.fromEntries(Object.entries(query).filter(([k]) => ['period', 'start', 'end', 'interval'].includes(k) || filters.includes(k)));
  const { data, error, loading } = useData<Row>(report ? `manage/reports/${report.key}/` : null, used);
  if (!can(CAP.reports)) return <Navigate to="/admin/reports/pos" replace />;
  const file = (kind: string) => buildUrl(`manage/reports/${report?.key}/`, { ...used, file: kind });
  return (
    <div className="space-y-6">
      <Head title="Reports and analytics" text="Each report is built from VEYRA’s records for the dates and filters you choose. Download it as CSV, Excel or PDF; every download is recorded in the audit log." />
      <SubNav items={REPORT_NAV} />
      {!options ? <div className="skeleton h-40" /> : (
        <>
          <Select label="Report" value={key} onChange={(e) => set({ report: e.target.value })} className="max-w-md">
            {reports.map((r) => <option key={r.key} value={r.key}>{r.title}</option>)}
          </Select>
          {report && <p className="max-w-3xl text-sm text-soft">{report.description}</p>}
          <FilterBar options={options} show={filters} query={query} set={set} />
          {error && <Notice tone="alert">{error}</Notice>}
          {data && (
            <div className={cn('space-y-4 transition-opacity', loading && 'opacity-50')} aria-busy={loading}>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-soft">{when(data.range.start, false)} to {when(data.range.end, false)} · {num(data.count)} rows{data.count > data.rows.length && `, first ${num(data.rows.length)} shown`}</p>
                <div className="flex flex-wrap gap-2">
                  {[['csv', 'CSV'], ['xlsx', 'Excel'], ['pdf', 'PDF']].map(([k, label]) => (
                    <a key={k} href={file(k)} download className={buttonClass('outline', 'inline-flex h-10 items-center gap-2 px-4 text-sm')}><Download size={15} strokeWidth={1.5} aria-hidden />{label}</a>
                  ))}
                </div>
              </div>
              {!options.finance && <Notice>Your role doesn’t include finance, so columns of money are left out.</Notice>}
              <ReportTable data={data} />
            </div>
          )}
        </>
      )}
    </div>
  );
}

function cell(v: unknown, kind: string) {
  if (v === null || v === undefined || v === '') return '–';
  if (kind === 'money') return usd(v);
  if (kind === 'int') return num(v);
  if (kind === 'percent') return `${v}%`;
  if (kind === 'date') return when(String(v), false);
  if (kind === 'datetime') return when(String(v));
  return String(v);
}

/** Column keys arrive as the server names them; the rows' keys were turned into camelCase by the API client. */
const camel = (k: string) => k.replace(/_([a-z0-9])/g, (_, c: string) => c.toUpperCase());

function ReportTable({ data }: { data: Row }) {
  const numeric = (k: string) => ['int', 'money', 'percent', 'decimal'].includes(k);
  const isPeriod = data.columns[0]?.key === 'period';
  if (!data.rows.length) return <p className="border border-dashed border-line p-8 text-center text-sm text-soft">Nothing in this range.</p>;
  return (
    <div className="overflow-x-auto border border-line">
      <table className="w-full text-sm">
        <thead className="bg-ivory"><tr>{data.columns.map((c: Row) => <th key={c.key} scope="col" className={cn('px-3 py-2 font-normal whitespace-nowrap text-soft', numeric(c.kind) ? 'text-right' : 'text-left')}>{c.label}</th>)}</tr></thead>
        <tbody>
          {data.rows.map((r: Row, i: number) => (
            <tr key={i} className="border-t border-line">
              {data.columns.map((c: Row, j: number) => <td key={c.key} className={cn('px-3 py-2', numeric(c.kind) ? 'text-right tabular-nums whitespace-nowrap' : j === 0 && 'whitespace-nowrap')}>
                {c.key === 'period' && isPeriod ? periodLabel(r.period, data.range.interval, true) : cell(r[camel(c.key)], c.kind)}</td>)}
            </tr>
          ))}
        </tbody>
        {data.totals && <tfoot><tr className="border-t-2 border-ink font-medium">
          {data.columns.map((c: Row, i: number) => <td key={c.key} className={cn('px-3 py-2', numeric(c.kind) ? 'text-right tabular-nums whitespace-nowrap' : '')}>
            {i === 0 ? 'Total' : camel(c.key) in data.totals ? cell(data.totals[camel(c.key)], c.kind) : ''}</td>)}
        </tr></tfoot>}
      </table>
    </div>
  );
}
