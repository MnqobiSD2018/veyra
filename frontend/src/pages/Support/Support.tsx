import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { supportApi, type NewTicket, type Ticket, type TicketSummary } from '@/services/support';
import { ApiError } from '@/services/api';
import { Button } from '@/components/common/Button';
import { Field, Select, TextArea } from '@/components/common/Field';
import { FormAlert } from '@/components/common/FormAlert';
import { LoadingSkeleton } from '@/components/common/LoadingSkeleton';
import { PanelHead } from '@/pages/Account/PanelHead';
import { focusFirstError } from '@/utils/scroll';
import { formatDate } from '@/utils/format';
import { cn } from '@/utils/cn';

/*
 * Conversations with VEYRA's support team. Customers see theirs under Account → Support, sellers under the seller
 * area, and someone without an account opens theirs from the private link we emailed them.
 */

type Audience = 'customer' | 'seller';
const home = (a: Audience) => (a === 'seller' ? '/seller/support' : '/account/support');
const DOT: Record<TicketSummary['status'], string> = { open: 'bg-champagne', pending: 'bg-ink', resolved: 'bg-[#5c7a5a]', closed: 'bg-line' };

export function SupportList({ audience = 'customer' }: { audience?: Audience }) {
  useTitle('Support');
  const { data, loading, error } = useApi(() => supportApi.list(audience), [audience]);
  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-x-6">
        <PanelHead title="Support" text={audience === 'seller' ? 'Questions about orders, payouts or your store. A person at VEYRA replies, usually within one working day.'
          : 'Questions, refund requests and problems with a delivery. A person at VEYRA replies, usually within one working day.'} />
        <Button to={`${home(audience)}/new`} className="mb-7 ml-auto lg:mb-9">New message</Button>
      </div>
      {error && <FormAlert>{error.message}</FormAlert>}
      {loading && !data && <LoadingSkeleton />}
      {data && !data.results.length && <p className="text-soft">You haven’t written to us yet.{audience === 'customer' && <> Many answers are in the <Link to="/info/faqs" className="link-drawn">FAQs</Link>.</>}</p>}
      {data && data.results.length > 0 && (
        <ul className="border-t border-line">
          {data.results.map((t) => (
            <li key={t.number} className="border-b border-line">
              <Link to={`${home(audience)}/${t.number}`} className="group flex items-center gap-4 py-5">
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{t.subject}</span>
                  <span className="block text-sm text-soft">{t.number} · {t.kindLabel}{t.orderNumber ? ` · ${t.shipmentNumber ?? t.orderNumber}` : ''}</span>
                  <span className="mt-1 flex items-center gap-2 text-sm"><span className={cn('size-1.5 rounded-full', DOT[t.status])} />{t.statusLabel}</span>
                </span>
                <span className="shrink-0 text-right text-sm text-soft">{formatDate(t.lastMessageAt)}<span className="link-drawn mt-1 block text-ink">Open</span></span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

const FIELDS = ['kind', 'subject', 'message', 'orderNumber', 'shipmentNumber', 'problem', 'name', 'email'] as const;
type Errors = Partial<Record<(typeof FIELDS)[number], string>>;

function fieldErrors(e: unknown): { fields: Errors; message: string } {
  if (!(e instanceof ApiError)) return { fields: {}, message: 'Something went wrong. Please try again.' };
  const fields: Errors = {};
  for (const f of FIELDS) fields[f] = e.field(f);
  fields.orderNumber ??= e.field('order') ?? e.field('suborder');
  const known = Object.values(fields).some(Boolean);
  return { fields, message: known ? '' : e.message };
}

/** The form behind "New message", and the contact form on the Contact and Support pages (`guest`). */
export function TicketForm({ audience = 'customer', guest = false, onOpened }: { audience?: Audience; guest?: boolean; onOpened: (number: string, link: string) => void }) {
  const [params] = useSearchParams();
  const { data: options } = useApi(supportApi.options, []);
  const [f, setF] = useState({ kind: params.get('kind') ?? '', subject: params.get('subject') ?? '', message: '', orderNumber: params.get('order') ?? '',
    shipmentNumber: params.get('shipment') ?? '', problem: '', name: '', email: '' });
  const [errors, setErrors] = useState<Errors>({});
  const [alert, setAlert] = useState('');
  const [busy, setBusy] = useState(false);
  const kinds = (audience === 'seller' ? options?.seller : options?.customer)?.filter((k) => !guest || k.value !== 'dispute') ?? [];
  const needsOrder = f.kind === 'refund' || f.kind === 'dispute' || f.kind === 'order';
  const bind = (k: keyof typeof f) => ({ value: f[k], error: errors[k], onChange: (e: { target: { value: string } }) => setF((c) => ({ ...c, [k]: e.target.value })) });

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    const local: Errors = {
      kind: f.kind ? undefined : 'Choose what it’s about.',
      message: f.message.trim() ? undefined : 'Write your message.',
      orderNumber: (f.kind === 'refund' || f.kind === 'dispute') && !f.orderNumber.trim() ? 'Enter the order number.' : undefined,
      shipmentNumber: audience === 'seller' && f.kind === 'order' && !f.shipmentNumber.trim() ? 'Enter the shipment number, like VY-123456-A.' : undefined,
      email: guest && !/^\S+@\S+\.\S+$/.test(f.email) ? 'Enter an email address like name@example.com.' : undefined,
    };
    setErrors(local);
    setAlert('');
    if (Object.values(local).some(Boolean)) return focusFirstError(form);
    setBusy(true);
    const body: NewTicket & { name?: string; email?: string } = { kind: f.kind, subject: f.subject, message: f.message, orderNumber: f.orderNumber,
      shipmentNumber: f.shipmentNumber, problem: f.kind === 'dispute' ? f.problem : '' };
    try {
      const opened = guest ? await supportApi.contact({ ...body, name: f.name, email: f.email }) : await supportApi.open(body, audience);
      onOpened(opened.number, opened.link);
    } catch (err) {
      const { fields, message } = fieldErrors(err);
      setErrors(fields);
      setAlert(message);
      setBusy(false);
      focusFirstError(form);
    }
  };

  return (
    <form onSubmit={submit} noValidate className="grid max-w-2xl gap-4 sm:grid-cols-2">
      {alert && <FormAlert className="sm:col-span-2">{alert}</FormAlert>}
      {guest && <><Field label="Name" autoComplete="name" {...bind('name')} /><Field label="Email" type="email" autoComplete="email" {...bind('email')} /></>}
      <Select label="What is it about?" {...bind('kind')}>
        <option value="">Choose</option>
        {kinds.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
      </Select>
      <Field label="Subject" optional maxLength={150} {...bind('subject')} />
      {(needsOrder || f.orderNumber) && audience === 'customer' && <Field label="Order number" placeholder="VY-123456" optional={!needsOrder || f.kind === 'order'} {...bind('orderNumber')}
        hint={guest ? 'Use the email address you ordered with.' : undefined} />}
      {audience === 'seller' && (needsOrder || f.shipmentNumber) && <Field label="Shipment number" placeholder="VY-123456-A" {...bind('shipmentNumber')} />}
      {f.kind === 'dispute' && (
        <Select label="What went wrong?" {...bind('problem')}>
          <option value="">Choose</option>
          {options?.problems.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
        </Select>
      )}
      {f.kind === 'dispute' && <p className="text-sm text-soft sm:col-span-2">We hold the seller’s payment for this delivery while we sort it out.</p>}
      {f.kind === 'refund' && <p className="text-sm text-soft sm:col-span-2">Tell us which pieces and why. Refunds go back the way you paid once we’ve agreed them with you.</p>}
      <TextArea label="Message" rows={6} maxLength={5000} className="sm:col-span-2" {...bind('message')} />
      <div><Button type="submit" disabled={busy}>{busy ? 'Sending' : 'Send message'}</Button></div>
    </form>
  );
}

export function NewTicketPage({ audience = 'customer' }: { audience?: Audience }) {
  useTitle('New message');
  const navigate = useNavigate();
  return (
    <>
      <PanelHead title="New message" text="Tell us what’s happening. Include the order number if it’s about an order." />
      <TicketForm audience={audience} onOpened={(number) => navigate(`${home(audience)}/${number}`, { replace: true })} />
    </>
  );
}

export function TicketPage({ audience = 'customer' }: { audience?: Audience }) {
  const { number = '' } = useParams();
  const { data, error, loading, notFound } = useApi(() => supportApi.get(number, audience), [number, audience]);
  if (loading && !data) return <LoadingSkeleton />;
  if (notFound) return <><PanelHead title="Conversation not found" /><Button to={home(audience)}>All conversations</Button></>;
  if (error || !data) return <FormAlert>{error?.message}</FormAlert>;
  return <Conversation ticket={data} back={home(audience)} reply={(body) => supportApi.reply(number, body, audience)} close={() => supportApi.close(number, audience)} />;
}

/** A guest's conversation, from the link in their email: /support/SP-123456?key=… */
export default function GuestTicketPage() {
  const { number = '' } = useParams();
  const [params] = useSearchParams();
  const key = params.get('key') ?? '';
  const { data, notFound, error, loading } = useApi(() => supportApi.guest(number, key), [number, key]);
  return (
    <div className="shell max-w-4xl pt-10 pb-24 lg:pt-16">
      {loading && !data && <LoadingSkeleton />}
      {(notFound || (!loading && !key)) && <><h1 className="display text-[clamp(2.2rem,5vw,4rem)]">We can’t open that conversation</h1><p className="mt-3 text-soft">Use the link in the email we sent you. If it still doesn’t work, write to us again from the <Link to="/info/contact" className="link-drawn">contact page</Link>.</p></>}
      {error && !notFound && <FormAlert>{error.message}</FormAlert>}
      {data && <Conversation ticket={data} reply={(body) => supportApi.guestReply(number, key, body)} heading />}
    </div>
  );
}

function Conversation({ ticket, reply, close, back, heading }: { ticket: Ticket; reply: (body: string) => Promise<Ticket>; close?: () => Promise<Ticket>; back?: string; heading?: boolean }) {
  useTitle(ticket.subject);
  const [t, setT] = useState(ticket);
  const [body, setBody] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => setT(ticket), [ticket]);

  const send = (e: FormEvent) => {
    e.preventDefault();
    if (!body.trim()) return setError('Write a reply.');
    setBusy(true);
    setError('');
    reply(body).then((next) => { setT(next); setBody(''); setBusy(false); requestAnimationFrame(() => end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })); },
      (err: Error) => { setError(err.message); setBusy(false); });
  };
  const finish = () => close?.().then(setT, (err: Error) => setError(err.message));
  const Title = heading ? 'h1' : 'h2';

  return (
    <>
      {back && <Link to={back} className="link-drawn mb-5 inline-block text-sm">All conversations</Link>}
      <header className="mb-8">
        <Title className="display text-[clamp(1.9rem,3.4vw,2.9rem)]">{t.subject}</Title>
        <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-soft">
          <span>{t.number}</span><span>{t.kindLabel}</span>{t.orderNumber && <span>{t.shipmentNumber ?? t.orderNumber}</span>}
          <span className="flex items-center gap-2 text-ink"><span className={cn('size-1.5 rounded-full', DOT[t.status])} />{t.statusLabel}</span>
        </p>
        {t.isDispute && t.status !== 'resolved' && t.status !== 'closed' && <p className="mt-3 max-w-xl bg-ivory px-4 py-3 text-sm">The seller’s payment for this delivery is on hold until we’ve resolved this with you.</p>}
      </header>
      <ol className="space-y-4">
        {t.messages.map((m) => (
          <li key={m.id} className={cn('max-w-2xl p-5', m.role === 'staff' ? 'bg-ivory' : 'border border-line sm:ml-auto')}>
            <p className="mb-2 flex justify-between gap-4 text-sm"><span className="font-medium">{m.author}</span><span className="text-soft">{formatDate(m.createdAt, true)}</span></p>
            <p className="whitespace-pre-line">{m.body}</p>
          </li>
        ))}
      </ol>
      {t.resolution && (t.status === 'resolved' || t.status === 'closed') && <div className="mt-6 max-w-2xl border-l-2 border-ink pl-4"><p className="caps text-soft">Resolution</p><p className="mt-1 whitespace-pre-line">{t.resolution}</p></div>}
      <div ref={end} />
      {t.canReply ? (
        <form onSubmit={send} noValidate className="mt-10 max-w-2xl">
          <TextArea label={t.status === 'resolved' ? 'Not settled? Reply to reopen it' : 'Your reply'} rows={4} maxLength={5000} value={body} error={error} onChange={(e) => setBody(e.target.value)} />
          <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-3">
            <Button type="submit" disabled={busy}>{busy ? 'Sending' : 'Send reply'}</Button>
            {close && !t.isDispute && <button type="button" onClick={finish} className="link-drawn min-h-11 text-sm">Close this conversation</button>}
          </div>
        </form>
      ) : <p className="mt-10 text-soft">This conversation is closed. {back && <Link to={`${back}/new`} className="link-drawn text-ink">Start a new one</Link>}</p>}
    </>
  );
}
