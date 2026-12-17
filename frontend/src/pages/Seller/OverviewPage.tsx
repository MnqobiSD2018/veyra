import { Link } from 'react-router-dom';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { dashboardApi } from '@/services/sellerDashboard';
import { Button } from '@/components/common/Button';
import { FigureGroup, PageHead, Stat } from '@/components/seller/Figures';
import { formatDate, money } from '@/utils/format';

/** The seller's first page. Online and in-store figures sit in separate groups and are never added together. */
export default function OverviewPage() {
  useTitle('Store overview');
  const { data, error, retry } = useApi(() => dashboardApi.overview(), []);
  if (error) return <div className="px-6 py-10"><p>We couldn’t load your figures.</p><button type="button" className="link-drawn mt-2" onClick={retry}>Try again</button></div>;
  if (!data) return <div className="mx-auto w-full max-w-6xl space-y-6 px-4 py-8 sm:px-6"><div className="skeleton h-12 w-72" /><div className="skeleton h-40" /><div className="skeleton h-40" /></div>;
  const { products, stock, online, inStore, money: m, rating } = data;

  return (
    <div className="mx-auto w-full max-w-6xl space-y-12 px-4 py-8 sm:px-6">
      <PageHead title={data.store} text="Everything here is counted from your own store’s records.">
        {products && <Button to="/seller/listings/new" className="min-h-11 px-5">Add a product</Button>}
      </PageHead>

      {online && (
        <FigureGroup title="Online orders" text="Customers pay VEYRA; VEYRA owes you the supplier price for each piece.">
          <Stat label="Awaiting your action" value={online.awaitingAction} to="/seller/orders" tone={online.awaitingAction ? 'alert' : undefined} />
          <Stat label="Paid orders" value={online.orders} note={`${online.completed} delivered · ${online.inTransit} on the way`} />
          <Stat label="Units sold online" value={online.units} />
          {online.supplierEarnings !== undefined && <Stat label="Earned from online orders" value={money(online.supplierEarnings)} note="At your supplier prices" />}
        </FigureGroup>
      )}

      {inStore && (
        <FigureGroup title="In-store sales (POS)" text="Customers pay you at your till. VEYRA doesn’t collect or settle this money.">
          <Stat label="POS sales" value={inStore.sales} to="/seller/pos/sales" note={inStore.reversed ? `${inStore.reversed} reversed` : undefined} />
          <Stat label="Units sold in store" value={inStore.units} />
          <Stat label="POS turnover" value={money(inStore.turnover)} note="Collected by you" />
        </FigureGroup>
      )}

      {online && inStore && (
        <p className="-mt-8 text-sm text-soft">Units sold in total: <strong className="text-ink">{online.units + inStore.units}</strong> ({online.units} online, {inStore.units} in store).</p>
      )}

      {m && (
        <FigureGroup title="Money from VEYRA" text="Online earnings only. Released to you as your orders progress, then paid out.">
          <Stat label="Available to pay out" value={money(m.available)} to="/seller/payouts" />
          <Stat label="Settlements pending" value={money(m.pending)} note="Waiting on the order" />
          <Stat label="In a payout" value={money(m.inPayout)} />
          <Stat label="Paid to you" value={money(m.paid)} />
          {m.owedToVeyra > 0 && <Stat label="To come off your next payout" value={money(m.owedToVeyra)} note="A refund made after you were paid" tone="alert" />}
          {m.refunds.count > 0 && <Stat label="Refunds to customers" value={m.refunds.count} note={money(m.refunds.customerRefunds)} to="/seller/earnings" />}
        </FigureGroup>
      )}

      {(products || stock) && (
        <div className="grid gap-12 lg:grid-cols-2">
          {products && (
            <FigureGroup title="Products" className="[&>div]:sm:grid-cols-3 [&>div]:xl:grid-cols-3">
              <Stat label="Live in the shop" value={products.active} to="/seller/listings?status=published" />
              <Stat label="Waiting for review" value={products.pending} to="/seller/listings?status=pending" />
              <Stat label="Drafts" value={products.draft} to="/seller/listings?status=draft" />
              <Stat label="Need changes" value={products.rejected} to="/seller/listings?status=rejected" tone={products.rejected ? 'alert' : undefined} />
              <Stat label="All products" value={products.total} to="/seller/listings" />
              {rating && <Stat label="Average rating" value={rating.average ?? '–'} note={`${rating.count} review${rating.count === 1 ? '' : 's'}`} to="/seller/reviews" />}
            </FigureGroup>
          )}
          {stock && (
            <FigureGroup title="Stock" className="[&>div]:sm:grid-cols-3 [&>div]:xl:grid-cols-3">
              <Stat label="On hand" value={stock.onHand} to="/seller/pos/stock" />
              <Stat label="Held for orders" value={stock.reserved} />
              <Stat label="Damaged" value={stock.damaged} />
              <Stat label="Running low" value={stock.low} tone={stock.low ? 'alert' : undefined} to="/seller/pos/stock?low=1" />
              <Stat label="Sold out" value={stock.out} />
            </FigureGroup>
          )}
        </div>
      )}

      <div className="grid gap-12 lg:grid-cols-2">
        {data.recentOrders && (
          <section aria-labelledby="recent">
            <div className="flex items-baseline justify-between border-b border-ink pb-2"><h2 id="recent" className="display text-2xl">Latest online orders</h2><Link to="/seller/orders" className="link-drawn text-sm">All orders</Link></div>
            {!data.recentOrders.length ? <p className="py-6 text-soft">No paid orders yet.</p> : (
              <ul className="divide-y divide-line">
                {data.recentOrders.map((o) => (
                  <li key={o.id}><Link to={`/seller/orders/${o.number}`} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-3 hover:bg-ivory sm:px-2">
                    <span><span className="font-medium">{o.number}</span><span className="block text-sm text-soft">{o.paidAt && formatDate(o.paidAt)} · {o.units} piece{o.units === 1 ? '' : 's'}</span></span>
                    <span className="text-right text-sm">{o.statusLabel}{o.sellerPayable !== undefined && <span className="block text-soft">{money(o.sellerPayable)}</span>}</span>
                  </Link></li>
                ))}
              </ul>
            )}
          </section>
        )}
        {data.lowStock && (
          <section aria-labelledby="low">
            <div className="flex items-baseline justify-between border-b border-ink pb-2"><h2 id="low" className="display text-2xl">Running low</h2><Link to="/seller/pos/stock?low=1" className="link-drawn text-sm">Inventory</Link></div>
            {!data.lowStock.length ? <p className="py-6 text-soft">Nothing is running low.</p> : (
              <ul className="divide-y divide-line">
                {data.lowStock.map((r) => (
                  <li key={r.id} className="flex items-baseline justify-between gap-4 py-3 sm:px-2">
                    <span><span className="font-medium">{r.product}</span><span className="block text-sm text-soft">{r.colour}{r.size !== 'One size' && `, ${r.size}`}</span></span>
                    <span className={r.available <= 0 ? 'text-sale' : ''}>{r.available <= 0 ? 'Sold out' : `${r.available} left`}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
      </div>
    </div>
  );
}
