import { useState, type FormEvent } from 'react';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { useToast } from '@/context/ToastContext';
import { ApiError } from '@/services/api';
import { financeApi, type Finance, type NewAccount } from '@/services/seller';
import { Button } from '@/components/common/Button';
import { ChoiceCard } from '@/components/common/ChoiceCard';
import { Field, Select } from '@/components/common/Field';
import { formatDate, money } from '@/utils/format';
import { cn } from '@/utils/cn';

const BANKS = ['CBZ', 'Stanbic', 'Standard Chartered', 'FBC', 'Steward Bank', 'NMB', 'ZB Bank', 'CABS', 'BancABC', 'Ecobank', 'First Capital', 'Other'];
const WALLETS = ['EcoCash', 'OneMoney', 'InnBucks'];

/** What VEYRA owes the store for online orders, and how it gets paid. Till takings never appear here. */
export default function PayoutsPage() {
  useTitle('Payouts');
  const { toast } = useToast();
  const overview = useApi(financeApi.overview, []);
  const settlements = useApi(() => financeApi.settlements(), []);
  const payouts = useApi(financeApi.payouts, []);
  const [requesting, setRequesting] = useState(false);
  const f = overview.data;
  const refresh = () => { overview.retry(); settlements.retry(); payouts.retry(); };

  const request = async () => {
    if (!f || !window.confirm(`Ask VEYRA to pay you ${money(f.balances.available)}?`)) return;
    setRequesting(true);
    try { await financeApi.request(); toast('Requested. VEYRA finance will review it.'); refresh(); }
    catch (e) { toast(e instanceof ApiError ? e.message : 'We couldn’t send the request. Please try again.'); }
    finally { setRequesting(false); }
  };

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <h1 className="display text-4xl">Payouts</h1>
      <p className="mt-1 max-w-2xl text-soft">What VEYRA owes you for online orders. Customers pay VEYRA; once an order is confirmed and accepted, your share is released and paid to your account. Till takings are yours already and don’t appear here.</p>
      {!f ? <div className="skeleton mt-8 h-40" /> : (
        <>
          <dl className="mt-8 grid grid-cols-2 gap-3 lg:grid-cols-4">
            {(([f.balances.available < 0 ? ['You owe VEYRA', -f.balances.available, 'For refunds after you were paid. Taken from your next payout'] : ['Available', f.balances.available, 'Approved, ready to pay'], ['On the way', f.balances.pending, 'Waiting on the order or on VEYRA'],
               ['Being paid', f.balances.inPayout, 'In a payout'], ['Paid to you', f.balances.paid, 'All time']]) as [string, number, string][]).map(([k, v, note]) => (
              <div key={k} className={cn('p-5', k === 'Available' || k === 'You owe VEYRA' ? 'bg-ink text-paper' : 'bg-ivory')}>
                <dt className="text-sm opacity-70">{k}</dt><dd className="display mt-1 text-3xl tabular-nums">{money(v)}</dd>
                <dd className="mt-1 text-xs opacity-70">{note}</dd>
              </div>
            ))}
          </dl>
          <div className="mt-4 flex flex-wrap items-center gap-4">
            <Button onClick={request} disabled={!f.canRequest || requesting}>{requesting ? 'Requesting' : f.balances.available > 0 ? `Request payout of ${money(f.balances.available)}` : 'Request payout'}</Button>
            <p className="text-sm text-soft">{[!f.account && 'Add your payout details first.', f.minimumPayout > 0 && `Smallest payout ${money(f.minimumPayout)}.`,
              `Your share of an order is released ${f.releaseAfter.toLowerCase().replace(' (default)', '')}.`].filter(Boolean).join(' ')}</p>
          </div>
        </>
      )}

      <div className="mt-12 grid gap-12 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-12">
          <section>
            <h2 className="display text-2xl">By order</h2>
            {!settlements.data ? <div className="skeleton mt-4 h-40" /> : !settlements.data.results.length ? <p className="mt-3 text-soft">Nothing yet. Paid orders appear here.</p> : (
              <table className="mt-4 w-full text-left text-sm">
                <thead className="border-b border-ink text-soft"><tr><th className="py-2 font-normal">Order</th><th className="font-normal">Status</th><th className="text-right font-normal">Amount</th></tr></thead>
                <tbody>{settlements.data.results.map((s) => (
                  <tr key={s.id} className="border-b border-line">
                    <td className="py-3">{s.shipment}{s.kind === 'recovery' && <span className="block text-soft">Refunded after payment</span>}</td>
                    <td>{s.statusLabel}{s.payoutNumber && <span className="block text-soft">{s.payoutNumber}{s.paidOn && `, ${formatDate(s.paidOn)}`}</span>}{s.statusNote && s.kind === 'payable' && <span className="block text-soft">{s.statusNote}</span>}</td>
                    <td className="text-right tabular-nums">{money(s.amount)}</td>
                  </tr>
                ))}</tbody>
              </table>
            )}
          </section>
          <section>
            <h2 className="display text-2xl">Payouts</h2>
            {!payouts.data ? <div className="skeleton mt-4 h-24" /> : !payouts.data.length ? <p className="mt-3 text-soft">No payouts yet.</p> : (
              <ul className="mt-4 divide-y divide-line border-y border-line">
                {payouts.data.map((p) => (
                  <li key={p.number} className="flex flex-wrap items-baseline justify-between gap-2 py-3">
                    <div><p className="font-medium">{p.number}</p><p className="text-sm text-soft">{p.settlements.join(', ')}</p></div>
                    <div className="text-right text-sm">
                      <p className="text-base tabular-nums">{money(p.amountPaid ?? p.amount)}</p>
                      <p className="text-soft">{p.status === 'paid' ? `Paid ${formatDate(p.paidOn!)} · ref ${p.reference}` : p.statusLabel}{p.reason && ` · ${p.reason}`}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
        {f && <Details f={f} onSaved={overview.retry} />}
      </div>
    </div>
  );
}

function Details({ f, onSaved }: { f: Finance; onSaved: () => void }) {
  const { toast } = useToast();
  const [editing, setEditing] = useState(!f.account && !f.pendingAccount);
  const [form, setForm] = useState<NewAccount>({ method: 'bank_transfer', accountName: '', number: '', bankName: '', branch: '', mobileProvider: 'EcoCash' });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const bank = form.method === 'bank_transfer';
  const set = (k: keyof NewAccount) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setErrors({});
    try { await financeApi.submitAccount(form); toast('Sent. VEYRA finance will verify your details before using them.'); setEditing(false); onSaved(); }
    catch (err) {
      if (err instanceof ApiError && Object.keys(err.fields).length) setErrors(Object.fromEntries(Object.entries(err.fields).map(([k, v]) => [k, v[0]])));
      else toast(err instanceof ApiError ? err.message : 'That didn’t save. Please try again.');
    } finally { setBusy(false); }
  };

  return (
    <section className="space-y-4 self-start bg-ivory p-6">
      <h2 className="display text-2xl">Where we pay you</h2>
      {f.account ? (
        <p>{f.account.accountName}<br />{f.account.methodLabel}, {f.account.bankName || f.account.mobileProvider} <span className="tabular-nums">{f.account.number}</span>
          <span className="mt-1 block text-sm text-soft">Verified</span></p>
      ) : <p className="text-soft">No verified details yet, so VEYRA can’t pay you.</p>}
      {f.pendingAccount && (
        <p className="border-l-2 border-ink pl-3 text-sm">
          {f.pendingAccount.status === 'rejected' ? <>Your new details ({f.pendingAccount.number}) weren’t accepted: {f.pendingAccount.reviewNote}</>
            : <>New details ({f.pendingAccount.methodLabel.toLowerCase()} {f.pendingAccount.number}) are waiting to be verified. {f.account ? 'Until then we pay to the details above.' : ''}</>}
        </p>
      )}
      {!editing ? <button type="button" onClick={() => setEditing(true)} className="link-drawn text-sm">{f.account || f.pendingAccount ? 'Change payout details' : 'Add payout details'}</button> : (
        <form onSubmit={save} className="space-y-3" noValidate>
          <div role="radiogroup" aria-label="Paid by" className="space-y-2">
            <ChoiceCard name="method" value="bank_transfer" checked={bank} onChange={() => setForm({ ...form, method: 'bank_transfer' })} title="Bank transfer" detail="To a Zimbabwean bank account" />
            <ChoiceCard name="method" value="mobile_money" checked={!bank} onChange={() => setForm({ ...form, method: 'mobile_money' })} title="Mobile money" detail="EcoCash, OneMoney or InnBucks" />
          </div>
          <Field label="Name on the account" value={form.accountName} error={errors.accountName} onChange={set('accountName')} />
          {bank ? <>
            <Select label="Bank" value={form.bankName} error={errors.bankName} onChange={set('bankName')}><option value="">Choose</option>{BANKS.map((b) => <option key={b}>{b}</option>)}</Select>
            <Field label="Branch" optional value={form.branch} onChange={set('branch')} />
            <Field label="Account number" inputMode="numeric" autoComplete="off" value={form.number} error={errors.number} onChange={set('number')} />
          </> : <>
            <Select label="Service" value={form.mobileProvider} error={errors.mobileProvider} onChange={set('mobileProvider')}>{WALLETS.map((w) => <option key={w}>{w}</option>)}</Select>
            <Field label="Mobile number" inputMode="tel" autoComplete="off" value={form.number} error={errors.number} onChange={set('number')} />
          </>}
          <p className="text-xs text-soft">For your protection, new details are checked by VEYRA finance before any money is sent to them. Only the last four digits are ever shown.</p>
          <div className="flex gap-3"><Button type="submit" disabled={busy}>{busy ? 'Sending' : 'Send for verification'}</Button>{(f.account || f.pendingAccount) && <Button variant="outline" onClick={() => setEditing(false)}>Cancel</Button>}</div>
        </form>
      )}
    </section>
  );
}
