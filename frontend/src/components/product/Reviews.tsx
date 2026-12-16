import { useState, type FormEvent } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Star } from 'lucide-react';
import { reviewsApi, type RatingSummary } from '@/services/promotions';
import { ApiError } from '@/services/api';
import { useApi } from '@/hooks/useApi';
import { useAuth } from '@/context/AuthContext';
import { Button } from '@/components/common/Button';
import { Field, TextArea } from '@/components/common/Field';
import { FormAlert } from '@/components/common/FormAlert';
import { formatDate } from '@/utils/format';
import { cn } from '@/utils/cn';

export function Stars({ value, size = 14, className }: { value: number; size?: number; className?: string }) {
  return (
    <span className={cn('inline-flex gap-0.5', className)} aria-hidden>
      {[1, 2, 3, 4, 5].map((n) => <Star key={n} size={size} strokeWidth={1.4} className={n <= Math.round(value) ? 'fill-ink text-ink' : 'text-muted'} />)}
    </span>
  );
}

/** "★★★★★ 4.8 (12)", linking to the reviews. Nothing until there is a review to show. */
export function RatingLink({ summary }: { summary: RatingSummary | null }) {
  if (!summary?.count || summary.average === null) return null;
  return (
    <a href="#reviews" className="inline-flex items-center gap-2 text-sm">
      <Stars value={summary.average} />
      <span className="link-drawn">{summary.average.toFixed(1)} <span className="text-soft">({summary.count} review{summary.count === 1 ? '' : 's'})</span></span>
      <span className="sr-only">, rated {summary.average} out of 5</span>
    </a>
  );
}

export function useReviews(slug: string) {
  return useApi(() => reviewsApi.forProduct(slug), [slug]);
}

export function Reviews({ slug, data }: { slug: string; data: ReturnType<typeof useReviews>['data'] }) {
  const summary = data?.summary;
  return (
    <section id="reviews" aria-labelledby="reviews-title" className="shell scroll-mt-24 pt-20 lg:pt-28">
      <div className="grid gap-10 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)] lg:gap-16">
        <div>
          <h2 id="reviews-title" className="display text-[clamp(2rem,4vw,3rem)]">Reviews</h2>
          {summary && summary.count > 0 && summary.average !== null ? (
            <>
              <p className="mt-4 flex items-baseline gap-3"><span className="display text-5xl">{summary.average.toFixed(1)}</span><Stars value={summary.average} size={16} /></p>
              <p className="mt-1 text-sm text-soft">From {summary.count} verified buyer{summary.count === 1 ? '' : 's'}</p>
              <dl className="mt-5 space-y-1.5 text-sm">
                {Object.entries(summary.stars).sort(([a], [b]) => Number(b) - Number(a)).map(([stars, n]) => (
                  <div key={stars} className="flex items-center gap-3">
                    <dt className="w-12 shrink-0 text-soft">{stars} star{stars === '1' ? '' : 's'}</dt>
                    <dd className="flex flex-1 items-center gap-3"><span className="h-1 flex-1 bg-beige"><span className="block h-1 bg-ink" style={{ width: `${(n / summary.count) * 100}%` }} /></span><span className="w-6 text-right tabular-nums">{n}</span></dd>
                  </div>
                ))}
              </dl>
            </>
          ) : <p className="mt-4 text-sm text-soft">No reviews yet. Reviews here come only from customers who bought this piece.</p>}
          <WriteReview slug={slug} />
        </div>
        <ul className="divide-y divide-line border-y border-line">
          {data?.results.map((r) => (
            <li key={r.id} className="py-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Stars value={r.rating} />
                <p className="text-sm text-soft">{formatDate(r.publishedAt)}</p>
              </div>
              {r.title && <h3 className="mt-2 font-medium">{r.title}</h3>}
              <p className="mt-1.5 whitespace-pre-line">{r.body}</p>
              <p className="mt-3 text-sm text-soft">{r.name} · Verified purchase{r.colour && ` · ${r.colour}`}{r.size && `, size ${r.size}`}</p>
            </li>
          ))}
          {data && !data.results.length && <li className="py-6 text-soft">Be the first to share how it wears.</li>}
        </ul>
      </div>
    </section>
  );
}

function WriteReview({ slug }: { slug: string }) {
  const { user } = useAuth();
  const location = useLocation();
  const can = useApi(() => (user ? reviewsApi.eligibility(slug) : Promise.resolve(null)), [slug, user?.email]);
  const [open, setOpen] = useState(false);
  const [rating, setRating] = useState(0);
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  if (!user) return <p className="mt-6 text-sm text-soft">Bought this piece? <Link to="/login" state={{ from: location.pathname }} className="link-drawn text-ink">Sign in</Link> to review it.</p>;
  if (!can.data) return null;
  if (sent) return <FormAlert tone="success" className="mt-6">Thank you. We read every review before it appears, usually within a day.</FormAlert>;
  if (!can.data.canReview) {
    const mine = can.data.review;
    return <p className="mt-6 text-sm text-soft">{mine ? `Your review: ${mine.statusLabel.toLowerCase()}.` : can.data.reason}</p>;
  }
  if (!open) return <Button variant="outline" className="mt-6" onClick={() => setOpen(true)}>Write a review</Button>;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const next: Record<string, string> = {};
    if (!rating) next.rating = 'Choose 1 to 5 stars.';
    if (body.trim().length < 20) next.body = 'Tell us a little more: at least 20 characters.';
    setErrors(next);
    if (Object.keys(next).length) return;
    setBusy(true);
    try {
      await reviewsApi.write({ product: slug, rating, title, body });
      setSent(true);
    } catch (err) {
      setErrors(err instanceof ApiError ? Object.fromEntries(Object.entries(err.fields).map(([k, v]) => [k, v[0]])) : {});
      if (err instanceof ApiError && !Object.keys(err.fields).length) setErrors({ form: err.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate className="mt-6 space-y-4 border-t border-line pt-6">
      {errors.form && <FormAlert>{errors.form}</FormAlert>}
      <fieldset>
        <legend className="mb-1.5 text-sm font-medium">Your rating</legend>
        <div className="flex gap-1" role="radiogroup" aria-label="Your rating">
          {[1, 2, 3, 4, 5].map((n) => (
            <button key={n} type="button" role="radio" aria-checked={rating === n} aria-label={`${n} star${n === 1 ? '' : 's'}`} onClick={() => setRating(n)} className="grid size-10 place-items-center">
              <Star size={22} strokeWidth={1.4} className={n <= rating ? 'fill-ink text-ink' : 'text-muted'} />
            </button>
          ))}
        </div>
        {errors.rating && <p className="mt-1 text-sm text-sale">{errors.rating}</p>}
      </fieldset>
      <Field label="Headline" optional maxLength={100} value={title} onChange={(e) => setTitle(e.target.value)} />
      <TextArea label="Your review" rows={5} maxLength={2000} value={body} error={errors.body} hint="How it fits, feels and wears. Please leave out personal details." onChange={(e) => setBody(e.target.value)} />
      <Button type="submit" disabled={busy}>{busy ? 'Sending' : 'Send review'}</Button>
    </form>
  );
}
