import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { Star } from 'lucide-react';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { useToast } from '@/context/ToastContext';
import { dashboardApi, type StoreSettings } from '@/services/sellerDashboard';
import { Button } from '@/components/common/Button';
import { Field, TextArea } from '@/components/common/Field';
import { FormAlert } from '@/components/common/FormAlert';
import { FigureGroup, PageHead, Stat } from '@/components/seller/Figures';
import { apiErrors } from '@/utils/forms';
import { cn } from '@/utils/cn';
import { formatDate, money } from '@/utils/format';
import { isPhone } from '@/utils/validation';

const wrap = 'mx-auto w-full max-w-6xl space-y-12 px-4 py-8 sm:px-6';

/** What the store has earned, split by who collected the money (Part 32). */
export function EarningsPage() {
  useTitle('Earnings');
  const { data } = useApi(() => dashboardApi.earnings(), []);
  if (!data) return <div className={wrap}><div className="skeleton h-12 w-72" /><div className="skeleton h-40" /></div>;
  return (
    <div className={wrap}>
      <PageHead title="Earnings" text="Online customers pay VEYRA, and VEYRA pays you your supplier price. In-store customers pay you directly at your till." />
      <FigureGroup title="Collected by VEYRA: online orders" text="Your supplier price for every piece sold online, settled to you as orders progress.">
        <Stat label="Units sold online" value={data.onlineUnits} />
        <Stat label="Your online earnings" value={money(data.onlineSupplierEarnings)} />
        <Stat label="Waiting to be paid" value={money(data.awaitingSettlement)} note={`${money(data.available)} ready to pay out`} to="/seller/payouts" />
        <Stat label="Already paid by VEYRA" value={money(data.paid)} to="/seller/payouts" />
        {data.owedToVeyra > 0 && <Stat label="To come off your next payout" value={money(data.owedToVeyra)} note="A refund made after you were paid" tone="alert" />}
      </FigureGroup>
      <FigureGroup title="Collected by you: in-store sales" text="Money taken at your till stays with you. VEYRA doesn’t settle it.">
        <Stat label="Units sold in store" value={data.posUnits} />
        <Stat label="POS turnover" value={money(data.posTurnover)} to="/seller/pos/today" />
      </FigureGroup>
      <section aria-labelledby="refunds">
        <div className="border-b border-ink pb-2"><h2 id="refunds" className="display text-2xl">Returns, refunds and adjustments</h2>
          <p className="mt-0.5 text-sm text-soft">Refunds VEYRA paid to customers for your shipments. A refund after you were paid is taken from your next payout.</p></div>
        <div className="grid grid-cols-2 border-l border-line sm:grid-cols-3">
          <Stat label="Refunds" value={data.refunds.count} />
          <Stat label="Refunded to customers" value={money(data.refunds.customerRefunds)} />
          <Stat label="Taken back from you" value={money(data.refunds.recoveredFromYou)} />
        </div>
        {data.refundList.length > 0 && (
          <div className="mt-4 overflow-x-auto"><table className="w-full min-w-[36rem] text-left text-sm">
            <thead className="text-soft"><tr className="border-b border-line"><th className="py-2 font-normal">Refund</th><th className="font-normal">Order</th><th className="font-normal">Reason</th><th className="text-right font-normal">Amount</th><th className="text-right font-normal">Status</th></tr></thead>
            <tbody>{data.refundList.map((r) => (
              <tr key={r.number} className="border-b border-line"><td className="py-2.5">{r.number}<span className="block text-soft">{formatDate(r.createdAt)}</span></td>
                <td><Link to={`/seller/orders/${r.order}`} className="link-drawn">{r.order}</Link></td><td className="max-w-xs">{r.reason}</td>
                <td className="text-right tabular-nums">{money(r.amount)}</td><td className="text-right">{r.statusLabel}</td></tr>
            ))}</tbody></table></div>
        )}
      </section>
    </div>
  );
}

const Stars = ({ n, size = 14 }: { n: number; size?: number }) => (
  <span className="inline-flex" aria-label={`${n} out of 5`}>{[1, 2, 3, 4, 5].map((i) => <Star key={i} size={size} strokeWidth={1.4} className={i <= n ? 'fill-ink text-ink' : 'text-line'} />)}</span>
);

export function ReviewsPage() {
  useTitle('Customer reviews');
  const [stars, setStars] = useState<number | undefined>();
  const { data } = useApi(() => dashboardApi.reviews(stars), [stars]);
  return (
    <div className={wrap}>
      <PageHead title="Customer reviews" text="Published reviews of your products, from customers who bought and received them." />
      {!data ? <div className="skeleton h-64" /> : (
        <div className="grid gap-10 lg:grid-cols-[16rem_1fr]">
          <aside className="space-y-4">
            <p className="display text-5xl">{data.rating.average ?? '–'}</p>
            <p className="text-sm text-soft">{data.rating.count} review{data.rating.count === 1 ? '' : 's'}</p>
            <ul className="space-y-1 text-sm">
              {Object.entries(data.rating.stars).map(([k, n]) => (
                <li key={k}><button type="button" aria-pressed={stars === Number(k)} onClick={() => setStars(stars === Number(k) ? undefined : Number(k))}
                  className={cn('flex w-full items-center gap-2 px-2 py-1', stars === Number(k) ? 'bg-ink text-paper' : 'hover:bg-ivory')}>
                  {k} star{k === '1' ? '' : 's'}<span className="ml-auto tabular-nums">{n}</span></button></li>
              ))}
            </ul>
          </aside>
          {!data.results.length ? <p className="text-soft">{stars ? 'No reviews with that rating.' : 'No reviews yet. They appear here once customers review pieces they’ve received.'}</p> : (
            <ul className="divide-y divide-line border-y border-line">
              {data.results.map((r) => (
                <li key={r.id} className="py-5">
                  <div className="flex flex-wrap items-baseline justify-between gap-2"><Stars n={r.rating} /><span className="text-sm text-soft">{formatDate(r.publishedAt)}</span></div>
                  {r.title && <p className="mt-2 font-medium">{r.title}</p>}
                  <p className="mt-1">{r.body}</p>
                  <p className="mt-2 text-sm text-soft">{r.displayName} · <Link to={`/product/${r.productSlug}`} className="link-drawn">{r.product}</Link>{(r.colour || r.size) && ` · ${[r.colour, r.size].filter(Boolean).join(', ')}`}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

export function PromotionsPage() {
  useTitle('Promotions');
  const { data } = useApi(() => dashboardApi.promotions(), []);
  return (
    <div className={wrap}>
      <PageHead title="Promotions" text="VEYRA’s sales that include your pieces. VEYRA pays for every discount, so you’re paid your full supplier price.">
        <Button variant="outline" to="/seller/deals" className="min-h-11 px-5">Offer pieces to the $2 Edit</Button>
      </PageHead>
      {!data ? <div className="skeleton h-48" /> : !data.length ? <p className="text-soft">None of your pieces are in a VEYRA sale at the moment.</p> : (
        <ul className="space-y-8">
          {data.map((c) => (
            <li key={c.id}>
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-ink pb-2">
                <h2 className="display text-2xl">{c.name}</h2>
                <p className="text-sm text-soft">{c.kind} · {c.statusLabel} · {formatDate(c.startsAt)} to {formatDate(c.endsAt)}</p>
              </div>
              <ul className="divide-y divide-line text-sm">{c.products.map((p) => (
                <li key={p.id} className="flex justify-between gap-4 py-2.5"><span>{p.name}</span><span className="tabular-nums"><s className="text-soft">{money(p.regularPrice)}</s> {money(p.salePrice)}</span></li>
              ))}</ul>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

type SettingsField = 'description' | 'phone' | 'city' | 'address';
export function SettingsPage() {
  useTitle('Store settings');
  const { toast } = useToast();
  const { data } = useApi(() => dashboardApi.settings(), []);
  const [f, setF] = useState<Pick<StoreSettings, SettingsField> | null>(null);
  const [errors, setErrors] = useState<Partial<Record<SettingsField, string>>>({});
  const [formError, setFormError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (data) setF({ description: data.description, phone: data.phone, city: data.city, address: data.address }); }, [data]);
  if (!data || !f) return <div className={wrap}><div className="skeleton h-12 w-72" /><div className="skeleton h-64" /></div>;
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const errs: typeof errors = {};
    if (!isPhone(f.phone)) errs.phone = 'Enter a phone number, e.g. 0771 234 567.';
    if (!f.city.trim()) errs.city = 'Enter the city.';
    if (!f.address.trim()) errs.address = 'Enter the address.';
    setErrors(errs);
    setFormError('');
    if (Object.keys(errs).length) return;
    setBusy(true);
    try { await dashboardApi.saveSettings(f); toast('Store settings saved.'); }
    catch (err) { const r = apiErrors(err, ['description', 'phone', 'city', 'address'] as const); setErrors(r.fields); setFormError(r.form ?? ''); }
    finally { setBusy(false); }
  };
  return (
    <div className="mx-auto w-full max-w-3xl space-y-10 px-4 py-8 sm:px-6">
      <PageHead title="Store settings" text="How customers see your store and how VEYRA reaches you." />
      <form onSubmit={submit} noValidate className="space-y-5">
        {formError && <FormAlert>{formError}</FormAlert>}
        <TextArea label="About the store" optional rows={4} maxLength={1000} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} error={errors.description} hint="Shown to customers." />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Phone" type="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} error={errors.phone} hint="For VEYRA only." />
          <Field label="City" value={f.city} onChange={(e) => setF({ ...f, city: e.target.value })} error={errors.city} />
        </div>
        <Field label="Store or stock address" value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} error={errors.address} hint="Not shown to customers." />
        <Button type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save settings'}</Button>
      </form>
      <section className="bg-ivory p-6 text-sm">
        <h2 className="display text-xl">Checked when your store was approved</h2>
        <dl className="mt-3 grid gap-3 sm:grid-cols-2">
          <div><dt className="text-soft">Store name</dt><dd>{data.storeName}</dd></div>
          <div><dt className="text-soft">Business</dt><dd>{data.businessName || data.businessType}</dd></div>
          <div><dt className="text-soft">Account email</dt><dd>{data.email}</dd></div>
          <div><dt className="text-soft">Approved</dt><dd>{data.approvedAt ? formatDate(data.approvedAt) : '–'}</dd></div>
        </dl>
        <p className="mt-4">To change these, <Link to="/seller/support/new" className="link-drawn">contact VEYRA support</Link>.</p>
      </section>
    </div>
  );
}
