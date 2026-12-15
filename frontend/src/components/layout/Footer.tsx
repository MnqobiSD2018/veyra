import { Link } from 'react-router-dom';
import { footerColumns } from '@/data/navigation';
import { Accordion } from '@/components/common/Accordion';
import { Logo } from '@/components/common/Logo';
import { NewsletterForm } from '@/components/common/NewsletterForm';

const socials = [
  { name: 'Instagram', href: 'https://www.instagram.com/', icon: <><rect x="3" y="3" width="18" height="18" rx="5" /><circle cx="12" cy="12" r="4.2" /><circle cx="17.3" cy="6.7" r=".6" fill="currentColor" /></> },
  { name: 'Facebook', href: 'https://www.facebook.com/', icon: <path d="M14.500 21v-8h3l.5-3.500h-3.500V7.300c0-1 .4-1.800 1.900-1.800H18V2.600C17.500 2.500 16.500 2.400 15.400 2.400c-2.500 0-4.200 1.500-4.200 4.400v2.700H8V13h3.200v8" /> },
  { name: 'TikTok', href: 'https://www.tiktok.com/', icon: <path d="M14 3v11.600a3.900 3.900 0 1 1-3.900-3.900M14 3c.3 2.900 2.300 4.900 5.200 5.100" /> },
  { name: 'Pinterest', href: 'https://www.pinterest.com/', icon: <><circle cx="12" cy="12" r="9.200" /><path d="M9.200 13.200c-1.700-3.200.3-6 3.100-6 2.500 0 4 1.700 3.600 4.200-.4 2.400-2 3.900-3.600 3.600-1-.2-1.500-1-1.300-2M12.200 10L9.800 20.600" /></> },
];

export function Footer() {
  return (
    <footer className="on-dark bg-ink text-paper">
      <div className="shell grid grid-cols-[minmax(0,1fr)] gap-12 pt-16 pb-12 lg:grid-cols-[1.25fr_2fr] lg:gap-24 lg:pt-24">
        <div className="max-w-sm">
          <Logo className="h-7" />
          <p className="mt-5 text-paper/75">A modern fashion marketplace for clothing, footwear, watches, bags and accessories.</p>
          <div className="mt-8"><NewsletterForm dark label="Email for new arrivals" /></div>
        </div>

        <nav aria-label="Footer" className="hidden grid-cols-3 gap-8 md:grid">
          {footerColumns.map((c) => (
            <div key={c.heading}>
              <h2 className="mb-5 font-medium">{c.heading}</h2>
              <ul className="space-y-3 text-paper/75">{c.links.map((l) => <li key={l.to}><Link to={l.to} className="link-draw hover:text-paper">{l.label}</Link></li>)}</ul>
            </div>
          ))}
        </nav>
        <nav aria-label="Footer" className="border-t border-paper/20 md:hidden">
          {footerColumns.map((c) => (
            <Accordion key={c.heading} title={c.heading} className="border-paper/20">
              <ul className="text-paper/80">{c.links.map((l) => <li key={l.to}><Link to={l.to} className="flex min-h-11 items-center">{l.label}</Link></li>)}</ul>
            </Accordion>
          ))}
        </nav>
      </div>
      <div className="shell flex flex-col-reverse items-start justify-between gap-5 border-paper/20 pb-10 text-sm text-paper/70 sm:flex-row sm:items-center">
        <p>© {new Date().getFullYear()} VEYRA. Prototype storefront with sample products.</p>
        <ul className="-ml-3 flex sm:-mr-3 sm:ml-0">
          {socials.map((s) => (
            <li key={s.name}>
              <a href={s.href} target="_blank" rel="noreferrer" aria-label={`${s.name} (opens in a new tab)`} className="grid size-11 place-items-center text-paper transition-opacity hover:opacity-60">
                <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round">{s.icon}</svg>
              </a>
            </li>
          ))}
        </ul>
      </div>
    </footer>
  );
}
