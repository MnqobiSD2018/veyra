import { Link } from 'react-router-dom';

export function Breadcrumbs({ items }: { items: { label: string; to?: string }[] }) {
  return (
    <nav aria-label="Breadcrumb" className="no-scrollbar overflow-x-auto text-sm text-soft">
      <ol className="flex items-center gap-2 whitespace-nowrap">
        {items.map((it, i) => (
          <li key={it.label} className="flex items-center gap-2">
            {i > 0 && <span aria-hidden>/</span>}
            {it.to ? <Link to={it.to} className="group py-2 hover:text-ink"><span className="link-draw group-hover:bg-[length:100%_1px]">{it.label}</span></Link> : <span aria-current="page" className="text-ink">{it.label}</span>}
          </li>
        ))}
      </ol>
    </nav>
  );
}
