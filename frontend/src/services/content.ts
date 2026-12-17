import { useEffect, useState } from 'react';
import { announcements as fallbackAnnouncements } from '@/data/navigation';
import { campaign, categoryPages, homeCategories } from '@/data/categories';
import { infoPages } from '@/data/info';
import { api } from './api';

/*
 * Site content VEYRA's team edits in the admin (homepage hero, banners, category tiles, announcements and the
 * information pages). The site asks once per visit; if the API can't be reached it shows the content it shipped with.
 */

export interface ContentLink { label: string; link: string }
export interface HeroContent { headline: string[]; subheading: string; photo: string; photoAlt: string; focus: string; primary: ContentLink; secondary: ContentLink | null }
export interface BannerContent { placement: 'home_editorial' | 'home_promo'; headline: string[]; text: string; photo: string; photoAlt: string; focus: string; linkLabel: string; link: string; tone: 'ink' | 'champagne' | 'ivory' }
export interface Tile { title: string; link: string; photo: string; focus: string }
export interface SiteContent {
  announcements: { text: string; link: string }[];
  hero: HeroContent | null;
  banners: BannerContent[];
  tiles: Tile[];
  pages: { slug: string; title: string }[];
}
export interface ContentPage {
  slug: string; title: string; intro: string; layout: 'sections' | 'faqs';
  sections: { heading: string; text: string }[];
  faqs: { question: string; answer: string; topic: string }[];
  photo: string; photoAlt: string; contactForm: boolean;
  contact: { email: string; phone: string; whatsapp: string; address: string; hours: string } | null;
  version: number; updatedAt: string;
}

export const fallbackSite: SiteContent = {
  announcements: fallbackAnnouncements.map((text) => ({ text, link: '' })),
  hero: {
    headline: ['FASHION,', 'REDEFINED.'], subheading: 'Discover pieces that express your style.', photo: campaign.hero,
    photoAlt: 'Two models in cream tailoring and slim sunglasses, standing in a golden field', focus: '',
    primary: { label: 'Shop now', link: '/shop' }, secondary: { label: 'Explore collections', link: '/collections/the-minimalist' },
  },
  banners: [{
    placement: 'home_editorial', headline: ['THE ART OF', 'EVERYDAY STYLE.'], text: 'One roll-neck, one good belt, and the confidence to stop there.',
    photo: campaign.editorial, photoAlt: 'Model in a black roll-neck and trousers with a gold chain belt, reclining against a pale backdrop',
    focus: '', linkLabel: 'Discover the edit', link: '/collections/the-minimalist', tone: 'ink',
  }],
  tiles: homeCategories.map((c) => ({ title: c.title, link: `/${c.slug}`, photo: c.image, focus: c.focus ?? '' })),
  pages: Object.entries(infoPages).map(([slug, p]) => ({ slug, title: p.title })),
};

export function fallbackPage(slug: string): ContentPage | null {
  const p = infoPages[slug];
  if (!p) return null;
  const faqs = p.sections.filter((s) => s.faq);
  return {
    slug, title: p.title, intro: p.intro, layout: faqs.length ? 'faqs' : 'sections',
    sections: faqs.length ? [] : p.sections.map(({ heading, text }) => ({ heading, text })),
    faqs: faqs.map((s) => ({ question: s.heading, answer: s.text, topic: '' })),
    photo: p.image ? campaign.about : '', photoAlt: p.image ? 'Three models in pastel tailoring in an open field' : '',
    contactForm: !!p.form, contact: null, version: 0, updatedAt: '',
  };
}

let site: Promise<SiteContent> | null = null;
let loaded: SiteContent | null = null;

export function loadSite(): Promise<SiteContent> {
  site ??= api.get<SiteContent>('content/site/').then(
    (s) => (loaded = s),
    () => (loaded = fallbackSite),
  );
  return site;
}

/**
 * The site's content. `wait` holds back for at most that long before showing the shipped content, so an edited
 * homepage doesn't flash the old words first; parts that aren't urgent pass 0 and update when the answer arrives.
 */
export function useSiteContent(wait = 0): SiteContent | null {
  const [content, setContent] = useState<SiteContent | null>(loaded ?? (wait ? null : fallbackSite));
  useEffect(() => {
    if (loaded) return setContent(loaded);
    let live = true;
    const t = wait ? setTimeout(() => live && setContent((c) => c ?? fallbackSite), wait) : undefined;
    loadSite().then((s) => { if (live) setContent(s); });
    return () => { live = false; clearTimeout(t); };
  }, [wait]);
  return content;
}

export const fetchPage = (slug: string) => api.get<ContentPage>(`content/pages/${encodeURIComponent(slug)}/`);

/** The category a tile links to, for the shipped tiles' framing and the page title. */
export const tileCategory = (t: Tile) => categoryPages[t.link.replace(/^\//, '')];

export const newsletterApi = {
  subscribe: (email: string, source = 'footer') => api.post<{ ok: boolean }>('newsletter/', { email, source }),
  confirm: (email: string, token: string, unsubscribe = false) => api.post<{ ok: boolean }>('newsletter/confirm/', { email, token, unsubscribe }),
};
