import type { Product } from '@/types';
import { api } from './api';

/* The $2 Edit, live campaigns and reviews. Prices and limits are decided on the server; these only show them. */

export const TWO_DOLLAR_EDIT = 'the-2-edit';

export interface LiveCampaign { slug: string; name: string; kind: 'flash_sale' | 'campaign'; headline: string; subheading: string; startsAt: string; endsAt: string }
export const fetchLivePromotions = () => api.get<{ campaigns: LiveCampaign[]; twoDollarEdit: number }>('promotions/live/');

export const fetchTwoDollarPicks = (count = 8) =>
  api.get<{ results: Product[] }>(`catalogue/products/?collection=${TWO_DOLLAR_EDIT}&page_size=${count}`).then((r) => r.results);

/** "Ends in 3 days", "Ends in 5 hours", "Ends today". */
export function endsIn(iso: string | null): string {
  if (!iso) return '';
  const ms = new Date(iso).getTime() - Date.now();
  if (ms <= 0) return 'Ended';
  const hours = Math.floor(ms / 3_600_000);
  if (hours < 1) return 'Ends within the hour';
  if (hours < 24) return `Ends in ${hours} hour${hours === 1 ? '' : 's'}`;
  const days = Math.round(hours / 24);
  return `Ends in ${days} day${days === 1 ? '' : 's'}`;
}

// ---------------------------------------------------------------- reviews

export interface Review { id: number; rating: number; title: string; body: string; name: string; colour: string; size: string; verified: boolean; publishedAt: string }
export interface RatingSummary { average: number | null; count: number; stars: Record<string, number> }
export interface MyReview { id: number; product: { id: number; name: string; slug: string }; rating: number; title: string; body: string; status: 'pending' | 'published' | 'rejected' | 'hidden'; statusLabel: string; createdAt: string; publishedAt: string | null }

export const reviewsApi = {
  forProduct: (slug: string) => api.get<{ summary: RatingSummary; results: Review[] }>(`catalogue/products/${encodeURIComponent(slug)}/reviews/`),
  eligibility: (slug: string) => api.get<{ canReview: boolean; reason: string; review: MyReview | null }>(`account/review-eligibility/?product=${encodeURIComponent(slug)}`),
  write: (body: { product: string; rating: number; title: string; body: string }) => api.post<MyReview>('account/reviews/', body),
};
