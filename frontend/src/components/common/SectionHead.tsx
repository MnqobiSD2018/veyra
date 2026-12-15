import { Link } from 'react-router-dom';
import { Reveal } from './Reveal';

export function SectionHead({ title, to, linkLabel, children }: { title: string; to?: string; linkLabel?: string; children?: React.ReactNode }) {
  return (
    <Reveal className="mb-7 flex items-end justify-between gap-6 sm:mb-10">
      <h2 className="display text-[clamp(2rem,4.6vw,3.75rem)]">{title}</h2>
      <div className="flex shrink-0 items-center gap-5 pb-1.5">
        {to && <Link to={to} className="link-drawn text-sm font-medium whitespace-nowrap sm:text-[15px]">{linkLabel ?? 'View all'}</Link>}
        {children}
      </div>
    </Reveal>
  );
}
