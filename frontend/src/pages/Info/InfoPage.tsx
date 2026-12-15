import { useEffect, useRef, useState, type FormEvent } from 'react';
import { NavLink, useParams } from 'react-router-dom';
import { campaign } from '@/data/categories';
import { infoPages } from '@/data/info';
import { useTitle } from '@/hooks/useTitle';
import { Accordion } from '@/components/common/Accordion';
import { Button } from '@/components/common/Button';
import { Field, TextArea } from '@/components/common/Field';
import { Photo } from '@/components/common/Photo';
import { Reveal } from '@/components/common/Reveal';
import { focusFirstError } from '@/utils/scroll';
import { isEmail } from '@/utils/validation';
import { cn } from '@/utils/cn';
import { NotFoundPage } from './NotFoundPage';

export default function InfoPage() {
  const { slug = '' } = useParams();
  const page = infoPages[slug];
  useTitle(page?.title);
  if (!page) return <NotFoundPage />;
  const faqs = page.sections.filter((s) => s.faq);
  return (
    <div className="shell pt-10 pb-24 lg:pt-16">
      <div className="grid gap-10 lg:grid-cols-[13rem_minmax(0,1fr)] lg:gap-20">
        <nav aria-label="Information" className="hidden lg:block">
          <ul className="sticky top-28">{Object.entries(infoPages).map(([k, v]) => <li key={k}><NavLink to={`/info/${k}`} className={({ isActive }) => cn('flex min-h-10 items-center', isActive ? 'font-medium' : 'text-soft hover:text-ink')}>{v.title}</NavLink></li>)}</ul>
        </nav>
        <div className="max-w-4xl">
          <h1 className="display text-[clamp(2.4rem,6vw,5rem)]">{page.title}</h1>
          <p className="mt-4 max-w-2xl text-lg text-soft sm:text-xl">{page.intro}</p>
          {page.image && <Reveal className="relative mt-10 aspect-[16/9] overflow-hidden bg-beige"><Photo shot={campaign.about} alt="Three models in pastel tailoring in an open field" sizes="(min-width:1024px) 60vw, 100vw" maxWidth={1920} /></Reveal>}
          <div className="mt-10 lg:mt-14">
            {faqs.length > 0
              ? <div className="border-t border-line">{faqs.map((s, i) => <Accordion key={slug + s.heading} title={s.heading} defaultOpen={i === 0}><p className="max-w-2xl">{s.text}</p></Accordion>)}</div>
              : <dl className="grid gap-x-12 gap-y-9 sm:grid-cols-2">{page.sections.map((s) => <div key={s.heading}><dt className="display text-2xl">{s.heading}</dt><dd className="mt-2 text-soft">{s.text}</dd></div>)}</dl>}
          </div>
          {page.form && <ContactForm key={slug} />}
        </div>
      </div>
    </div>
  );
}

/** Validates like the real thing, but is honest that no message leaves the browser. */
function ContactForm() {
  const [f, setF] = useState({ name: '', email: '', message: '' });
  const [tried, setTried] = useState(false);
  const [sent, setSent] = useState(false);
  const thanks = useRef<HTMLDivElement>(null);
  // The form disappears on success, so move focus to the message that replaces it.
  useEffect(() => { if (sent) thanks.current?.focus(); }, [sent]);
  const check = () => ({ name: f.name.trim() ? undefined : 'Enter your name.', email: isEmail(f.email) ? undefined : 'Enter an email address like name@example.com.', message: f.message.trim() ? undefined : 'Write a short message.' });
  const errors: Partial<ReturnType<typeof check>> = tried ? check() : {};
  const bind = (k: keyof typeof f) => ({ value: f[k], error: errors[k], onChange: (e: { target: { value: string } }) => setF((c) => ({ ...c, [k]: e.target.value })) });
  const submit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setTried(true);
    if (Object.values(check()).some(Boolean)) return focusFirstError(e.currentTarget);
    setSent(true);
  };
  if (sent) return <div ref={thanks} tabIndex={-1} role="status" className="mt-12 bg-ivory outline-none p-6 sm:p-8"><h2 className="display text-2xl">Thanks, {f.name.trim().split(' ')[0]}</h2><p className="mt-2 text-soft">The form works, but this prototype has no inbox behind it yet, so your message was not sent.</p></div>;
  return (
    <form onSubmit={submit} noValidate className="mt-12 grid max-w-2xl gap-4 sm:grid-cols-2">
      <h2 className="display text-2xl sm:col-span-2">Send a message</h2>
      <Field label="Name" autoComplete="name" {...bind('name')} />
      <Field label="Email" type="email" autoComplete="email" {...bind('email')} />
      <TextArea label="Message" rows={5} className="sm:col-span-2" {...bind('message')} />
      <div><Button type="submit">Send message</Button></div>
    </form>
  );
}
