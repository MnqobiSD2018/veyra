import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, useParams } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { useTitle } from '@/hooks/useTitle';
import { fallbackPage, fetchPage, useSiteContent, type ContentPage } from '@/services/content';
import { TicketForm } from '@/pages/Support/Support';
import { Accordion } from '@/components/common/Accordion';
import { Photo } from '@/components/common/Photo';
import { Reveal } from '@/components/common/Reveal';
import { cn } from '@/utils/cn';
import { NotFoundPage } from './NotFoundPage';

/** Information and legal pages. VEYRA's team edits them in the admin; the shipped wording shows if the API can't be reached. */
export default function InfoPage() {
  const { slug = '' } = useParams();
  const [page, setPage] = useState<ContentPage | null | undefined>(undefined);
  const pages = useSiteContent()?.pages ?? [];
  useEffect(() => {
    let live = true;
    setPage(undefined);
    fetchPage(slug).then((p) => live && setPage(p), (e: { status?: number }) => live && setPage(e.status === 404 ? null : fallbackPage(slug)));
    return () => { live = false; };
  }, [slug]);
  useTitle(page?.title);
  if (page === null) return <NotFoundPage />;
  return (
    <div className="shell pt-10 pb-24 lg:pt-16">
      <div className="grid gap-10 lg:grid-cols-[13rem_minmax(0,1fr)] lg:gap-20">
        <nav aria-label="Information" className="hidden lg:block">
          <ul className="sticky top-28">{pages.map((p) => <li key={p.slug}><NavLink to={`/info/${p.slug}`} className={({ isActive }) => cn('flex min-h-10 items-center', isActive ? 'font-medium' : 'text-soft hover:text-ink')}>{p.title}</NavLink></li>)}</ul>
        </nav>
        {!page ? <div aria-busy="true"><div className="skeleton h-16 max-w-md" /><div className="skeleton mt-6 h-6 max-w-xl" /><div className="skeleton mt-12 h-64" /></div> : (
          <div className="max-w-4xl">
            <h1 className="display text-[clamp(2.4rem,6vw,5rem)]">{page.title}</h1>
            <p className="mt-4 max-w-2xl text-lg text-soft sm:text-xl">{page.intro}</p>
            {page.photo && <Reveal className="relative mt-10 aspect-[16/9] overflow-hidden bg-beige"><Photo shot={page.photo} alt={page.photoAlt} sizes="(min-width:1024px) 60vw, 100vw" maxWidth={1920} /></Reveal>}
            <div className="mt-10 lg:mt-14">
              {page.layout === 'faqs'
                ? <div className="border-t border-line">{page.faqs.map((q, i) => <Accordion key={slug + q.question} title={q.question} defaultOpen={i === 0}><p className="max-w-2xl whitespace-pre-line">{q.answer}</p></Accordion>)}</div>
                : <dl className="grid gap-x-12 gap-y-9 sm:grid-cols-2">{page.sections.map((s) => <div key={s.heading}><dt className="display text-2xl">{s.heading}</dt><dd className="mt-2 whitespace-pre-line text-soft">{s.text}</dd></div>)}</dl>}
            </div>
            {page.contact && <ContactDetails contact={page.contact} />}
            {page.contactForm && <ContactForm key={slug} />}
            {page.updatedAt && (slug === 'terms' || slug === 'privacy') && <p className="mt-14 text-sm text-soft">Last updated {new Date(page.updatedAt).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}.</p>}
          </div>
        )}
      </div>
    </div>
  );
}

function ContactDetails({ contact: c }: { contact: NonNullable<ContentPage['contact']> }) {
  const rows = [
    c.email && { label: 'Email', value: <a href={`mailto:${c.email}`} className="link-drawn">{c.email}</a> },
    c.phone && { label: 'Phone', value: <a href={`tel:${c.phone.replace(/\s/g, '')}`} className="link-drawn">{c.phone}</a> },
    c.whatsapp && { label: 'WhatsApp', value: c.whatsapp },
    c.address && { label: 'Address', value: c.address },
    c.hours && { label: 'Hours', value: c.hours },
  ].filter(Boolean) as { label: string; value: React.ReactNode }[];
  if (!rows.length) return null;
  return <dl className="mt-12 grid max-w-2xl gap-x-8 gap-y-3 sm:grid-cols-[8rem_1fr]">{rows.map((r) => <div key={r.label} className="contents"><dt className="text-soft">{r.label}</dt><dd>{r.value}</dd></div>)}</dl>;
}

/** Opens a support conversation. Signed in, it's kept in the account; otherwise we email a private link to it. */
function ContactForm() {
  const { user } = useAuth();
  const [opened, setOpened] = useState<{ number: string; link: string } | null>(null);
  const thanks = useRef<HTMLDivElement>(null);
  // The form disappears on success, so move focus to the message that replaces it.
  useEffect(() => { if (opened) thanks.current?.focus(); }, [opened]);
  if (opened) {
    return (
      <div ref={thanks} tabIndex={-1} role="status" className="mt-12 bg-ivory p-6 outline-none sm:p-8">
        <h2 className="display text-2xl">Thanks, we’ve got your message</h2>
        <p className="mt-2 text-soft">Your reference is {opened.number}. A person at VEYRA will reply, usually within one working day.
          {user ? ' You’ll find the conversation under Support in your account.' : ' We’ve emailed you a private link to the conversation; keep it to read and send replies.'}</p>
        {user && <Link to={`/account/support/${opened.number}`} className="link-drawn mt-4 inline-block">Open the conversation</Link>}
      </div>
    );
  }
  return (
    <section className="mt-12">
      <h2 className="display mb-5 text-2xl">Send a message</h2>
      <TicketForm guest={!user} onOpened={(number, link) => setOpened({ number, link })} />
    </section>
  );
}
