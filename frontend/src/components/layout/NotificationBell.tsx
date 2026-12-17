import { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Bell } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { NOTICES_READ_EVENT, notificationsApi } from '@/services/notifications';
import { cn } from '@/utils/cn';

const EVERY_MS = 60_000;

/** The signed-in person's unread notifications. Checks on each page change and once a minute while the tab is open. */
export function NotificationBell({ className, to = '/account/notifications' }: { className?: string; to?: string }) {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const [unread, setUnread] = useState(0);
  const signedIn = !!user;

  useEffect(() => {
    if (!signedIn) return setUnread(0);
    let live = true;
    const check = () => { if (document.visibilityState === 'visible') notificationsApi.unread().then((r) => live && setUnread(r.unread), () => {}); };
    check();
    const t = setInterval(check, EVERY_MS);
    const onRead = (e: Event) => setUnread((e as CustomEvent<number>).detail);
    window.addEventListener(NOTICES_READ_EVENT, onRead);
    document.addEventListener('visibilitychange', check);
    return () => { live = false; clearInterval(t); window.removeEventListener(NOTICES_READ_EVENT, onRead); document.removeEventListener('visibilitychange', check); };
  }, [signedIn, pathname]);

  if (!signedIn) return null;
  return (
    <Link to={to} className={cn('relative grid size-11 place-items-center transition-opacity duration-300 hover:opacity-60', className)}
      aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}>
      <Bell size={20} strokeWidth={1.4} />
      {unread > 0 && <span className="absolute top-1.5 right-0.5 grid h-4.5 min-w-4.5 place-items-center rounded-full bg-ink px-1 text-[10.5px] leading-none font-semibold text-paper">{unread > 99 ? '99+' : unread}</span>}
    </Link>
  );
}
