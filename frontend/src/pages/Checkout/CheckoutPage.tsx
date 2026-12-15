import { focusFirstError } from '@/utils/scroll';
import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { LoadingSkeleton } from '@/components/common/LoadingSkeleton';
import { Navigate, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { ChevronDown, LoaderCircle } from 'lucide-react';
import type { Order } from '@/types';
import { cities, deliveryMethods, FREE_DELIVERY_FROM, paymentMethods, type DeliveryMethod } from '@/data/checkout';
import { estimateDelivery, newOrderId, saveOrder } from '@/services/orders';
import { gateway } from '@/services/payments';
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

const feeFor = (m: DeliveryMethod, subtotal: number) => (m.freeEligible && subtotal >= FREE_DELIVERY_FROM ? 0 : m.fee);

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
  const { lines, subtotal, clear, loading: bagLoading } = useCart();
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
  const [paymentId, setPaymentId] = useState(paymentMethods[0].id);
  const [placing, setPlacing] = useState(false);
  const [summaryOpen, setSummaryOpen] = useState(false);

  const available = (m: DeliveryMethod) => !m.cities || !form.city || m.cities.includes(form.city);
  const delivery = deliveryMethods.find((m) => m.id === deliveryId && available(m)) ?? deliveryMethods[0];
  const collect = delivery.id === 'collect';
  const fee = feeFor(delivery, subtotal);
  const total = subtotal + fee;
  const errors = useMemo(() => (attempted ? validate(form, collect) : {}), [attempted, form, collect]);

  if (!lines.length && !placed.current) return bagLoading ? <LoadingSkeleton /> : <Navigate to="/cart" replace />;

  const bind = (name: keyof Form) => ({ name, value: form[name], error: errors[name], onChange: (e: { target: { value: string } }) => setForm((f) => ({ ...f, [name]: e.target.value })) });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (placing) return;
    setAttempted(true);
    if (Object.keys(validate(form, collect)).length) return focusFirstError(formRef.current!);
    setPlacing(true);
    const id = newOrderId();
    const payment = paymentMethods.find((m) => m.id === paymentId)!;
    const result = await gateway.pay({ methodId: payment.id, amount: total, currency: 'USD', reference: id });
    if (result.status === 'failed') {
      setPlacing(false);
      return toast(result.message ?? 'The payment did not go through. Nothing was charged.');
    }
    const now = new Date().toISOString();
    const order: Order = {
      id, placedAt: now, stage: 'placed', timeline: { placed: now },
      items: lines.map((l) => ({ productId: l.productId, colour: l.colour, size: l.size, quantity: l.quantity, unitPrice: l.product.price })),
      subtotal, deliveryFee: fee, total, deliveryMethod: delivery.name, paymentMethod: payment.name,
      customer: { fullName: `${form.firstName.trim()} ${form.lastName.trim()}`, email: form.email.trim(), phone: form.phone.trim() },
      address: { line1: collect ? 'Collection point' : form.line1.trim(), suburb: collect ? '' : form.suburb.trim(), city: form.city, instructions: form.instructions.trim() || undefined },
      estimated: estimateDelivery(delivery.days[1]),
    };
    saveOrder(order);
    placed.current = true;
    navigate(`/order-confirmation/${id}`, { replace: true });
    clear();
  };

  const summary = <Summary fee={fee} total={total} />;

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
          <p className="mt-3 border-l-2 border-champagne pl-4 text-sm text-soft">This is a demonstration checkout. No payment provider is connected, so no money will be taken and nothing will be shipped.</p>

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
                {cities.map((c) => <option key={c}>{c}</option>)}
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
              {deliveryMethods.map((m) => {
                const ok = available(m);
                const cost = feeFor(m, subtotal);
                return <ChoiceCard key={m.id} name="delivery" value={m.id} checked={delivery.id === m.id} onChange={() => setDeliveryId(m.id)} disabled={!ok} title={m.name} detail={ok ? m.detail : `Not available in ${form.city}`} aside={ok && (cost ? money(cost) : 'Free')} />;
              })}
            </div>
          </Section>

          <Section title="Payment method">
            <div role="radiogroup" aria-label="Payment method" className="space-y-2.5">
              {paymentMethods.map((m) => <ChoiceCard key={m.id} name="payment" value={m.id} checked={paymentId === m.id} onChange={() => setPaymentId(m.id)} title={m.name} detail={m.detail} />)}
            </div>
            <p className="mt-3 text-sm text-soft">These are placeholders. We will never ask for card or wallet details on this page.</p>
          </Section>

          <Button type="submit" disabled={placing} className="mt-10 min-h-14 w-full disabled:bg-ink disabled:text-paper">
            {placing ? <><LoaderCircle size={17} strokeWidth={1.6} className="animate-spin" />Placing your order</> : <>Place order, {money(total)}</>}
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

function Summary({ fee, total }: { fee: number; total: number }) {
  const { lines, subtotal } = useCart();
  return (
    <>
      <ul className="space-y-4">
        {lines.map((l) => (
          <li key={l.key} className="flex gap-4">
            <div className="relative h-20 w-15 shrink-0 overflow-hidden bg-beige"><Photo shot={l.image} alt="" ratio="3:4" sizes="60px" maxWidth={240} /></div>
            <div className="min-w-0 flex-1"><p className="leading-snug font-medium">{l.product.name}</p><p className="text-sm text-soft">{l.colour}{l.size !== 'One size' && `, size ${l.size}`}</p><p className="text-sm text-soft">Quantity {l.quantity}</p></div>
            <p className="tabular-nums">{money(l.lineTotal)}</p>
          </li>
        ))}
      </ul>
      <dl className="mt-6 space-y-2 border-t border-champagne/60 pt-5">
        <div className="flex justify-between text-soft"><dt>Subtotal</dt><dd className="tabular-nums">{money(subtotal)}</dd></div>
        <div className="flex justify-between text-soft"><dt>Delivery</dt><dd>{fee ? <Ticker value={money(fee)} /> : 'Free'}</dd></div>
        <div className="flex items-baseline justify-between pt-3"><dt className="font-medium">Total <span className="font-normal text-soft">USD</span></dt><dd><Ticker value={money(total)} className="display text-3xl" /></dd></div>
      </dl>
    </>
  );
}
