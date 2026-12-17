import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { Block, Figures, Head, Notice, num, usd, useData, type Row } from '@/components/admin/kit';
import { CAP, useCan } from './AdminLayout';

/** Part 4's overview: the marketplace at a glance, counted from the database each time, and what is waiting on staff. */
export default function OverviewPage() {
  const can = useCan();
  const { data, error } = useData<Row>('manage/overview/');
  if (error) return <Notice tone="alert">{error}</Notice>;
  if (!data) return <div className="space-y-6" aria-busy="true"><div className="skeleton h-12 w-64" /><div className="skeleton h-48" /><div className="skeleton h-48" /></div>;
  const { people, products, orders, support, money, attention } = data;
  return (
    <div className="space-y-10">
      <Head title="Overview" text="Every figure is counted from VEYRA’s records when you open this page." />

      <Block title="Waiting on you">
        {attention.length ? (
          <ul className="divide-y divide-line border-y border-line">
            {attention.map((a: Row) => (
              <li key={a.key}><Link to={a.to} className="flex items-center gap-4 px-1 py-3 hover:bg-ivory">
                <span className="display w-12 text-2xl tabular-nums">{a.count}</span><span className="flex-1">{a.label}</span><ArrowRight size={16} strokeWidth={1.5} />
              </Link></li>
            ))}
          </ul>
        ) : <p className="text-soft">Nothing is waiting on your team right now.</p>}
      </Block>

      <Block title="People">
        <Figures items={[
          { label: 'Customers', value: num(people.customers), to: can(CAP.customers) ? '/admin/customers' : undefined },
          { label: 'Sellers', value: num(people.sellers), note: 'Approved or suspended' },
          { label: 'Active sellers', value: num(people.activeSellers), to: can(CAP.sellers) ? '/admin/sellers?status=approved' : undefined },
          { label: 'Seller applications waiting', value: num(people.pendingApplications), tone: people.pendingApplications ? 'alert' : undefined,
            to: can(CAP.sellers) ? '/admin/sellers?status=pending' : undefined },
        ]} />
      </Block>

      <Block title="Products">
        <Figures cols={3} items={[
          { label: 'Products', value: num(products.total), note: 'Not counting archived ones' },
          { label: 'Live in the shop', value: num(products.live) },
          { label: 'Waiting for review', value: num(products.pending), tone: products.pending ? 'alert' : undefined,
            to: can(CAP.products) ? '/admin/products?status=pending' : undefined },
        ]} />
      </Block>

      <Block title="Online orders">
        <Figures items={[
          { label: 'All orders', value: num(orders.total) },
          { label: 'Pending', value: num(orders.pending), note: `${num(orders.awaitingPayment)} awaiting payment · ${num(orders.inProgress)} being fulfilled` },
          { label: 'Completed', value: num(orders.completed), note: 'Every shipment delivered' },
          { label: 'Cancelled', value: num(orders.cancelled), note: `Includes unpaid orders that expired · ${num(orders.refunded)} refunded` },
        ]} />
        {orders.needsAttention > 0 && <div className="mt-3"><Notice tone="alert">{orders.needsAttention} paid {orders.needsAttention === 1 ? 'order needs' : 'orders need'} attention. <Link className="underline" to="/admin/orders?status=needs_attention">Open them</Link></Notice></div>}
      </Block>

      {money && (
        <Block title="Money (online)" aside={<span className="text-sm text-soft">Till (POS) sales are the sellers’ own and are never counted here</span>}>
          <Figures items={[
            { label: 'Merchandise sales', value: usd(money.merchandiseSales), note: `${num(money.paidOrders)} paid orders, before delivery fees` },
            { label: 'VEYRA markup revenue', value: usd(money.veyraMarkupRevenue), note: 'Net of refunds, from the ledger' },
            { label: 'Owed to sellers', value: usd(money.owedToSellers), note: 'Supplier prices not yet paid out' },
            { label: 'Pending payouts', value: num(money.pendingPayouts), note: usd(money.pendingPayoutsAmount), to: '/admin/finance/payouts' },
            { label: 'Discounts VEYRA paid', value: usd(money.discountsPaidByVeyra) },
            { label: 'Refunds to pay', value: num(money.refundsToPay), tone: money.refundsToPay ? 'alert' : undefined, to: '/admin/finance/refunds' },
          ]} />
        </Block>
      )}

      <Block title="Support">
        <Figures cols={3} items={[
          { label: 'Open support tickets', value: num(support.openTickets), to: can(CAP.support) ? '/admin/support' : undefined },
          { label: 'Refund requests', value: num(support.refundRequests), note: 'Open tickets asking for a refund', to: can(CAP.support) ? '/admin/support?kind=refund' : undefined },
        ]} />
      </Block>
    </div>
  );
}
