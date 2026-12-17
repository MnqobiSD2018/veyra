import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowUpRight } from 'lucide-react';
import { useTitle } from '@/hooks/useTitle';
import { isExternal, notificationsApi, type Notice } from '@/services/notifications';
import { Button } from '@/components/common/Button';
import { FormAlert } from '@/components/common/FormAlert';
import { LoadingSkeleton } from '@/components/common/LoadingSkeleton';
import { formatDate } from '@/utils/format';
import { cn } from '@/utils/cn';
import { PanelHead } from './PanelHead';

/** Everything VEYRA has told this person, newest first. Opening one marks it read. Used in the account and seller areas. */
export function Notifications() {
  useTitle('Notifications');
  const [items, setItems] = useState<Notice[] | null>(null);
  const [page, setPage] = useState(1);
  const [more, setMore] = useState(false);
  const [unread, setUnread] = useState(0);
  const [error, setError] = useState('');

  useEffect(() => {
    notificationsApi.list(page).then((r) => {
      setItems((prev) => (page === 1 ? r.results : [...(prev ?? []), ...r.results]));
      setMore(!!r.next);
      setUnread(r.unread);
    }, (e: Error) => setError(e.message));
  }, [page]);

  const markRead = (ids?: number[]) => notificationsApi.read(ids).then((r) => {
    setUnread(r.unread);
    setItems((list) => list?.map((n) => (!ids || ids.includes(n.id) ? { ...n, read: true } : n)) ?? null);
  }, () => {});

  if (error) return <><PanelHead title="Notifications" /><FormAlert>{error}</FormAlert></>;
  if (!items) return <><PanelHead title="Notifications" /><LoadingSkeleton /></>;
  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-x-6">
        <PanelHead title="Notifications" text={items.length ? 'Updates about your orders, messages and account. We email the important ones too.' : 'Nothing yet. Order updates and replies from VEYRA will appear here.'} />
        {unread > 0 && <button type="button" onClick={() => markRead()} className="link-drawn mb-7 ml-auto min-h-9 text-sm lg:mb-9">Mark all as read</button>}
      </div>
      {items.length > 0 && (
        <ul className="border-t border-line">
          {items.map((n) => <NoticeRow key={n.id} notice={n} onOpen={() => !n.read && markRead([n.id])} />)}
        </ul>
      )}
      {more && <Button variant="outline" className="mt-8" onClick={() => setPage((p) => p + 1)}>Show older</Button>}
    </>
  );
}

function NoticeRow({ notice: n, onOpen }: { notice: Notice; onOpen: () => void }) {
  const body = n.body.replace(/\n{2,}/g, '\n').trim();
  const inner = (
    <>
      <span aria-hidden className={cn('mt-2 size-2 shrink-0 rounded-full', n.read ? 'bg-transparent' : 'bg-ink')} />
      <span className="min-w-0 flex-1">
        <span className={cn('block', !n.read && 'font-medium')}>{n.title}{!n.read && <span className="sr-only"> (unread)</span>}</span>
        {body && <span className="mt-0.5 line-clamp-2 block text-sm whitespace-pre-line text-soft">{body}</span>}
        <span className="mt-1 block text-xs text-soft">{formatDate(n.createdAt, true)}</span>
      </span>
      {n.link && isExternal(n.link) && <ArrowUpRight size={16} strokeWidth={1.5} className="mt-1 shrink-0 text-soft" aria-label="Opens in a new tab" />}
    </>
  );
  const cls = 'flex gap-4 py-5 transition-colors hover:bg-ivory/60 sm:px-3';
  return (
    <li className="border-b border-line">
      {!n.link ? <button type="button" onClick={onOpen} className={cn(cls, 'w-full text-left')}>{inner}</button>
        : isExternal(n.link) ? <a href={n.link} target="_blank" rel="noreferrer" onClick={onOpen} className={cls}>{inner}</a>
          : <Link to={n.link} onClick={onOpen} className={cls}>{inner}</Link>}
    </li>
  );
}
