import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useApi } from '@/hooks/useApi';
import { useTitle } from '@/hooks/useTitle';
import { photosApi } from '@/services/seller';
import { Field } from '@/components/common/Field';
import { Photo } from '@/components/common/Photo';
import { plural } from '@/utils/format';

/** The store's products, and how their photographs stand. Editing the listings themselves comes with the seller dashboard. */
export default function ProductsPage() {
  useTitle('Product photos');
  const [q, setQ] = useState('');
  const [query, setQuery] = useState('');
  useEffect(() => { const t = setTimeout(() => setQuery(q.trim()), 300); return () => clearTimeout(t); }, [q]);
  const { data } = useApi(() => photosApi.products(query), [query]);

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="display text-4xl">Product photos</h1>
          <p className="mt-1 max-w-xl text-soft">Upload photos for each colour. VEYRA frames them to one standard and checks every one before it’s in the shop.</p>
        </div>
        <Field label="Search" type="search" className="w-full sm:w-72" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or style code" />
      </div>
      {!data ? <div className="skeleton mt-8 h-64" /> : !data.length ? (
        <p className="mt-16 text-center text-soft">{query ? 'No products match.' : 'You have no products yet. Until your full seller dashboard arrives, VEYRA adds your listings with you.'}</p>
      ) : (
        <ul className="mt-8 divide-y divide-line border-y border-line">
          {data.map((p) => {
            const notes = [p.photosInShop ? `${p.photosInShop} in the shop` : 'No photos in the shop', p.waiting && `${p.waiting} waiting`,
              p.rejected && `${p.rejected} rejected`, p.coloursWithoutPhotos && `${plural(p.coloursWithoutPhotos, 'colour')} without photos`].filter(Boolean);
            return (
              <li key={p.id}>
                <Link to={`/seller/products/${p.id}`} className="flex items-center gap-4 py-4 hover:bg-ivory sm:px-2">
                  <div className="relative h-20 w-15 shrink-0 overflow-hidden bg-beige">{p.cover && <Photo shot={p.cover} alt="" ratio="3:4" sizes="60px" maxWidth={480} />}</div>
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">{p.name}</p>
                    <p className="text-sm text-soft">{p.styleCode} · {p.statusLabel} · {plural(p.colours, 'colour')}</p>
                  </div>
                  <p className="hidden max-w-xs text-right text-sm sm:block">{notes.join(' · ')}</p>
                  {(p.coloursWithoutPhotos > 0 || p.rejected > 0) && <span className="bg-ink px-1.5 py-0.5 text-[0.65rem] text-paper">TO DO</span>}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
