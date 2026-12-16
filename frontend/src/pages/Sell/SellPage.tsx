import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { Check, FileText, LoaderCircle } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { useTitle } from '@/hooks/useTitle';
import { useToast } from '@/context/ToastContext';
import { ApiError } from '@/services/api';
import { applicationApi, DOCUMENT_LABELS, type Application, type ApplicationDetails, type DocumentKind } from '@/services/sellerApplication';
import { cities } from '@/data/checkout';
import { Button, buttonClass } from '@/components/common/Button';
import { Checkbox } from '@/components/common/Checkbox';
import { ChoiceCard } from '@/components/common/ChoiceCard';
import { Field, Select, TextArea } from '@/components/common/Field';
import { FormAlert } from '@/components/common/FormAlert';
import { apiErrors } from '@/utils/forms';
import { focusFirstError } from '@/utils/scroll';
import { formatDate } from '@/utils/format';
import { cn } from '@/utils/cn';

const STEPS = [
  ['Apply', 'Tell us about your store and upload your ID. It takes about ten minutes.'],
  ['We check', 'A person reviews every application, usually within two working days.'],
  ['Start selling', 'Add your pieces. VEYRA prices, photographs to one standard, takes payment and pays you out.'],
] as const;

/** Applying to sell on VEYRA. The application is saved as you go and sent when everything is there. */
export default function SellPage() {
  useTitle('Sell on VEYRA');
  const { user, ready, refreshUser } = useAuth();
  const [app, setApp] = useState<Application | null | undefined>(undefined);

  useEffect(() => {
    if (!user || user.accountType === 'staff' || user.accountType === 'store_staff') return;
    let live = true;
    applicationApi.get().then((a) => { if (live) setApp(a); }, () => { if (live) setApp(null); });
    return () => { live = false; };
  }, [user]);
  // Approved since the page last loaded the account: pick up the new store.
  useEffect(() => { if (app?.status === 'approved' && !user?.store) void refreshUser(); }, [app?.status, user?.store, refreshUser]);

  return (
    <div className="shell pt-10 pb-24 lg:pt-16">
      <div className="grid gap-10 lg:grid-cols-[1fr_1.1fr] lg:gap-20">
        <div>
          <p className="caps text-xs text-soft">For brands and boutiques</p>
          <h1 className="display mt-3 text-[clamp(2.6rem,6vw,4.75rem)]">Sell on VEYRA</h1>
          <p className="mt-4 max-w-md text-soft">Reach customers across Zimbabwe from one curated shop. You keep your own shop too: the VEYRA till sells from the same stock, so nothing is sold twice.</p>
          <ol className="mt-10 space-y-6">
            {STEPS.map(([title, text], i) => (
              <li key={title} className="flex gap-4"><span className="display grid size-9 shrink-0 place-items-center border border-ink">{i + 1}</span>
                <span><span className="block font-medium">{title}</span><span className="text-sm text-soft">{text}</span></span></li>
            ))}
          </ol>
        </div>
        <div>
          {!ready || (user && app === undefined && user.accountType !== 'staff' && user.accountType !== 'store_staff') ? <div className="skeleton h-96" />
            : !user ? <SignedOut />
            : user.accountType === 'staff' || user.accountType === 'store_staff' ? <NotForThisAccount />
            : <ApplicationPanel app={app ?? null} onChange={setApp} emailVerified={user.emailVerified} />}
        </div>
      </div>
    </div>
  );
}

function SignedOut() {
  return (
    <section className="bg-ivory p-6 sm:p-10">
      <h2 className="display text-3xl">Start with a VEYRA account</h2>
      <p className="mt-2 text-soft">Your application is linked to your account, so you can save it and come back. Signing in with Google works too.</p>
      <div className="mt-8 flex flex-wrap gap-3">
        <Link to="/register" state={{ from: '/sell' }} className={buttonClass('primary')}>Create an account</Link>
        <Link to="/login" state={{ from: '/sell' }} className={buttonClass('outline')}>Log in</Link>
      </div>
    </section>
  );
}

function NotForThisAccount() {
  return <section className="bg-ivory p-6 sm:p-10"><h2 className="display text-3xl">Use a personal account</h2>
    <p className="mt-2 text-soft">VEYRA staff and store team accounts can’t apply to sell. Sign in with your own account to apply.</p></section>;
}

const EMPTY: ApplicationDetails = { storeName: '', description: '', phone: '', businessType: 'individual', businessName: '', registrationNumber: '', taxNumber: '', city: 'Harare', address: '' };
const FIELDS = ['storeName', 'description', 'phone', 'businessType', 'businessName', 'registrationNumber', 'taxNumber', 'city', 'address'] as const;

function ApplicationPanel({ app, onChange, emailVerified }: { app: Application | null; onChange: (a: Application) => void; emailVerified: boolean }) {
  if (app?.status === 'approved') {
    return (
      <section className="bg-ink p-6 text-paper sm:p-10">
        <h2 className="display text-3xl">{app.storeName} is open</h2>
        <p className="mt-2 opacity-75">Approved {app.approvedAt && formatDate(app.approvedAt)}. Add your products’ photos and your payout details from your store.</p>
        <Link to="/seller" className={buttonClass('outline', 'mt-8 border-paper bg-paper text-ink')}>Go to your store</Link>
      </section>
    );
  }
  if (app?.status === 'suspended') {
    return <section className="border border-ink p-6 sm:p-10"><h2 className="display text-3xl">{app.storeName} is suspended</h2>
      <p className="mt-3">{app.decisionNote}</p><p className="mt-3 text-sm text-soft">Your products aren’t for sale while the store is suspended. Reply to our email if you think this is a mistake.</p></section>;
  }
  if (app?.status === 'pending') return <Sent app={app} />;
  return <Editable app={app} onChange={onChange} emailVerified={emailVerified} />;
}

function Sent({ app }: { app: Application }) {
  return (
    <section className="bg-ivory p-6 sm:p-10">
      <p className="flex items-center gap-2 text-sm"><Check size={16} /> Sent {app.submittedAt && formatDate(app.submittedAt)}</p>
      <h2 className="display mt-3 text-3xl">We’re reviewing {app.storeName}</h2>
      <p className="mt-2 text-soft">A person checks every application, usually within two working days. We’ll email you either way.</p>
      <dl className="mt-8 grid gap-4 text-sm sm:grid-cols-2">
        <div><dt className="text-soft">Business</dt><dd>{app.businessType === 'registered' ? `${app.businessName} (${app.registrationNumber})` : 'Individual or sole trader'}</dd></div>
        <div><dt className="text-soft">Location</dt><dd>{app.city}</dd></div>
        <div className="sm:col-span-2"><dt className="text-soft">Documents</dt><dd>{app.documents.map((d) => d.kindLabel).join(', ')}</dd></div>
      </dl>
    </section>
  );
}

function Editable({ app, onChange, emailVerified }: { app: Application | null; onChange: (a: Application) => void; emailVerified: boolean }) {
  const { toast } = useToast();
  const [form, setForm] = useState<ApplicationDetails>(() => (app ? pick(app) : EMPTY));
  const [errors, setErrors] = useState<Partial<Record<(typeof FIELDS)[number], string>>>({});
  const [formError, setFormError] = useState('');
  const [saving, setSaving] = useState(false);
  const [agreed, setAgreed] = useState(false);
  const [sending, setSending] = useState(false);
  const registered = form.businessType === 'registered';
  const set = (k: keyof ApplicationDetails) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });
  const dirty = !app || FIELDS.some((k) => form[k] !== app[k]);

  const save = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const el = e.currentTarget;
    setSaving(true); setErrors({}); setFormError('');
    try { onChange(await applicationApi.save(form)); toast('Saved.'); }
    catch (err) {
      const { fields, form: msg } = apiErrors(err, FIELDS);
      setErrors(fields); setFormError(msg ?? '');
      requestAnimationFrame(() => focusFirstError(el));
    } finally { setSaving(false); }
  };

  const send = async () => {
    if (!agreed) return setFormError('Agree to the seller terms to send your application.');
    setSending(true); setFormError('');
    try { onChange(await applicationApi.submit()); window.scrollTo({ top: 0 }); }
    catch (err) { setFormError(err instanceof ApiError ? (Object.values(err.fields)[0]?.join(' ') || err.message) : 'That didn’t send. Please try again.'); }
    finally { setSending(false); }
  };

  return (
    <div className="space-y-10">
      {app?.status === 'rejected' && (
        <FormAlert>We couldn’t approve your application yet: {app.decisionNote} Change what’s needed below and send it again.</FormAlert>
      )}
      {!emailVerified && <FormAlert>Verify your email address before sending. We sent you a link when you signed up.</FormAlert>}

      <form onSubmit={save} noValidate className="space-y-5">
        <h2 className="display text-3xl">Your store</h2>
        <Field label="Store name" value={form.storeName} onChange={set('storeName')} error={errors.storeName} maxLength={60} hint="Shown to customers on your products." />
        <TextArea label="About your store" optional value={form.description} onChange={set('description')} error={errors.description} maxLength={1000} hint="What you make or sell, and what makes it yours." />
        <Field label="Phone" type="tel" inputMode="tel" autoComplete="tel" value={form.phone} onChange={set('phone')} error={errors.phone} />
        <div role="radiogroup" aria-label="Business type" className="grid gap-2 sm:grid-cols-2">
          <ChoiceCard name="type" value="individual" checked={!registered} onChange={() => setForm({ ...form, businessType: 'individual' })} title="Individual" detail="Sole trader or maker" />
          <ChoiceCard name="type" value="registered" checked={registered} onChange={() => setForm({ ...form, businessType: 'registered' })} title="Registered business" detail="Company or partnership" />
        </div>
        {registered && (
          <div className="grid gap-5 sm:grid-cols-2">
            <Field label="Registered name" value={form.businessName} onChange={set('businessName')} error={errors.businessName} className="sm:col-span-2" />
            <Field label="Registration number" value={form.registrationNumber} onChange={set('registrationNumber')} error={errors.registrationNumber} />
            <Field label="Tax number (BP)" optional value={form.taxNumber} onChange={set('taxNumber')} error={errors.taxNumber} />
          </div>
        )}
        <div className="grid gap-5 sm:grid-cols-[1fr_1.6fr]">
          <Select label="City" value={form.city} onChange={set('city')} error={errors.city}>{cities.map((c) => <option key={c}>{c}</option>)}</Select>
          <Field label="Address" autoComplete="street-address" value={form.address} onChange={set('address')} error={errors.address} hint="Where your stock is. Not shown to customers." />
        </div>
        {formError && !app && <FormAlert>{formError}</FormAlert>}
        <Button type="submit" variant={app && !dirty ? 'outline' : 'primary'} disabled={saving || (!!app && !dirty)}>{saving ? 'Saving' : app ? (dirty ? 'Save changes' : 'Saved') : 'Save and continue'}</Button>
      </form>

      {app && <Documents app={app} onChange={onChange} />}

      {app && (
        <section className="border-t border-ink pt-8">
          <h2 className="display text-3xl">Send your application</h2>
          {app.missing.length > 0 ? (
            <ul className="mt-3 list-disc space-y-1 pl-5 text-soft">{app.missing.map((m) => <li key={m}>{m}</li>)}</ul>
          ) : <p className="mt-2 text-soft">Everything’s here. Check your details, then send it.</p>}
          <Checkbox checked={agreed} onChange={setAgreed} className="mt-6">I agree to VEYRA’s <Link to="/info/terms" className="link-drawn">seller terms</Link>: VEYRA sets retail prices, takes payment from customers and pays me what I’m owed for each order.</Checkbox>
          {formError && <FormAlert className="mt-4">{formError}</FormAlert>}
          <Button className="mt-6" onClick={send} disabled={sending || dirty || app.missing.length > 0}>{sending ? 'Sending' : 'Send application'}</Button>
          {dirty && <p className="mt-2 text-sm text-soft">Save your changes first.</p>}
        </section>
      )}
    </div>
  );
}

const pick = (a: Application): ApplicationDetails => Object.fromEntries(FIELDS.map((k) => [k, a[k] ?? ''])) as unknown as ApplicationDetails;

const OPTIONAL: DocumentKind[] = ['tax_clearance', 'proof_of_address', 'other'];

function Documents({ app, onChange }: { app: Application; onChange: (a: Application) => void }) {
  const kinds = [...app.requiredDocuments, ...OPTIONAL.filter((k) => !app.requiredDocuments.includes(k))];
  return (
    <section>
      <h2 className="display text-3xl">Documents</h2>
      <p className="mt-2 text-sm text-soft">PDF, JPEG or PNG, up to 10 MB each. Only VEYRA’s seller team can open them.</p>
      <ul className="mt-6 divide-y divide-line border-y border-line">
        {kinds.map((k) => <DocumentRow key={k} kind={k} required={app.requiredDocuments.includes(k)} app={app} onChange={onChange} />)}
      </ul>
    </section>
  );
}

function DocumentRow({ kind, required, app, onChange }: { kind: DocumentKind; required: boolean; app: Application; onChange: (a: Application) => void }) {
  const { toast } = useToast();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const docs = app.documents.filter((d) => d.kind === kind);
  const choose = async (file?: File) => {
    if (!file) return;
    setBusy(true);
    try { onChange(await applicationApi.upload(kind, file)); toast('Uploaded.'); }
    catch (err) { toast(err instanceof ApiError ? (Object.values(err.fields)[0]?.[0] ?? err.message) : 'That didn’t upload. Please try again.'); }
    finally { setBusy(false); if (input.current) input.current.value = ''; }
  };
  const remove = async (id: number) => {
    try { onChange(await applicationApi.remove(id)); } catch (err) { toast(err instanceof ApiError ? err.message : 'That didn’t work.'); }
  };
  return (
    <li className="flex flex-wrap items-center gap-3 py-4">
      <div className="min-w-0 flex-1">
        <p className="font-medium">{DOCUMENT_LABELS[kind]}{!required && <span className="font-normal text-soft"> (optional)</span>}</p>
        {docs.map((d) => (
          <p key={d.id} className="mt-1 flex items-center gap-2 text-sm text-soft">
            <FileText size={14} strokeWidth={1.5} /><a href={applicationApi.fileUrl(d.id)} target="_blank" rel="noreferrer" className="link-drawn truncate">{d.originalName || 'Document'}</a>
            <span>{Math.max(1, Math.round(d.size / 1024))} KB</span>
            <button type="button" onClick={() => void remove(d.id)} className="link-drawn">Remove</button>
          </p>
        ))}
      </div>
      <input ref={input} type="file" accept="application/pdf,image/jpeg,image/png" className="sr-only" aria-label={`Upload ${DOCUMENT_LABELS[kind]}`}
        onChange={(e) => void choose(e.target.files?.[0])} />
      <Button variant="outline" className={cn('min-h-10 px-4')} disabled={busy} onClick={() => input.current?.click()}>
        {busy ? <LoaderCircle size={16} className="animate-spin" /> : docs.length && kind !== 'other' ? 'Replace' : 'Upload'}
      </Button>
    </li>
  );
}
