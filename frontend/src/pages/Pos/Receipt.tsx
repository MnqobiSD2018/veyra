import { Download, Printer } from 'lucide-react';
import { Logo } from '@/components/common/Logo';
import { posApi, type Sale } from '@/services/pos';
import { buttonClass } from '@/components/common/Button';
import { formatDate, money } from '@/utils/format';

/** The receipt as the customer gets it. `data-print` makes it the only thing that prints. */
export function Receipt({ sale, store }: { sale: Sale; store: string }) {
  const reversed = sale.status === 'reversed';
  return (
    <div data-print className="mx-auto w-full max-w-[22rem] bg-paper p-6 text-sm shadow-[0_1px_0_var(--color-line)] print:max-w-none print:p-0 print:shadow-none">
      <div className="text-center"><Logo className="mx-auto h-4" /><p className="mt-3 font-medium">{store}</p><p className="text-xs text-soft">{sale.location}</p></div>
      <dl className="mt-5 space-y-0.5 text-xs text-soft">
        <div className="flex justify-between"><dt>Receipt</dt><dd className="font-medium text-ink">{sale.number}</dd></div>
        <div className="flex justify-between"><dt>Date</dt><dd>{formatDate(sale.createdAt, true)}</dd></div>
        <div className="flex justify-between"><dt>Served by</dt><dd>{sale.cashier}</dd></div>
        {sale.customerName && <div className="flex justify-between"><dt>Customer</dt><dd>{sale.customerName}</dd></div>}
      </dl>
      <ul className="mt-4 space-y-3 border-y border-dashed border-line py-4">
        {sale.lines.map((l, i) => (
          <li key={i}>
            <div className="flex justify-between gap-3"><span className="font-medium">{l.productName}</span><span className="tabular-nums">{money(l.lineTotal)}</span></div>
            <p className="text-xs text-soft">{l.colour}{l.size !== 'One size' && `, size ${l.size}`} · {l.quantity} × {money(l.unitPrice)}</p>
          </li>
        ))}
      </ul>
      <dl className="mt-3 space-y-1">
        <div className="flex items-baseline justify-between"><dt className="font-medium">Total</dt><dd className="display text-2xl tabular-nums">{money(sale.total)}</dd></div>
        <div className="flex justify-between text-xs text-soft"><dt>Paid by</dt><dd>{sale.paymentMethodName}</dd></div>
        {sale.paymentReference && <div className="flex justify-between text-xs text-soft"><dt>Reference</dt><dd>{sale.paymentReference}</dd></div>}
        {sale.amountTendered !== null && <>
          <div className="flex justify-between text-xs text-soft"><dt>Cash received</dt><dd className="tabular-nums">{money(sale.amountTendered)}</dd></div>
          <div className="flex justify-between text-xs text-soft"><dt>Change</dt><dd className="tabular-nums">{money(sale.changeGiven ?? 0)}</dd></div>
        </>}
      </dl>
      {reversed && <p className="mt-4 border border-ink p-2 text-center text-xs font-medium">REVERSED {sale.reversedAt && formatDate(sale.reversedAt, true)}<span className="block font-normal text-soft">{sale.reversalReason}</span></p>}
      <p className="mt-5 text-center text-xs text-soft">Thank you for shopping with us.<br />Prices in US dollars.</p>
    </div>
  );
}

export function ReceiptActions({ number }: { number: string }) {
  return (
    <div className="flex flex-wrap gap-2 print:hidden">
      <button type="button" onClick={() => window.print()} className={buttonClass('outline', 'min-h-11 px-5')}><Printer size={16} strokeWidth={1.5} />Print</button>
      <a href={posApi.receiptUrl(number)} download className={buttonClass('outline', 'min-h-11 px-5')}><Download size={16} strokeWidth={1.5} />PDF</a>
    </div>
  );
}
