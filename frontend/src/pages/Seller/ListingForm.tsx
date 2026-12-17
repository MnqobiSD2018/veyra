import { useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { Plus, X } from 'lucide-react';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { useToast } from '@/context/ToastContext';
import { ApiError } from '@/services/api';
import { photosApi, type ProductPhotos } from '@/services/seller';
import { listingsApi, type Listing, type ListingAction, type ListingInput, type ListingOptions } from '@/services/sellerDashboard';
import { Button } from '@/components/common/Button';
import { Field, Select, TextArea } from '@/components/common/Field';
import { FormAlert } from '@/components/common/FormAlert';
import { StatusTag } from '@/components/seller/Figures';
import { ColourPhotos } from './PhotosPage';
import { cn } from '@/utils/cn';
import { money } from '@/utils/format';
import { focusFirstError } from '@/utils/scroll';

const SECTIONS = [
  { id: 'basics', label: 'A. Basic information' }, { id: 'pricing', label: 'B. Pricing' }, { id: 'photos', label: 'C. Photographs' },
  { id: 'colours', label: 'D. Colours' }, { id: 'sizes', label: 'E. Sizes and measurements' }, { id: 'stock', label: 'F. Inventory' },
  { id: 'shipping', label: 'G. Shipping' },
];
const SWATCHES = ['#111111', '#f4f1ea', '#d8c7ab', '#a3262a', '#2f4a3a', '#1f2f4d', '#8a6a4b', '#9a9a95'];
const ACTION_LABEL: Record<ListingAction, string> = { submit: 'Submit for review', archive: 'Archive', publish: 'Put back on sale', return_to_draft: 'Move to drafts' };

type Cell = string | null; // stock as typed; null means this colour isn't offered in this size
interface ColourState { key: string; id?: number; name: string; hex: string; photos?: number }
interface FormState {
  name: string; top: string; sub: string; brand: string; department: string; productType: string; description: string; material: string;
  tags: string[]; supplierPrice: string; costPrice: string; colours: ColourState[]; sizes: string[];
  stock: Record<string, Record<string, Cell>>; variantIds: Record<string, Record<string, number>>;
  unit: 'cm' | 'in'; measures: string[]; values: Record<string, Record<string, string>>;
  chart: ListingInput['sizeChart']; weightG: string; length: string; width: string; height: string; dispatchDays: string; fulfilmentNote: string;
}
let uid = 0;
const key = () => `c${++uid}`;
const str = (v: number | null | undefined) => (v == null ? '' : String(v));

function empty(): FormState {
  const k = key();
  return {
    name: '', top: '', sub: '', brand: '', department: 'women', productType: '', description: '', material: '', tags: [], supplierPrice: '',
    costPrice: '', colours: [{ key: k, name: '', hex: '#111111' }], sizes: [], stock: { [k]: {} }, variantIds: { [k]: {} }, unit: 'cm',
    measures: [], values: {}, chart: { mode: 'default', columns: [], rows: [] }, weightG: '', length: '', width: '', height: '', dispatchDays: '2', fulfilmentNote: '',
  };
}

function fromListing(l: Listing, opts: ListingOptions): FormState {
  const cat = opts.categories.find((c) => c.id === l.category);
  const parent = cat?.parent ? String(cat.parent) : String(l.category);
  const colours = l.colours.map((c) => ({ key: key(), id: c.id, name: c.name, hex: c.hex, photos: c.photos }));
  const sizes: string[] = [];
  l.colours.forEach((c) => c.sizes.forEach((s) => { if (!sizes.includes(s.size)) sizes.push(s.size); }));
  const stock: FormState['stock'] = {};
  const variantIds: FormState['variantIds'] = {};
  l.colours.forEach((c, i) => {
    const k = colours[i].key;
    stock[k] = Object.fromEntries(sizes.map((s) => [s, null]));
    variantIds[k] = {};
    c.sizes.forEach((s) => { stock[k][s.size] = String(s.stock ?? 0); if (s.id) variantIds[k][s.size] = s.id; });
  });
  const measures: string[] = [];
  const values: FormState['values'] = {};
  l.measurements.forEach((m) => { if (!measures.includes(m.name)) measures.push(m.name); (values[m.name] ??= {})[m.size] = String(m.value); });
  return {
    name: l.name, top: parent, sub: cat?.parent ? String(l.category) : '', brand: l.brand, department: l.department, productType: l.productType,
    description: l.description, material: l.material, tags: l.tags, supplierPrice: l.fresh ? str(l.pricing.submittedSupplierPrice) : str(l.pricing.payablePerUnit ?? l.pricing.submittedSupplierPrice),
    costPrice: str(l.costPrice), colours, sizes, stock, variantIds, unit: l.measurementUnit, measures, values,
    chart: { ...l.sizeChart, rows: l.sizeChart.rows.map((r) => r.map(String)) }, weightG: str(l.weightG), length: str(l.packageLengthCm), width: str(l.packageWidthCm),
    height: str(l.packageHeightCm), dispatchDays: str(l.dispatchDays), fulfilmentNote: l.fulfilmentNote,
  };
}

function toInput(f: FormState): ListingInput {
  return {
    name: f.name, category: Number(f.sub || f.top) || '', brand: f.brand, department: f.department, productType: f.productType,
    description: f.description, material: f.material, tags: f.tags, supplierPrice: f.supplierPrice, costPrice: f.costPrice,
    colours: f.colours.map((c) => ({
      id: c.id, name: c.name.trim(), hex: c.hex,
      sizes: f.sizes.filter((s) => f.stock[c.key]?.[s] != null).map((s) => ({ id: f.variantIds[c.key]?.[s], size: s, stock: Number(f.stock[c.key][s] || 0) })),
    })),
    measurementUnit: f.unit,
    measurements: f.measures.flatMap((m) => f.sizes.filter((s) => (f.values[m]?.[s] ?? '').trim()).map((s) => ({ size: s, name: m, value: f.values[m][s].trim() }))),
    sizeChart: f.chart, weightG: f.weightG, packageLengthCm: f.length, packageWidthCm: f.width, packageHeightCm: f.height, dispatchDays: f.dispatchDays,
    fulfilmentNote: f.fulfilmentNote,
  };
}

type Errors = Record<string, string>;
/** Errors the form finds itself, which it can also clear itself. */
const LOCAL = { name: 1, category: 1, description: 1, supplierPrice: 1, colours: 1, sizes: 1, stock: 1 };
const TOP_FIELDS = ['name', 'category', 'department', 'description', 'supplierPrice', 'costPrice', 'brand', 'productType', 'material', 'weightG', 'dispatchDays', 'packageLengthCm', 'packageWidthCm', 'packageHeightCm'];
const sectionOf = (field: string) => field.startsWith('colours') ? 'colours' : field.startsWith('measurements') || field === 'sizeChart' || field === 'measurementUnit' ? 'sizes' : field === 'tags' ? 'basics' : 'other';

/** The seller's listing form (Part 5, Sections A–G): a new product, or changes to one of theirs. */
export default function ListingForm() {
  const params = useParams();
  const id = params.id ? Number(params.id) : null;
  const opts = useApi(() => listingsApi.options(), []);
  const existing = useApi(() => (id ? listingsApi.get(id) : Promise.resolve(null)), [id]);
  useTitle(id ? (existing.data ? `Edit ${existing.data.name}` : 'Edit product') : 'Add a product');
  if (existing.notFound) return <div className="px-6 py-10"><Link to="/seller/listings" className="link-drawn text-sm">Back to products</Link><p className="mt-6">That product isn’t in your store.</p></div>;
  if (!opts.data || (id && !existing.data)) return <div className="mx-auto w-full max-w-6xl space-y-6 px-4 py-8 sm:px-6"><div className="skeleton h-12 w-72" /><div className="skeleton h-96" /></div>;
  return <Editor key={existing.data?.id ?? 'new'} options={opts.data} listing={existing.data ?? null} />;
}

function Editor({ options, listing: initial }: { options: ListingOptions; listing: Listing | null }) {
  const { toast } = useToast();
  const navigate = useNavigate();
  const [listing, setListing] = useState(initial);
  const [f, setF] = useState<FormState>(() => (initial ? fromListing(initial, options) : empty()));
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const [dirty, setDirty] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  // Once a field has an error, it's checked again as the seller changes things, so fixed problems go away.
  const set = (patch: Partial<FormState>) => {
    const next = { ...f, ...patch };
    setF(next);
    setDirty(true);
    setErrors((old) => {
      if (!Object.keys(old).length) return old;
      const now = check(next);
      return Object.fromEntries(Object.entries(old).filter(([k]) => !(k in LOCAL) || k in now).map(([k, v]) => [k, now[k] ?? v]));
    });
  };
  const fresh = !listing || listing.fresh;

  const tops = options.categories.filter((c) => c.parent === null);
  const subs = options.categories.filter((c) => String(c.parent) === f.top);
  const group = options.categories.find((c) => String(c.id) === (f.sub || f.top))?.group ?? 'clothing';
  const suggestions = options.measurements[group] ?? [];

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    addEventListener('beforeunload', warn);
    return () => removeEventListener('beforeunload', warn);
  }, [dirty]);

  const check = (f: FormState): Errors => {
    const subs = options.categories.filter((c) => String(c.parent) === f.top);
    const e: Errors = {};
    if (!f.name.trim()) e.name = 'Enter the product name.';
    if (!f.top) e.category = 'Choose a category.';
    else if (subs.length && !f.sub) e.category = 'Choose a subcategory.';
    if (!f.description.trim()) e.description = 'Describe the piece: fit, fabric, how it’s made.';
    if (fresh && !(Number(f.supplierPrice) > 0)) e.supplierPrice = 'Enter the price you want to receive for each piece.';
    if (!f.colours.length || f.colours.some((c) => !c.name.trim())) e.colours = 'Name every colour.';
    if (!f.sizes.length) e.sizes = 'Add at least one size.';
    else if (f.colours.some((c) => !f.sizes.some((s) => f.stock[c.key]?.[s] != null))) e.stock = 'Offer each colour in at least one size.';
    return e;
  };

  const save = async (then?: 'submit') => {
    const e = check(f);
    setErrors(e);
    setFormError('');
    if (Object.keys(e).length) { requestAnimationFrame(() => form.current && focusFirstError(form.current)); return null; }
    setBusy(then ?? 'save');
    try {
      const saved = listing ? await listingsApi.update(listing.id, toInput(f)) : await listingsApi.create(toInput(f));
      setDirty(false);
      let next = saved;
      if (then === 'submit') next = await listingsApi.act(saved.id, 'submit');
      setListing(next);
      setF(fromListing(next, options));
      if (!listing) navigate(`/seller/listings/${saved.id}`, { replace: true });
      toast(then === 'submit' ? 'Submitted. VEYRA will review the product, its photos and its price.'
        : next.status === 'pending' && listing?.status === 'published' ? 'Saved. The change needs a quick review, so it’s out of the shop until then.'
        : listing ? 'Changes saved.' : 'Draft saved. Now add photos of each colour.');
      if (!listing && then !== 'submit') requestAnimationFrame(() => document.getElementById('photos')?.scrollIntoView({ block: 'start' }));
      return next;
    } catch (err) {
      if (err instanceof ApiError) {
        const fe: Errors = {};
        const rest: string[] = [];
        for (const [k, msgs] of Object.entries(err.fields)) {
          if (TOP_FIELDS.includes(k)) fe[k] = msgs[0];
          else if (sectionOf(k) !== 'other') fe[sectionOf(k)] ??= msgs[0];
          else rest.push(msgs[0]);
        }
        setErrors(fe);
        setFormError(rest[0] ?? (Object.keys(err.fields).length ? '' : err.message));
        requestAnimationFrame(() => form.current && focusFirstError(form.current));
      } else setFormError('We couldn’t save. Check your connection and try again.');
      return null;
    } finally { setBusy(null); }
  };

  const act = async (a: ListingAction) => {
    if (!listing) return;
    if (a === 'submit') { await save('submit'); return; }
    if (a === 'archive' && !window.confirm('Archive this product? It leaves the shop until you put it back on sale.')) return;
    setBusy(a);
    try { const next = await listingsApi.act(listing.id, a); setListing(next); toast(a === 'archive' ? 'Archived.' : a === 'publish' ? 'Back on sale.' : 'Moved to drafts.'); }
    catch (err) { toast(err instanceof ApiError ? err.message : 'That didn’t work. Please try again.'); }
    finally { setBusy(null); }
  };

  const submit = (e: FormEvent) => { e.preventDefault(); void save(); };

  return (
    <form ref={form} onSubmit={submit} noValidate className="mx-auto grid w-full max-w-6xl gap-10 px-4 py-8 sm:px-6 lg:grid-cols-[1fr_15rem]">
      <div className="min-w-0 space-y-14">
        <div>
          <Link to="/seller/listings" className="link-drawn text-sm">Back to products</Link>
          <h1 className="display mt-4 text-4xl">{listing ? listing.name : 'Add a product'}</h1>
          {listing && <p className="mt-2 flex flex-wrap items-center gap-2 text-sm text-soft"><StatusTag status={listing.status} label={listing.status === 'approved' ? 'Approved, price pending' : listing.statusLabel} />{listing.styleCode}
            {listing.status === 'published' && <Link to={`/product/${listing.slug}`} className="link-drawn">View in the shop</Link>}</p>}
          {listing?.status === 'rejected' && listing.reviewNote && <FormAlert className="mt-4"><strong>Changes needed:</strong> {listing.reviewNote}</FormAlert>}
          {listing && !fresh && listing.status !== 'archived' && <p className="mt-4 max-w-2xl text-sm text-soft">Changes to the name, brand, category or colours go back to VEYRA for a quick check{options.reviewRules.length ? ', as do some smaller changes' : ''}. Photos and prices are reviewed on their own.</p>}
        </div>

        <Section id="basics" title="A. Basic information">
          <Field label="Product name" value={f.name} onChange={(e) => set({ name: e.target.value })} error={errors.name} maxLength={120} placeholder="e.g. Marula wrap dress" />
          <div className="grid gap-4 sm:grid-cols-2">
            <Select label="Category" value={f.top} onChange={(e) => set({ top: e.target.value, sub: '' })} error={errors.category}>
              <option value="">Choose…</option>{tops.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
            <Select label="Subcategory" value={f.sub} onChange={(e) => set({ sub: e.target.value })} disabled={!subs.length} optional={!subs.length}>
              <option value="">{subs.length ? 'Choose…' : 'None'}</option>{subs.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
            <Select label="Who it’s for" value={f.department} onChange={(e) => set({ department: e.target.value })} error={errors.department}>
              {options.departments.map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
            </Select>
            <Field label="Brand" optional value={f.brand} onChange={(e) => set({ brand: e.target.value })} error={errors.brand} hint="Leave empty if it’s your own label." maxLength={80} />
            <Field label="Product type" optional value={f.productType} onChange={(e) => set({ productType: e.target.value })} error={errors.productType} hint="A finer label, e.g. Wrap dresses." maxLength={60} />
            <Field label="Material" optional value={f.material} onChange={(e) => set({ material: e.target.value })} error={errors.material} placeholder="e.g. 100% linen" maxLength={300} />
          </div>
          <TextArea label="Description" rows={6} value={f.description} onChange={(e) => set({ description: e.target.value })} error={errors.description} maxLength={4000}
            hint="Fit, fabric and feel, how to care for it, and anything a customer should know." />
          <Tags tags={f.tags} onChange={(tags) => set({ tags })} error={errors.basics} />
        </Section>

        <Section id="pricing" title="B. Pricing" text="You say what you want to receive for each piece. VEYRA sets the price customers pay; you’re paid your supplier price for every piece sold online.">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Supplier price (USD)" inputMode="decimal" value={f.supplierPrice} onChange={(e) => set({ supplierPrice: e.target.value.replace(/[^\d.]/g, '') })} error={errors.supplierPrice}
              hint={fresh ? 'Sent to VEYRA for review when you submit the product.' : 'Changing it sends the new price for review. The current price stays until it’s approved.'} />
            <Field label="Your cost price (USD)" optional inputMode="decimal" value={f.costPrice} onChange={(e) => set({ costPrice: e.target.value.replace(/[^\d.]/g, '') })} error={errors.costPrice}
              hint="Private. Only used in your own sales analytics." />
          </div>
          {listing && (
            <dl className="grid gap-px bg-line text-sm sm:grid-cols-3">
              <div className="bg-ivory p-4"><dt className="text-soft">Price status</dt><dd className="mt-1 font-medium">{listing.pricing.statusLabel}</dd></div>
              <div className="bg-ivory p-4"><dt className="text-soft">You’re paid per piece</dt><dd className="mt-1 font-medium">{listing.pricing.payablePerUnit != null ? money(listing.pricing.payablePerUnit) : '–'}</dd></div>
              <div className="bg-ivory p-4"><dt className="text-soft">Customers pay</dt><dd className="mt-1 font-medium">{listing.pricing.retailPrice != null ? money(listing.pricing.retailPrice) : 'Set by VEYRA after review'}</dd></div>
            </dl>
          )}
          {listing?.pricing.rejectedNote && <FormAlert>Your last price wasn’t approved: {listing.pricing.rejectedNote}</FormAlert>}
          <p className="text-sm text-soft">Sale prices and promotions are run by VEYRA, which pays for the discount: you’re still paid in full. You can offer pieces to the <Link to="/seller/deals" className="link-drawn">$2 Edit</Link> yourself.</p>
        </Section>

        <Section id="photos" title="C. Photographs" text="Real photographs of each colour. VEYRA frames every photo to one standard and checks it before it’s in the shop.">
          {listing ? <Photos productId={listing.id} key={listing.colours.map((c) => c.id).join('-')} onChange={() => { listingsApi.get(listing.id).then(setListing, () => {}); }} />
            : <div className="border border-dashed border-champagne p-6 text-center text-sm text-soft">Save the draft first, then add photos of each colour here.</div>}
        </Section>

        <Section id="colours" title="D. Colours" text="Each colour gets its own photos and its own stock.">
          {errors.colours && <FormAlert>{errors.colours}</FormAlert>}
          <ul className="space-y-3">
            {f.colours.map((c, i) => (
              <li key={c.key} className="flex flex-wrap items-end gap-3">
                <label className="relative block size-12 shrink-0 cursor-pointer overflow-hidden border border-line" title="Choose the swatch colour">
                  <span className="sr-only">Swatch for {c.name || `colour ${i + 1}`}</span>
                  <span className="absolute inset-0" style={{ background: c.hex }} />
                  <input type="color" value={c.hex} onChange={(e) => set({ colours: f.colours.map((x) => x.key === c.key ? { ...x, hex: e.target.value } : x) })} className="absolute inset-0 size-full cursor-pointer opacity-0" />
                </label>
                <Field label={`Colour ${i + 1}`} className="min-w-40 flex-1" value={c.name} placeholder="e.g. Black" maxLength={40}
                  onChange={(e) => set({ colours: f.colours.map((x) => x.key === c.key ? { ...x, name: e.target.value } : x) })} />
                <div className="flex gap-1 pb-1" role="group" aria-label="Quick swatches">
                  {SWATCHES.map((h) => <button key={h} type="button" aria-label={`Use ${h}`} onClick={() => set({ colours: f.colours.map((x) => x.key === c.key ? { ...x, hex: h } : x) })}
                    className={cn('size-6 rounded-full border', c.hex === h ? 'border-ink ring-1 ring-ink ring-offset-1' : 'border-line')} style={{ background: h }} />)}
                </div>
                {f.colours.length > 1 && (
                  <button type="button" aria-label={`Remove ${c.name || `colour ${i + 1}`}`} className="grid size-12 place-items-center hover:bg-ivory"
                    onClick={() => { if (!c.id || window.confirm(`Remove ${c.name} and its photos from this product?`)) set({ colours: f.colours.filter((x) => x.key !== c.key) }); }}><X size={18} /></button>
                )}
              </li>
            ))}
          </ul>
          {f.colours.length < 12 && (
            <Button variant="outline" className="min-h-11 px-4" onClick={() => {
              const k = key();
              set({ colours: [...f.colours, { key: k, name: '', hex: SWATCHES[f.colours.length % SWATCHES.length] }], stock: { ...f.stock, [k]: Object.fromEntries(f.sizes.map((s) => [s, '0'])) }, variantIds: { ...f.variantIds, [k]: {} } });
            }}><Plus size={16} /> Add a colour</Button>
          )}
        </Section>

        <Section id="sizes" title="E. Sizes and measurements" text="Use the sizes that suit the piece. Measurements are optional, but they help customers choose and mean fewer returns.">
          <Sizes f={f} set={set} presets={options.sizePresets[group] ?? []} error={errors.sizes} />
          <Measurements f={f} set={set} suggestions={suggestions} error={errors.sizes && f.sizes.length ? undefined : undefined} />
          <SizeChart f={f} set={set} charts={options.sizeCharts} />
          {errors.sizes && f.sizes.length > 0 && <FormAlert>{errors.sizes}</FormAlert>}
        </Section>

        <Section id="stock" title="F. Inventory" text={fresh ? 'How many of each colour and size you have now. It goes into your inventory when you submit the product.' : 'Stock for existing sizes changes in Inventory, where every change is recorded. New sizes start with the number you enter here.'}>
          {errors.stock && <FormAlert>{errors.stock}</FormAlert>}
          <StockGrid f={f} set={set} fresh={fresh} />
          {!fresh && <Link to="/seller/pos/stock" className="link-drawn text-sm">Go to Inventory</Link>}
        </Section>

        <Section id="shipping" title="G. Shipping" text="Optional, except the dispatch time. It helps VEYRA plan delivery.">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Days you need to prepare an order" inputMode="numeric" value={f.dispatchDays} onChange={(e) => set({ dispatchDays: e.target.value.replace(/\D/g, '') })} error={errors.dispatchDays} />
            <Field label="Weight (grams)" optional inputMode="numeric" value={f.weightG} onChange={(e) => set({ weightG: e.target.value.replace(/\D/g, '') })} error={errors.weightG} />
          </div>
          <fieldset><legend className="text-sm">Package size (cm) <span className="text-soft">optional</span></legend>
            <div className="mt-2 grid grid-cols-3 gap-3">
              <Field label="Length" inputMode="decimal" value={f.length} onChange={(e) => set({ length: e.target.value.replace(/[^\d.]/g, '') })} error={errors.packageLengthCm} />
              <Field label="Width" inputMode="decimal" value={f.width} onChange={(e) => set({ width: e.target.value.replace(/[^\d.]/g, '') })} error={errors.packageWidthCm} />
              <Field label="Height" inputMode="decimal" value={f.height} onChange={(e) => set({ height: e.target.value.replace(/[^\d.]/g, '') })} error={errors.packageHeightCm} />
            </div>
          </fieldset>
          <TextArea label="Fulfilment notes" optional rows={2} maxLength={300} value={f.fulfilmentNote} onChange={(e) => set({ fulfilmentNote: e.target.value })} placeholder="e.g. Ships folded in a cotton bag" />
        </Section>
      </div>

      <aside className="order-first lg:order-none">
        <div className="space-y-6 lg:sticky lg:top-20">
          <nav aria-label="Form sections" className="hidden text-sm lg:block">
            <ul className="space-y-1 border-l border-line">{SECTIONS.map((s) => <li key={s.id}><a href={`#${s.id}`} className="-ml-px block border-l border-transparent py-1 pl-3 hover:border-ink">{s.label}</a></li>)}</ul>
          </nav>
          <div className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-paper/95 p-3 backdrop-blur lg:static lg:border-0 lg:bg-transparent lg:p-0 print:hidden">
            {formError && <FormAlert className="mb-3">{formError}</FormAlert>}
            {listing && listing.missing.length > 0 && (listing.status === 'draft' || listing.status === 'rejected') && (
              <div className="mb-3 hidden bg-ivory p-4 text-sm lg:block"><p className="font-medium">Before you submit</p><ul className="mt-1 list-disc pl-4">{listing.missing.map((m) => <li key={m}>{m}</li>)}</ul></div>
            )}
            <div className="flex gap-2 lg:flex-col">
              <Button type="submit" variant={listing?.actions.includes('submit') ? 'outline' : 'primary'} disabled={!!busy} className="min-h-11 flex-1 px-4">{busy === 'save' ? 'Saving…' : listing ? 'Save changes' : 'Save draft'}</Button>
              {listing?.actions.includes('submit') && <Button disabled={!!busy} onClick={() => void act('submit')} className="min-h-11 flex-1 px-4">{busy === 'submit' ? 'Submitting…' : ACTION_LABEL.submit}</Button>}
            </div>
            {listing && listing.actions.filter((a) => a !== 'submit').length > 0 && (
              <p className="mt-3 hidden gap-4 text-sm lg:flex">{listing.actions.filter((a) => a !== 'submit').map((a) => <button key={a} type="button" disabled={!!busy} onClick={() => void act(a)} className="link-drawn">{ACTION_LABEL[a]}</button>)}</p>
            )}
          </div>
        </div>
      </aside>
      <div className="h-16 lg:hidden" aria-hidden />
    </form>
  );
}

function Section({ id, title, text, children }: { id: string; title: string; text?: ReactNode; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-20 space-y-5">
      <div className="border-b border-ink pb-2"><h2 id={`${id}-h`} className="display text-2xl">{title}</h2>{text && <p className="mt-1 text-sm text-soft">{text}</p>}</div>
      {children}
    </section>
  );
}

function Tags({ tags, onChange, error }: { tags: string[]; onChange: (t: string[]) => void; error?: string }) {
  const [text, setText] = useState('');
  const add = () => {
    const next = [...tags];
    text.split(',').map((t) => t.trim().toLowerCase()).filter(Boolean).forEach((t) => { if (!next.includes(t) && next.length < 15) next.push(t.slice(0, 30)); });
    onChange(next);
    setText('');
  };
  return (
    <div>
      <Field label="Tags" optional value={text} onChange={(e) => setText(e.target.value)} error={error} hint="Words customers might search for. Press Enter or a comma after each."
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); add(); } }} onBlur={() => text.trim() && add()} />
      {tags.length > 0 && <ul className="mt-2 flex flex-wrap gap-2">{tags.map((t) => (
        <li key={t} className="flex items-center gap-1 bg-ivory py-1 pl-2.5 pr-1 text-sm">{t}<button type="button" aria-label={`Remove ${t}`} onClick={() => onChange(tags.filter((x) => x !== t))} className="grid size-6 place-items-center hover:bg-beige"><X size={13} /></button></li>
      ))}</ul>}
    </div>
  );
}

function Sizes({ f, set, presets, error }: { f: FormState; set: (p: Partial<FormState>) => void; presets: { name: string; sizes: string[] }[]; error?: string }) {
  const [custom, setCustom] = useState('');
  const withSizes = (sizes: string[]) => {
    const stock = Object.fromEntries(f.colours.map((c) => [c.key, Object.fromEntries(sizes.map((s) => [s, f.stock[c.key]?.[s] !== undefined ? f.stock[c.key][s] : '0']))]));
    set({ sizes, stock });
  };
  const toggle = (s: string) => withSizes(f.sizes.includes(s) ? f.sizes.filter((x) => x !== s) : [...f.sizes, s]);
  const addCustom = () => {
    const s = custom.trim().slice(0, 20);
    if (s && !f.sizes.some((x) => x.toLowerCase() === s.toLowerCase())) withSizes([...f.sizes, s]);
    setCustom('');
  };
  const presetSizes = presets.flatMap((p) => p.sizes);
  return (
    <div className="space-y-4">
      {presets.map((p) => (
        <fieldset key={p.name}><legend className="text-sm text-soft">{p.name}</legend>
          <div className="mt-2 flex flex-wrap gap-2">{p.sizes.map((s) => (
            <button key={s} type="button" aria-pressed={f.sizes.includes(s)} onClick={() => toggle(s)}
              className={cn('min-w-12 border px-3 py-2 text-sm', f.sizes.includes(s) ? 'border-ink bg-ink text-paper' : 'border-line hover:border-ink')}>{s}</button>
          ))}</div>
        </fieldset>
      ))}
      <div className="flex items-end gap-2">
        <Field label="Custom size" optional className="w-48" value={custom} maxLength={20} onChange={(e) => setCustom(e.target.value)} placeholder="e.g. 42 Long"
          onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addCustom(); } }} />
        <Button variant="outline" className="min-h-12 px-4" onClick={addCustom}>Add</Button>
      </div>
      {f.sizes.length > 0 && (
        <p className="text-sm">Offered in: {f.sizes.map((s, i) => <span key={s}>{i > 0 && ', '}<strong>{s}</strong>{!presetSizes.includes(s) && <button type="button" aria-label={`Remove size ${s}`} onClick={() => toggle(s)} className="ml-0.5 align-middle text-soft hover:text-ink"><X size={12} /></button>}</span>)}</p>
      )}
      {error && !f.sizes.length && <p className="text-sm text-sale" role="alert">{error}</p>}
    </div>
  );
}

function Measurements({ f, set, suggestions }: { f: FormState; set: (p: Partial<FormState>) => void; suggestions: string[]; error?: string }) {
  const [own, setOwn] = useState('');
  if (!f.sizes.length) return null;
  const toggle = (m: string) => set({ measures: f.measures.includes(m) ? f.measures.filter((x) => x !== m) : [...f.measures, m] });
  const value = (m: string, s: string, v: string) => set({ values: { ...f.values, [m]: { ...(f.values[m] ?? {}), [s]: v.replace(/[^\d.]/g, '') } } });
  return (
    <div className="space-y-4 bg-ivory p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="font-medium">Measurements <span className="font-normal text-soft">optional</span></p>
        <div role="radiogroup" aria-label="Unit" className="flex border border-line bg-paper text-sm">
          {(['cm', 'in'] as const).map((u) => <button key={u} type="button" role="radio" aria-checked={f.unit === u} onClick={() => set({ unit: u })} className={cn('px-3 py-1.5', f.unit === u && 'bg-ink text-paper')}>{u === 'cm' ? 'Centimetres' : 'Inches'}</button>)}
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {[...new Set([...suggestions, ...f.measures])].map((m) => (
          <button key={m} type="button" aria-pressed={f.measures.includes(m)} onClick={() => toggle(m)} className={cn('border px-2.5 py-1.5 text-sm', f.measures.includes(m) ? 'border-ink bg-ink text-paper' : 'border-line bg-paper hover:border-ink')}>{m}</button>
        ))}
        <span className="flex items-center gap-1">
          <input aria-label="Another measurement" value={own} onChange={(e) => setOwn(e.target.value)} placeholder="Another…" maxLength={40}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); if (own.trim() && !f.measures.includes(own.trim())) set({ measures: [...f.measures, own.trim()] }); setOwn(''); } }}
            className="h-9 w-32 border border-line bg-paper px-2 text-sm" />
        </span>
      </div>
      {f.measures.length > 0 && (
        <div className="overflow-x-auto">
          <table className="text-sm">
            <thead><tr><th className="py-2 pr-3 text-left font-normal text-soft">{f.unit}</th>{f.sizes.map((s) => <th key={s} className="px-1 font-medium">{s}</th>)}</tr></thead>
            <tbody>{f.measures.map((m) => (
              <tr key={m}><th className="py-1 pr-3 text-left font-normal">{m}</th>{f.sizes.map((s) => (
                <td key={s} className="px-1 py-1"><input aria-label={`${m}, size ${s}, in ${f.unit}`} inputMode="decimal" value={f.values[m]?.[s] ?? ''} onChange={(e) => value(m, s, e.target.value)}
                  className="h-10 w-16 border border-line bg-paper px-2 text-center tabular-nums" /></td>
              ))}</tr>
            ))}</tbody>
          </table>
          <p className="mt-2 text-xs text-soft">Leave a cell empty if you don’t have that measurement.</p>
        </div>
      )}
    </div>
  );
}

function SizeChart({ f, set, charts }: { f: FormState; set: (p: Partial<FormState>) => void; charts: ListingOptions['sizeCharts'] }) {
  const chart = f.chart;
  const setChart = (c: Partial<FormState['chart']>) => set({ chart: { ...chart, ...c } });
  const fromMeasurements = () => setChart({
    mode: 'custom', columns: ['Size', ...f.measures.map((m) => `${m} (${f.unit})`)],
    rows: f.sizes.map((s) => [s, ...f.measures.map((m) => f.values[m]?.[s] ?? '')]),
  });
  const shown = chart.mode === 'existing' ? charts.find((c) => c.id === chart.id) : chart.mode === 'custom' ? chart : null;
  return (
    <div className="space-y-3">
      <Select label="Size chart shown to customers" value={chart.mode === 'existing' ? `c${chart.id}` : chart.mode}
        onChange={(e) => { const v = e.target.value; if (v === 'default' || v === 'custom') setChart(v === 'custom' && !chart.columns.length ? { mode: 'custom', columns: ['Size', 'Bust'], rows: f.sizes.map((s) => [s, '']) } : { mode: v }); else setChart({ mode: 'existing', id: Number(v.slice(1)) }); }}>
        <option value="default">VEYRA’s standard chart for the category</option>
        {charts.map((c) => <option key={c.id} value={`c${c.id}`}>{c.standard ? 'VEYRA: ' : 'Yours: '}{c.name}</option>)}
        <option value="custom">A chart just for this product</option>
      </Select>
      {chart.mode === 'custom' && (
        <div className="space-y-2">
          <div className="flex flex-wrap gap-3 text-sm">
            {f.measures.length > 0 && <button type="button" className="link-drawn" onClick={fromMeasurements}>Fill in from the measurements above</button>}
            <button type="button" className="link-drawn" onClick={() => setChart({ columns: [...chart.columns, ''], rows: chart.rows.map((r) => [...r, '']) })}>Add a column</button>
            <button type="button" className="link-drawn" onClick={() => setChart({ rows: [...chart.rows, chart.columns.map(() => '')] })}>Add a row</button>
          </div>
          <div className="overflow-x-auto">
            <table className="text-sm"><thead><tr>{chart.columns.map((c, i) => (
              <th key={i} className="p-1"><input aria-label={`Column ${i + 1} heading`} value={c} maxLength={30} onChange={(e) => setChart({ columns: chart.columns.map((x, j) => j === i ? e.target.value : x) })} className="h-10 w-28 border border-ink px-2 font-medium" /></th>
            ))}</tr></thead>
              <tbody>{chart.rows.map((r, ri) => (
                <tr key={ri}>{r.map((cell, ci) => (
                  <td key={ci} className="p-1"><input aria-label={`Row ${ri + 1}, ${chart.columns[ci] || `column ${ci + 1}`}`} value={cell} maxLength={30}
                    onChange={(e) => setChart({ rows: chart.rows.map((row, j) => j === ri ? row.map((x, k) => k === ci ? e.target.value : x) : row) })} className="h-10 w-28 border border-line px-2" /></td>
                ))}<td><button type="button" aria-label={`Remove row ${ri + 1}`} onClick={() => setChart({ rows: chart.rows.filter((_, j) => j !== ri) })} className="grid size-9 place-items-center hover:bg-ivory"><X size={14} /></button></td></tr>
              ))}</tbody></table>
          </div>
        </div>
      )}
      {shown && chart.mode === 'existing' && (
        <details className="text-sm"><summary className="cursor-pointer">Preview the chart</summary>
          <table className="mt-2 text-sm"><thead><tr>{shown.columns.map((c) => <th key={c} className="border-b border-ink px-3 py-1 text-left font-medium">{c}</th>)}</tr></thead>
            <tbody>{shown.rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className="border-b border-line px-3 py-1">{c}</td>)}</tr>)}</tbody></table>
        </details>
      )}
    </div>
  );
}

function StockGrid({ f, set, fresh }: { f: FormState; set: (p: Partial<FormState>) => void; fresh: boolean }) {
  const total = useMemo(() => f.colours.reduce((n, c) => n + f.sizes.reduce((m, s) => m + Number(f.stock[c.key]?.[s] ?? 0), 0), 0), [f]);
  if (!f.sizes.length || !f.colours.length) return <p className="text-sm text-soft">Add colours and sizes first.</p>;
  const setCell = (k: string, s: string, v: Cell) => set({ stock: { ...f.stock, [k]: { ...f.stock[k], [s]: v } } });
  return (
    <div className="overflow-x-auto">
      <table className="text-sm">
        <thead><tr><th className="py-2 pr-3 text-left font-normal text-soft">Colour</th>{f.sizes.map((s) => <th key={s} className="px-1 font-medium">{s}</th>)}</tr></thead>
        <tbody>{f.colours.map((c) => (
          <tr key={c.key}>
            <th className="py-1 pr-3 text-left font-normal"><span className="flex items-center gap-2 whitespace-nowrap"><span className="size-3 rounded-full border border-line" style={{ background: c.hex }} />{c.name || 'Unnamed'}</span></th>
            {f.sizes.map((s) => {
              const v = f.stock[c.key]?.[s];
              const existing = !!f.variantIds[c.key]?.[s];
              const locked = existing && !fresh;
              return (
                <td key={s} className="px-1 py-1 text-center">
                  {v == null ? <button type="button" onClick={() => setCell(c.key, s, '0')} className="h-10 w-16 border border-dashed border-line text-soft hover:border-ink" aria-label={`Offer ${c.name} in ${s}`}>Add</button>
                    : locked ? <span className="inline-block h-10 w-16 border border-line bg-ivory leading-10 tabular-nums" title="Change in Inventory">{v}</span>
                    : <span className="relative inline-block">
                        <input aria-label={`${c.name || 'Colour'}, size ${s}, stock`} inputMode="numeric" value={v} onChange={(e) => setCell(c.key, s, e.target.value.replace(/\D/g, '').slice(0, 5))} className="h-10 w-16 border border-line px-2 text-center tabular-nums" />
                        {f.colours.length * f.sizes.length > 1 && <button type="button" aria-label={`Don’t offer ${c.name} in ${s}`} onClick={() => setCell(c.key, s, null)} className="absolute -right-1.5 -top-1.5 grid size-4 place-items-center rounded-full bg-paper text-soft shadow hover:text-ink"><X size={10} /></button>}
                      </span>}
                </td>
              );
            })}
          </tr>
        ))}</tbody>
      </table>
      {fresh && <p className="mt-2 text-sm text-soft">{total} pieces in total.</p>}
    </div>
  );
}

function Photos({ productId, onChange }: { productId: number; onChange: () => void }) {
  const { data, retry } = useApi(() => photosApi.product(productId), [productId]);
  const [changed, setChanged] = useState<ProductPhotos | null>(null);
  const product = changed ?? data;
  const working = product?.colours.some((c) => c.photos.some((p) => ['pending_processing', 'processing', 'processed'].includes(p.status)));
  useEffect(() => {
    if (!working) return;
    const t = setInterval(() => { photosApi.product(productId).then(setChanged, () => {}); }, 2500);
    return () => clearInterval(t);
  }, [working, productId]);
  if (!product) return <div className="skeleton h-48" />;
  return (
    <div className="space-y-10">
      {product.colours.map((c) => <ColourPhotos key={c.id} product={product} colour={c} onChange={(p) => { setChanged(p); onChange(); }} onUploaded={() => { setChanged(null); retry(); onChange(); }} />)}
      <p className="text-sm text-soft">{product.rule}. Drag photos to reorder them; the first is the main photo. <Link to={`/seller/products/${productId}`} className="link-drawn">Photo tips</Link></p>
    </div>
  );
}
