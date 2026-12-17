import { useEffect, useRef, useState, type DragEvent } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight, ImagePlus, LoaderCircle, Trash2 } from 'lucide-react';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { useToast } from '@/context/ToastContext';
import { ApiError } from '@/services/api';
import { photosApi, type Photo as PhotoT, type PhotoColour, type ProductPhotos } from '@/services/seller';
import { Photo } from '@/components/common/Photo';
import { cn } from '@/utils/cn';

const BUSY = new Set(['pending_processing', 'processing', 'processed']);
const TIPS = [
  'Shoot against a plain, light wall, in daylight.',
  'Show the whole piece, straight on, then details close up.',
  'At least 1200 pixels on the short side. Send the original file, not a screenshot.',
  'No watermarks, logos, text or filters. Colours must be true to the piece.',
];

/** One product's photos, colour by colour: upload, see what VEYRA made of them, reorder and remove. */
export default function PhotosPage() {
  const id = Number(useParams().id);
  const { data, notFound, retry } = useApi(() => photosApi.product(id), [id]);
  const [changed, setChanged] = useState<ProductPhotos | null>(null);
  const product = changed ?? data;
  useTitle(product ? `Photos: ${product.name}` : 'Photos');

  // Photos are processed in the background: look again until none are still being worked on.
  const working = product?.colours.some((c) => c.photos.some((p) => BUSY.has(p.status)));
  useEffect(() => {
    if (!working) return;
    const t = setInterval(() => { photosApi.product(id).then(setChanged, () => {}); }, 2500);
    return () => clearInterval(t);
  }, [working, id]);

  const back = <Link to="/seller/products" className="link-drawn text-sm">Back to products</Link>;
  if (notFound) return <div className="px-6 py-10">{back}<p className="mt-6">That product isn’t in your store.</p></div>;
  if (!product) return <div className="skeleton m-6 h-96" />;
  const refresh = () => { setChanged(null); retry(); };

  return (
    <div className="mx-auto grid w-full max-w-6xl gap-10 px-4 py-8 sm:px-6 lg:grid-cols-[1fr_18rem]">
      <div>
        {back}
        <h1 className="display mt-4 text-4xl">{product.name}</h1>
        <p className="mt-1 text-soft">{product.styleCode} · {product.statusLabel}</p>
        <div className="mt-8 space-y-12">
          {product.colours.map((c) => <ColourPhotos key={c.id} product={product} colour={c} onChange={setChanged} onUploaded={refresh} />)}
        </div>
      </div>
      <aside className="space-y-6 self-start bg-ivory p-6 text-sm lg:sticky lg:top-20">
        <div><h2 className="display text-xl">How VEYRA frames it</h2><p className="mt-1">{product.rule}. Every photo becomes 3:4 for the shop. The piece itself is never retouched or recoloured.</p></div>
        <div><h2 className="display text-xl">Good photos</h2><ul className="mt-2 list-disc space-y-1.5 pl-4">{TIPS.map((t) => <li key={t}>{t}</li>)}</ul></div>
        <p className="text-soft">Each photo is checked by a person before it’s in the shop. JPEG, PNG or WebP, up to 20 MB. Drag photos to reorder them; the first is the main photo.</p>
      </aside>
    </div>
  );
}

export function ColourPhotos({ product, colour, onChange, onUploaded }: { product: ProductPhotos; colour: PhotoColour; onChange: (p: ProductPhotos) => void; onUploaded: () => void }) {
  const { toast } = useToast();
  const input = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(0);
  const [over, setOver] = useState(false);
  const photos = colour.photos;

  const upload = async (files: File[]) => {
    if (!files.length) return;
    setUploading(files.length);
    let ok = 0;
    for (const file of files) {
      try { await photosApi.upload(product.id, colour.id, file); ok += 1; }
      catch (err) { toast(`${file.name}: ${err instanceof ApiError ? (Object.values(err.fields)[0]?.[0] ?? err.message) : 'didn’t upload.'}`); }
      setUploading((n) => n - 1);
    }
    if (input.current) input.current.value = '';
    if (ok) { toast(ok === 1 ? 'Uploaded. We’ll check it shortly.' : `${ok} photos uploaded. We’ll check them shortly.`); onUploaded(); }
  };
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); void upload([...e.dataTransfer.files]); };
  const act = async (fn: () => Promise<ProductPhotos>) => {
    try { onChange(await fn()); } catch (err) { toast(err instanceof ApiError ? err.message : 'That didn’t work. Please try again.'); }
  };
  const reorder = (order: number[]) => void act(() => photosApi.reorder(product.id, colour.id, order));
  const move = (p: PhotoT, by: number) => {
    const order = photos.map((x) => x.id);
    const i = order.indexOf(p.id);
    [order[i], order[i + by]] = [order[i + by], order[i]];
    reorder(order);
  };
  // Drag a photo onto another to put it in that place. The first photo is the main one.
  const [dragging, setDragging] = useState<number | null>(null);
  const dropOn = (target: number) => {
    if (dragging === null || dragging === target) return setDragging(null);
    const order = photos.map((x) => x.id).filter((x) => x !== dragging);
    order.splice(order.indexOf(target) + (photos.findIndex((x) => x.id === dragging) < photos.findIndex((x) => x.id === target) ? 1 : 0), 0, dragging);
    setDragging(null);
    reorder(order);
  };
  const makeMain = (p: PhotoT) => reorder([p.id, ...photos.map((x) => x.id).filter((x) => x !== p.id)]);

  return (
    <section aria-labelledby={`colour-${colour.id}`}>
      <div className="flex items-baseline justify-between gap-4 border-b border-ink pb-2">
        <h2 id={`colour-${colour.id}`} className="flex items-center gap-2 text-lg"><span className="size-4 rounded-full border border-line" style={{ background: colour.hex }} />{colour.name}</h2>
        <p className="text-sm text-soft">{colour.inShop ? `${colour.inShop} in the shop` : 'None in the shop yet'}</p>
      </div>
      <ul className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-3 xl:grid-cols-4">
        {photos.map((p, i) => (
          <li key={p.id} className={cn('text-sm', dragging === p.id && 'opacity-40')} draggable={photos.length > 1}
            onDragStart={(e) => { setDragging(p.id); e.dataTransfer.effectAllowed = 'move'; }} onDragEnd={() => setDragging(null)}
            onDragOver={(e) => { if (dragging !== null) e.preventDefault(); }} onDrop={(e) => { if (dragging !== null) { e.preventDefault(); e.stopPropagation(); dropOn(p.id); } }}>
            <div className={cn('relative aspect-[3/4] overflow-hidden bg-beige', photos.length > 1 && 'cursor-grab')}>
              {p.preview ? <Photo shot={p.preview} alt={`${colour.name}, photo ${i + 1}`} ratio="3:4" sizes="240px" maxWidth={828} />
                : <span className="absolute inset-0 grid place-items-center p-4 text-center text-soft">{BUSY.has(p.status) ? <LoaderCircle className="animate-spin" /> : 'No preview'}</span>}
              <span className={cn('absolute left-2 top-2 px-1.5 py-0.5 text-[0.65rem] uppercase tracking-wide', p.status === 'approved' ? 'bg-paper text-ink' : p.status === 'rejected' ? 'bg-sale text-paper' : 'bg-ink text-paper')}>
                {p.status === 'approved' ? 'In the shop' : p.status === 'pending_moderation' ? 'Being checked' : p.status === 'failed' ? 'Being checked' : p.statusLabel}
              </span>
              {i === 0 && <span className="absolute bottom-2 left-2 bg-paper px-1.5 py-0.5 text-[0.65rem] uppercase tracking-wide">Main photo</span>}
            </div>
            {p.status === 'rejected' && <p className="mt-2"><strong>{p.rejectionLabel}.</strong> {p.rejectionNote} <span className="text-soft">Remove it and add a better one.</span></p>}
            {p.status !== 'rejected' && p.checks.filter((c) => c.level === 'warning').map((c) => <p key={c.key} className="mt-2 text-soft">{c.message}</p>)}
            {p.live && p.status !== 'approved' && <p className="mt-2 text-soft">The earlier version stays in the shop meanwhile.</p>}
            <div className="mt-2 flex items-center gap-1">
              <button type="button" aria-label="Move earlier" disabled={i === 0} onClick={() => move(p, -1)} className="grid size-9 place-items-center hover:bg-ivory disabled:opacity-30"><ArrowLeft size={16} /></button>
              <button type="button" aria-label="Move later" disabled={i === photos.length - 1} onClick={() => move(p, 1)} className="grid size-9 place-items-center hover:bg-ivory disabled:opacity-30"><ArrowRight size={16} /></button>
              {i > 0 && <button type="button" onClick={() => makeMain(p)} className="link-drawn ml-1 text-xs">Make main</button>}
              <button type="button" aria-label="Remove photo" onClick={() => { if (window.confirm('Remove this photo from the product?')) void act(() => photosApi.remove(product.id, p.id)); }}
                className="ml-auto grid size-9 place-items-center hover:bg-ivory"><Trash2 size={16} strokeWidth={1.5} /></button>
            </div>
          </li>
        ))}
        <li>
          <button type="button" onClick={() => input.current?.click()} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}
            className={cn('flex aspect-[3/4] w-full flex-col items-center justify-center gap-2 border border-dashed p-4 text-center text-sm transition-colors', over ? 'border-ink bg-ivory' : 'border-champagne hover:border-ink')}>
            {uploading ? <><LoaderCircle className="animate-spin" /> Uploading {uploading}</> : <><ImagePlus size={22} strokeWidth={1.4} /> Add photos<span className="text-soft">or drop them here</span></>}
          </button>
          <input ref={input} type="file" multiple accept="image/jpeg,image/png,image/webp" className="sr-only" aria-label={`Upload photos of ${colour.name}`}
            onChange={(e) => void upload([...(e.target.files ?? [])])} />
        </li>
      </ul>
    </section>
  );
}
