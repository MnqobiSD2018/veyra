import { useMemo, useState, type FormEvent } from 'react';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { useToast } from '@/context/ToastContext';
import { ApiError } from '@/services/api';
import { dealsApi, type Deal, type DealOptions, type DealTerms } from '@/services/seller';
import { Button } from '@/components/common/Button';
import { Checkbox } from '@/components/common/Checkbox';
import { Field, Select } from '@/components/common/Field';
import { FormAlert } from '@/components/common/FormAlert';
import { Photo } from '@/components/common/Photo';
import { formatDate, money } from '@/utils/format';
import { cn } from '@/utils/cn';

const day = (offset = 0) => { const d = new Date(); d.setDate(d.getDate() + offset); return d.toLocaleDateString('en-CA'); };
const FUNDING = { veyra: 'VEYRA currently pays the whole discount.', seller: 'You currently pay the whole discount.', shared: 'You and VEYRA currently share the discount.' } as const;
const STATE: Record<string, [string, string]> = {
  live: ['Live', 'bg-ink text-paper'], scheduled: ['Starts soon', 'bg-beige'], sold_out: ['Sold out at $2', 'bg-beige'],
  submitted: ['Waiting for VEYRA', 'bg-champagne/40'], rejected: ['Not accepted', 'bg-sale/10 text-sale'], withdrawn: ['Withdrawn', 'bg-ivory text-soft'],
  removed: ['Removed by VEYRA', 'bg-sale/10 text-sale'], ended: ['Ended', 'bg-ivory text-soft'],
};

/** The store's $2 Edit: what a piece would earn at $2, offering it, and how each deal is doing. Owner only. */
export default function DealsPage() {
  useTitle('The $2 Edit');
  const options = useApi(dealsApi.options, []);
  const deals = useApi(dealsApi.list, []);
  const refresh = () => { options.retry(); deals.retry(); };
  const o = options.data;
  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <h1 className="display text-4xl">The $2 Edit</h1>
      <p className="mt-1 max-w-2xl text-soft">
        Offer a piece at exactly $2 for a set number and time. It brings shoppers to your store. VEYRA reviews every offer, and you
        see what you’ll earn before you send it.{o && ` ${FUNDING[o.funding]}`}
      </p>
      <div className="mt-10 grid gap-12 lg:grid-cols-[minmax(0,1fr)_24rem]">
        <section aria-labelledby="yours">
          <h2 id="yours" className="display text-2xl">Your deals</h2>
          {!deals.data ? <div className="skeleton mt-5 h-32" /> : !deals.data.length
            ? <p className="mt-4 text-soft">Nothing yet. Choose a piece to offer.</p>
            : <ul className="mt-4 divide-y divide-line border-y border-line">{deals.data.map((d) => <DealRow key={d.id} deal={d} onChange={refresh} />)}</ul>}
        </section>
        <section aria-labelledby="offer" className="lg:sticky lg:top-24 lg:self-start">
          <h2 id="offer" className="display text-2xl">Offer a piece</h2>
          {!o ? <div className="skeleton mt-5 h-64" /> : <OfferForm options={o} onDone={refresh} />}
        </section>
      </div>
    </div>
  );
}

function DealRow({ deal: d, onChange }: { deal: Deal; onChange: () => void }) {
  const { toast } = useToast();
  const [label, tone] = STATE[d.state] ?? [d.statusLabel, 'bg-ivory'];
  const withdraw = async () => {
    if (!window.confirm(`Take ${d.product.name} out of the $2 Edit? Orders already placed keep their $2 price.`)) return;
    try { await dealsApi.withdraw(d.id); toast('Withdrawn.'); onChange(); }
    catch (e) { toast(e instanceof ApiError ? e.message : 'We couldn’t withdraw it. Please try again.'); }
  };
  return (
    <li className="flex gap-4 py-5">
      <div className="relative h-24 w-18 shrink-0 overflow-hidden bg-ivory">{d.product.photoId && <Photo shot={d.product.photoId} alt="" ratio="3:4" sizes="72px" maxWidth={240} />}</div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="font-medium">{d.product.name}</p>
          <span className={cn('px-2 py-0.5 text-xs', tone)}>{label}</span>
        </div>
        <p className="mt-1 text-sm text-soft">
          {money(d.price)} instead of {money(d.regularPrice)} · you earn {money(d.sellerUnitPayable)} each · {d.unitsLeft} of {d.unitsOffered} left
        </p>
        <p className="text-sm text-soft">{formatDate(d.startsAt)}{d.endsAt && ` to ${formatDate(d.endsAt)}`} · up to {d.perOrderLimit} per order</p>
        {d.sales.unitsSold > 0 && <p className="mt-1 text-sm">Sold {d.sales.unitsSold} in {d.sales.orders} order{d.sales.orders === 1 ? '' : 's'} · you earned {money(d.sales.sellerEarned)}</p>}
        {d.decisionNote && <p className="mt-1 text-sm text-soft">VEYRA: {d.decisionNote}</p>}
      </div>
      {(d.status === 'submitted' || d.status === 'approved') && <button type="button" onClick={withdraw} className="link-drawn self-start text-sm">Withdraw</button>}
    </li>
  );
}

function Terms({ t }: { t: DealTerms }) {
  const rows: [string, string, boolean?][] = [
    ['Usual price', money(t.regularPrice)],
    ['$2 Edit price', money(t.dealPrice), true],
    ['Discount', money(t.discount)],
    ['Your part of it', money(t.sellerContribution)],
    ['VEYRA’s part of it', money(t.veyraContribution)],
    ['You usually earn', `${money(t.supplierPrice)} each`],
    ['At $2 you earn', `${money(t.sellerUnitPayable)} each`, true],
    ['VEYRA’s usual commission', `${money(t.usualMarkup)} each`],
    [t.veyraUnitKeeps < 0 ? 'VEYRA pays to sell it' : 'VEYRA keeps at $2', `${money(Math.abs(t.veyraUnitKeeps))} each`],
  ];
  return (
    <dl className="mt-4 divide-y divide-line border-y border-line text-sm">
      {rows.map(([k, v, strong]) => <div key={k} className="flex justify-between py-2"><dt className="text-soft">{k}</dt><dd className={cn('tabular-nums', strong && 'font-medium')}>{v}</dd></div>)}
    </dl>
  );
}

function OfferForm({ options: o, onDone }: { options: DealOptions; onDone: () => void }) {
  const { toast } = useToast();
  const [productId, setProductId] = useState('');
  const [units, setUnits] = useState('5');
  const [starts, setStarts] = useState(day());
  const [ends, setEnds] = useState(day(Math.min(7, o.maxDays)));
  const [agree, setAgree] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const pick = useMemo(() => o.products.find((p) => String(p.product.id) === productId), [o, productId]);
  const usable = o.products.filter((p) => p.terms);

  if (!o.products.length) return <p className="mt-4 text-soft">You have no pieces on sale yet. Once VEYRA has approved a piece and its price, you can offer it here.</p>;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!pick?.terms) return setErrors({ product: 'Choose a piece.' });
    setBusy(true);
    setErrors({});
    try {
      const startsAt = starts === day() ? null : new Date(`${starts}T00:00:00`).toISOString();
      await dealsApi.submit({ product: pick.product.id, units: Number(units), startsAt, endsAt: new Date(`${ends}T23:59:00`).toISOString(), price: '2.00', agree });
      toast('Sent to VEYRA for review.');
      setProductId(''); setAgree(false);
      onDone();
    } catch (err) {
      if (err instanceof ApiError) setErrors({ ...Object.fromEntries(Object.entries(err.fields).map(([k, v]) => [k, v[0]])), ...(Object.keys(err.fields).length ? {} : { form: err.message }) });
      else setErrors({ form: 'We couldn’t send it. Please try again.' });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate className="mt-4 space-y-4">
      {errors.form && <FormAlert>{errors.form}</FormAlert>}
      <Select label="Piece" value={productId} error={errors.product} onChange={(e) => { setProductId(e.target.value); setAgree(false); }}>
        <option value="">{usable.length ? 'Choose a piece' : 'No pieces can join right now'}</option>
        {o.products.map((p) => <option key={p.product.id} value={p.product.id} disabled={!p.terms}>{p.product.name}{p.terms ? ` · ${money(p.terms.regularPrice)}` : ` · ${p.reason}`}</option>)}
      </Select>
      {pick?.terms && <Terms t={pick.terms} />}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Price" value="$2.00" readOnly hint="Every piece is exactly $2." />
        <Field label="How many" type="number" inputMode="numeric" min={1} max={pick?.stock} value={units} error={errors.units} hint={pick ? `${pick.stock} in stock` : undefined} onChange={(e) => setUnits(e.target.value)} />
        <Field label="From" type="date" min={day()} value={starts} error={errors.startsAt} onChange={(e) => setStarts(e.target.value)} />
        <Field label="Until" type="date" min={starts} value={ends} error={errors.endsAt} hint={`Up to ${o.maxDays} days`} onChange={(e) => setEnds(e.target.value)} />
      </div>
      <p className="text-sm text-soft">Shoppers can buy up to {o.perOrderLimit} per order. It leaves the $2 Edit when they’re gone or the time is up.</p>
      {pick?.terms && (
        <Checkbox checked={agree} onChange={setAgree} error={errors.agree}>
          I confirm {pick.product.name} sells for exactly $2.00 and I’ll be paid {money(pick.terms.sellerUnitPayable)} for each one sold.
        </Checkbox>
      )}
      <Button type="submit" className="w-full" disabled={busy || !pick?.terms || !agree}>{busy ? 'Sending' : 'Send to VEYRA'}</Button>
    </form>
  );
}
