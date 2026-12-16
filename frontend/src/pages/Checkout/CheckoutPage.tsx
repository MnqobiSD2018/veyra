import { focusFirstError } from '@/utils/scroll';
import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { LoadingSkeleton } from '@/components/common/LoadingSkeleton';
import { Navigate, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { ChevronDown, LoaderCircle } from 'lucide-react';
import { checkoutApi, type CheckoutOptions, type Quote } from '@/services/orders';
import { ApiError } from '@/services/api';
import { useApi } from '@/hooks/useApi';
import { useAuth } from '@/context/AuthContext';
import { useCart } from '@/context/CartContext';
import { useToast } from '@/context/ToastContext';
import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { ChoiceCard } from '@/components/common/ChoiceCard';
import { Field, Select, TextArea } from '@/components/common/Field';
import { Photo } from '@/components/common/Photo';
import { Ticker } from '@/components/common/Ticker';
import { money } from '@/utils/format';
import { EASE } from '@/utils/motion';
import { isEmail, isZimPhone } from '@/utils/validation';
import { cn } from '@/utils/cn';

type Form = { firstName: string; lastName: string; email: string; phone: string; line1: string; suburb: string; city: string; instructions: string };
type Errors = Partial<Record<keyof Form, string>>;

type Method = CheckoutOptions['deliveryMethods'][number];
/** A guide price for the method list; the quote from the server is what is charged. */
const feeFor = (m: Method, subtotal: number) => (m.freeFrom !== null && subtotal >= m.freeFrom ? 0 : m.fee);
/** Server field names → this form's fields. */
const FIELD: Record<string, keyof Form> = { fullName: 'lastName', email: 'email', phone: 'phone', addressLine1: 'line1', suburb: 'suburb', city: 'city', instructions: 'instructions' };

function validate(f: Form, collect: boolean): Errors {
  const e: Errors = {};
  if (!f.firstName.trim()) e.firstName = 'Enter your first name.';
  if (!f.lastName.trim()) e.lastName = 'Enter your last name.';
  if (!isEmail(f.email)) e.email = 'Enter an email address like name@example.com.';
  if (!isZimPhone(f.phone)) e.phone = 'Enter a Zimbabwean mobile number, such as 077 123 4567.';
  if (!f.city) e.city = 'Choose your nearest city or town.';
  if (!collect && !f.line1.trim()) e.line1 = 'Enter your street address.';
  if (!collect && !f.suburb.trim()) e.suburb = 'Enter your suburb or area.';
  return e;
}

export default function CheckoutPage() {
  useTitle('Checkout');
  const navigate = useNavigate();
  const { lines, subtotal, refresh, loading: bagLoading } = useCart();
  const { data: options, error: optionsError, retry } = useApi(checkoutApi.options, []);
  const { user, addresses } = useAuth();
  const { toast } = useToast();
  const saved = addresses.find((a) => a.isDefault) ?? addresses[0];
  const formRef = useRef<HTMLFormElement>(null);
  const placed = useRef(false);

  const [form, setForm] = useState<Form>({
    firstName: user?.firstName ?? '', lastName: user?.lastName ?? '', email: user?.email ?? '', phone: user?.phone || saved?.phone || '',
    line1: saved?.line1 ?? '', suburb: saved?.suburb ?? '', city: saved?.city ?? '', instructions: '',
  });
  // The account loads from the server after a page refresh: fill any still-empty fields once it arrives.
  const prefilled = useRef(false);
  useEffect(() => {
    if (prefilled.current || !user) return;
    prefilled.current = true;
    const from: Partial<Form> = {
      firstName: user.firstName, lastName: user.lastName, email: user.email, phone: user.phone || saved?.phone,
      line1: saved?.line1, suburb: saved?.suburb, city: saved?.city,
    };
    setForm((f) => Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v || from[k as keyof Form] || ''])) as Form);
  }, [user, saved]);
  const [attempted, setAttempted] = useState(false);
  const [deliveryId, setDeliveryId] = useState('standard');
  const [paymentId, setPaymentId] = useState('');
  const [placing, setPlacing] = useState(false);
  const [summaryOpen, setSummaryOpen] = useState(false);
  const [serverErrors, setServerErrors] = useState<Errors>({});
  const [codeInput, setCodeInput] = useState('');
  const [code, setCode] = useState('');

  const methods = options?.deliveryMethods ?? [];
  const available = (m: Method) => !m.cities || !form.city || m.cities.includes(form.city);
  const delivery = methods.find((m) => m.code === deliveryId && available(m)) ?? methods.find(available);
  const collect = !!delivery?.collection;
  const payment = options?.paymentMethods.find((m) => m.code === paymentId) ?? options?.paymentMethods[0];

  // The totals come from the server, worked out from the bag it holds. Asked again whenever the bag, city or method changes.
  const [quote, setQuote] = useState<Quote | null>(null);
  const bagKey = lines.map((l) => `${l.key}:${l.quantity}:${l.unitPrice}`).join(',');
  useEffect(() => {
    if (!form.city || !delivery || !lines.length) { setQuote(null); return; }
    let live = true;
    const t = setTimeout(() => checkoutApi.quote(form.city, delivery.code, code).then((q) => { if (live) setQuote(q); }, () => { if (live) setQuote(null); }), 150);
    return () => { live = false; clearTimeout(t); };
  }, [form.city, delivery?.code, bagKey, code]); // eslint-disable-line react-hooks/exhaustive-deps
  const fee = quote ? quote.deliveryTotal : null;
  const total = quote ? quote.total : subtotal;
  const errors = useMemo(() => ({ ...(attempted ? validate(form, collect) : {}), ...serverErrors }), [attempted, form, collect, serverErrors]);

  if (!lines.length && !placed.current) return bagLoading ? <LoadingSkeleton /> : <Navigate to="/cart" replace />;
  if (optionsError) return <div className="shell py-24"><p role="alert">We couldn’t load checkout. <button type="button" className="link-drawn" onClick={retry}>Try again</button></p></div>;
  if (!options || !delivery) return <LoadingSkeleton />;

  const bind = (name: keyof Form) => ({ name, value: form[name], error: errors[name], onChange: (e: { target: { value: string } }) => { setForm((f) => ({ ...f, [name]: e.target.value })); setServerErrors((x) => ({ ...x, [name]: undefined })); } });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (placing) return;
    setAttempted(true);
    if (Object.keys(validate(form, collect)).length) return focusFirstError(formRef.current!);
    if (!quote || !payment) return toast('Choose your city to see the delivery cost first.');
    setPlacing(true);
    try {
      const { order } = await checkoutApi.place({
        email: form.email.trim(), fullName: `${form.firstName.trim()} ${form.lastName.trim()}`, phone: form.phone.trim(),
        addressLine1: collect ? '' : form.line1.trim(), suburb: collect ? '' : form.suburb.trim(), city: form.city,
        instructions: collect ? '' : form.instructions.trim(), deliveryMethod: delivery.code, paymentMethod: payment.code,
        expectedTotal: quote.total, couponCode: quote.coupon?.code ?? '',
      });
      placed.current = true;
      navigate(`/order-confirmation/${order.number}`, { replace: true });
      refresh(); // the server emptied the bag
    } catch (err) {
      setPlacing(false);
      if (!(err instanceof ApiError)) return toast('We couldn’t place your order. Please try again.');
      if (err.fields.coupon_code || err.fields.couponCode) { setCode(''); toast((err.fields.coupon_code ?? err.fields.couponCode)[0]); return; }
      const mapped = Object.fromEntries(Object.entries(err.fields).flatMap(([k, v]) => (FIELD[k] ? [[FIELD[k], v[0]]] : [])));
      if (Object.keys(mapped).length) { setServerErrors(mapped); requestAnimationFrame(() => focusFirstError(formRef.current!)); }
      else toast(err.message);
      if (err.status === 409) { setQuote(null); refresh(); } // the bag or prices changed: show the shopper what changed
    }
  };

  const summary = <Summary fee={fee} total={total} parts={quote?.parts} quote={quote} />;

  return (
    <div className="lg:grid lg:min-h-dvh lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
      {/* Mobile: the summary folds away above the form. */}
      <div className="border-b border-line bg-ivory lg:hidden">
        <button type="button" aria-expanded={summaryOpen} onClick={() => setSummaryOpen(!summaryOpen)} className="flex min-h-14 w-full items-center justify-between px-[clamp(1rem,4vw,3.5rem)]">
          <span className="flex items-center gap-2">{summaryOpen ? 'Hide' : 'Show'} order summary<ChevronDown size={16} strokeWidth={1.5} className={cn('transition-transform duration-300', summaryOpen && 'rotate-180')} /></span>
          <Ticker value={money(total)} className="font-medium" />
        </button>
        <AnimatePresence initial={false}>{summaryOpen && <motion.div className="overflow-hidden" initial={{ height: 0 }} animate={{ height: 'auto' }} exit={{ height: 0 }} transition={{ duration: 0.4, ease: EASE }}><div className="px-[clamp(1rem,4vw,3.5rem)] pb-6">{summary}</div></motion.div>}</AnimatePresence>
      </div>

      <div className="px-[clamp(1rem,4vw,3.5rem)] pt-8 pb-20 lg:pt-14 lg:pr-16 xl:pr-24">
        <form ref={formRef} onSubmit={submit} noValidate className="mx-auto max-w-xl lg:mr-0">
          <h1 className="display text-[clamp(2.4rem,5vw,4rem)]">Checkout</h1>
          <p className="mt-3 border-l-2 border-champagne pl-4 text-sm text-soft">We hold your pieces while you pay. Your order goes ahead once we have confirmed your payment.</p>

          <Section title="Your details">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="First name" autoComplete="given-name" {...bind('firstName')} />
              <Field label="Last name" autoComplete="family-name" {...bind('lastName')} />
              <Field label="Email" type="email" autoComplete="email" inputMode="email" {...bind('email')} />
              <Field label="Phone number" type="tel" autoComplete="tel" inputMode="tel" placeholder="077 123 4567" {...bind('phone')} />
            </div>
          </Section>

          <Section title="Delivery address">
            <div className="grid gap-4 sm:grid-cols-2">
              <Select label="City or town" autoComplete="address-level2" className="sm:col-span-2" {...bind('city')}>
                <option value="" disabled>Choose a city or town</option>
                {options.cities.map((c) => <option key={c}>{c}</option>)}
              </Select>
              {!collect && <>
                <Field label="Street address" autoComplete="address-line1" className="sm:col-span-2" {...bind('line1')} />
                <Field label="Suburb or area" autoComplete="address-level3" className="sm:col-span-2" {...bind('suburb')} />
                <TextArea label="Delivery instructions" optional className="sm:col-span-2" placeholder="Gate colour, landmark, best time to call" {...bind('instructions')} />
              </>}
            </div>
          </Section>

          <Section title="Delivery method">
            <div role="radiogroup" aria-label="Delivery method" className="space-y-2.5">
              {methods.map((m) => {
                const ok = available(m);
                const cost = feeFor(m, subtotal);
                return <ChoiceCard key={m.code} name="delivery" value={m.code} checked={delivery.code === m.code} onChange={() => setDeliveryId(m.code)} disabled={!ok} title={m.name} detail={ok ? m.detail : `Not available in ${form.city}`} aside={ok && (cost ? money(cost) : 'Free')} />;
              })}
            </div>
          </Section>

          <Section title="Payment method">
            <div role="radiogroup" aria-label="Payment method" className="space-y-2.5">
              {options.paymentMethods.map((m) => <ChoiceCard key={m.code} name="payment" value={m.code} checked={payment?.code === m.code} onChange={() => setPaymentId(m.code)} title={m.name} detail={m.detail} />)}
            </div>
            <p className="mt-3 text-sm text-soft">Card and mobile money payments are coming soon. We will never ask for card or wallet details on this page.</p>
          </Section>

          <Section title="Promo code">
            <div className="flex items-start gap-3">
              <Field label="Code" optional className="flex-1" autoComplete="off" value={codeInput} error={code && quote?.couponError ? quote.couponError : undefined}
                hint={quote?.coupon ? `${quote.coupon.code} applied${quote.coupon.description ? `: ${quote.coupon.description}` : ''}.` : code && !form.city ? 'Choose your city above and we’ll check the code.' : 'Codes don’t apply to $2 Edit or sale pieces.'}
                onChange={(e) => setCodeInput(e.target.value.toUpperCase())} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); setCode(codeInput.trim()); } }} />
              {quote?.coupon && code
                ? <Button variant="outline" className="mt-7 min-h-12" onClick={() => { setCode(''); setCodeInput(''); }}>Remove</Button>
                : <Button variant="outline" className="mt-7 min-h-12" disabled={!codeInput.trim()} onClick={() => setCode(codeInput.trim())}>Apply</Button>}
            </div>
          </Section>

          <Button type="submit" disabled={placing} className="mt-10 min-h-14 w-full disabled:bg-ink disabled:text-paper">
            {placing ? <><LoaderCircle size={17} strokeWidth={1.6} className="animate-spin" />Placing your order</> : quote ? <>Place order, {money(total)}</> : <>Place order</>}
          </Button>
        </form>
      </div>

      <aside aria-label="Order summary" className="hidden border-l border-line bg-ivory lg:block">
        <div className="sticky top-20 max-h-[calc(100dvh-5rem)] max-w-lg overflow-y-auto p-12 xl:p-16"><h2 className="display mb-6 text-3xl">Order summary</h2>{summary}</div>
      </aside>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <section className="mt-10"><h2 className="display mb-5 text-2xl">{title}</h2>{children}</section>;
}

function Summary({ fee, total, parts, quote }: { fee: number | null; total: number; parts?: Quote['parts']; quote: Quote | null }) {
  const { lines, subtotal } = useCart();
  return (
    <>
      <ul className="space-y-4">
        {lines.map((l) => (
          <li key={l.key} className="flex gap-4">
            <div className="relative h-20 w-15 shrink-0 overflow-hidden bg-beige"><Photo shot={l.image} alt="" ratio="3:4" sizes="60px" maxWidth={240} /></div>
            <div className="min-w-0 flex-1"><p className="leading-snug font-medium">{l.product.name}</p><p className="text-sm text-soft">{l.colour}{l.size !== 'One size' && `, size ${l.size}`}</p><p className="text-sm text-soft">Quantity {l.quantity}</p></div>
            <div className="text-right tabular-nums"><p>{money(l.lineTotal)}</p>{l.product.originalPrice && l.product.offer && <s className="text-sm text-muted">{money(l.product.originalPrice * l.quantity)}</s>}</div>
          </li>
        ))}
      </ul>
      <dl className="mt-6 space-y-2 border-t border-champagne/60 pt-5">
        <div className="flex justify-between text-soft"><dt>Subtotal</dt><dd className="tabular-nums">{money(subtotal)}</dd></div>
        {quote && quote.discountTotal > 0 && <div className="flex justify-between"><dt>Code {quote.coupon?.code}</dt><dd className="tabular-nums">−{money(quote.discountTotal)}</dd></div>}
        <div className="flex justify-between text-soft"><dt>Delivery{parts && parts.length > 1 && `, ${parts.length} shipments`}</dt><dd>{fee === null ? 'Choose a city' : fee ? <Ticker value={money(fee)} /> : 'Free'}</dd></div>
        {parts && parts.length > 1 && (
          <div className="space-y-1 pl-3 text-sm text-soft">
            {parts.map((p) => <div key={p.sellerName} className="flex justify-between"><span>From {p.sellerName}</span><span className="tabular-nums">{p.deliveryFee ? money(p.deliveryFee) : 'Free'}</span></div>)}
            <p className="pt-1">Pieces from different sellers arrive separately.</p>
          </div>
        )}
        {quote && quote.promotionSavings > 0 && <p className="text-sm text-soft">You save {money(quote.promotionSavings)} with $2 Edit and sale prices.</p>}
        <div className="flex items-baseline justify-between pt-3"><dt className="font-medium">Total <span className="font-normal text-soft">USD</span></dt><dd><Ticker value={money(total)} className="display text-3xl" /></dd></div>
      </dl>
    </>
  );
}
