import { Suspense, useEffect, useRef } from 'react';
import { useLocation, useNavigationType, useOutlet } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { CartDrawer } from '@/components/cart/CartDrawer';
import { LoadingSkeleton } from '@/components/common/LoadingSkeleton';
import { MobileMenu } from '@/components/navigation/MobileMenu';
import { SearchOverlay } from '@/components/search/SearchOverlay';
import { useUI } from '@/context/UIContext';
import { AnnouncementBar } from './AnnouncementBar';
import { Footer } from './Footer';
import { Header } from './Header';

export function Layout() {
  const { pathname, key } = useLocation();
  const outlet = useOutlet();
  const { close } = useUI();
  const restore = useScrollMemory(key);
  // Account sections swap inside their own layout, so they share one page transition.
  const pageKey = pathname.startsWith('/account') ? '/account' : pathname;

  useEffect(() => close(), [pathname]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <>
      <a href="#main" className="sr-only z-[99] bg-ink px-5 py-3 text-paper focus:not-sr-only focus:fixed focus:top-2 focus:left-2">Skip to content</a>
      <AnnouncementBar />
      <Header />
      <AnimatePresence mode="wait" initial={false} onExitComplete={restore}>
        <motion.main id="main" key={pageKey} className="min-h-[70dvh] overflow-x-clip" initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { duration: 0.45, ease: 'easeOut' } }} exit={{ opacity: 0, transition: { duration: 0.18 } }}>
          <Suspense fallback={<LoadingSkeleton />}>{outlet}</Suspense>
        </motion.main>
      </AnimatePresence>
      <Footer />
      <CartDrawer />
      <MobileMenu />
      <SearchOverlay />
    </>
  );
}

/** New pages open at the top; Back and Forward return to where you were. Runs between exit and enter. */
function useScrollMemory(key: string) {
  const positions = useRef(new Map<string, number>());
  const type = useNavigationType();
  const target = useRef(0);

  useEffect(() => { history.scrollRestoration = 'manual'; }, []);
  useEffect(() => {
    target.current = type === 'POP' ? positions.current.get(key) ?? 0 : 0;
    const save = () => positions.current.set(key, scrollY);
    // Ignore the jump our own restore causes while the previous page is leaving.
    const t = setTimeout(() => addEventListener('scroll', save, { passive: true }), 400);
    return () => { clearTimeout(t); removeEventListener('scroll', save); };
  }, [key, type]);

  return () => {
    const top = target.current;
    scrollTo({ top, behavior: 'instant' });
    if (top) requestAnimationFrame(() => requestAnimationFrame(() => scrollTo({ top, behavior: 'instant' })));
  };
}
