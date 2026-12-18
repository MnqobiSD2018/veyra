import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { AnimatePresence, motion, useAnimationControls } from 'framer-motion';
import { Heart, Menu, Search, ShoppingBag, User } from 'lucide-react';
import { navItems } from '@/data/navigation';
import { useCart } from '@/context/CartContext';
import { useFlight } from '@/context/FlightContext';
import { useUI } from '@/context/UIContext';
import { useWishlist } from '@/context/WishlistContext';
import { Logo } from '@/components/common/Logo';
import { Ticker } from '@/components/common/Ticker';
import { MegaMenu } from '@/components/navigation/MegaMenu';
import { NotificationBell } from './NotificationBell';
import { cn } from '@/utils/cn';

const iconButton = 'relative grid size-11 place-items-center transition-opacity duration-300 hover:opacity-60';

export function Header() {
  const { pathname, search } = useLocation();
  const { open } = useUI();
  const { items } = useWishlist();
  const [menu, setMenu] = useState<string | null>(null);
  const [scrolled, setScrolled] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    const onScroll = () => setScrolled(scrollY > 90);
    onScroll();
    addEventListener('scroll', onScroll, { passive: true });
    return () => removeEventListener('scroll', onScroll);
  }, []);
  useEffect(() => setMenu(null), [pathname, search]);

  // A short delay on both sides so crossing the bar diagonally does not flicker menus.
  const show = (label: string | null, delay = 90) => { clearTimeout(timer.current); timer.current = setTimeout(() => setMenu(label), delay); };
  const active = navItems.find((n) => n.label === menu && n.mega);
  const solid = pathname !== '/' || scrolled || !!active;

  return (
    <header
      className={cn('sticky top-0 z-50 border-b transition-colors duration-500', solid ? 'border-line bg-paper' : 'border-transparent bg-transparent')}
      onMouseLeave={() => show(null, 180)}
      onKeyDown={(e) => { if (e.key === 'Escape') setMenu(null); }}
      onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setMenu(null); }}
    >
      <div className="shell flex h-16 items-center justify-between gap-4 lg:h-19">
        <div className="flex items-center gap-1 max-lg:-ml-2.5">
          <button type="button" className={cn(iconButton, 'lg:hidden')} aria-label="Open menu" onClick={() => open('menu')}><Menu size={22} strokeWidth={1.4} /></button>
          <Link to="/" aria-label="VEYRA home" className="flex min-h-11 items-center"><Logo className="h-[17px] lg:h-5" /></Link>
        </div>

        <nav aria-label="Main" className="hidden h-full lg:block">
          <ul className="flex h-full items-center gap-[clamp(0.75rem,1.4vw,2.1rem)] xl:gap-[clamp(0.9rem,1.9vw,2.1rem)]">
            {navItems.map((n) => (
              <li key={n.label} className="flex h-full items-center" onMouseEnter={() => show(n.mega ? n.label : null)}>
                <NavLink to={n.to} end={n.to === '/'} data-active={menu === n.label} onFocus={() => setMenu(n.mega ? n.label : null)} aria-expanded={n.mega ? menu === n.label : undefined}
                  className={cn('link-draw text-[14.5px] whitespace-nowrap', n.accent && 'text-sale', n.edit && 'font-medium')}>
                  {n.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        <div className="-mr-2.5 flex items-center">
          <button type="button" className={iconButton} aria-label="Search" onClick={() => open('search')}><Search size={20} strokeWidth={1.4} /></button>
          <NotificationBell className="max-sm:hidden" />
          <Link to="/account" className={cn(iconButton, 'max-lg:hidden')} aria-label="Account"><User size={20} strokeWidth={1.4} /></Link>
          <Link to="/wishlist" className={cn(iconButton, 'max-sm:hidden')} aria-label={`Wishlist, ${items.length} saved`}>
            <Heart size={20} strokeWidth={1.4} />
            {items.length > 0 && <span className="absolute top-2.5 right-2 size-1.5 rounded-full bg-sale" />}
          </Link>
          <BagButton />
        </div>
      </div>
      <AnimatePresence>{active?.mega && <MegaMenu key={active.label} content={active.mega} onEnter={() => clearTimeout(timer.current)} />}</AnimatePresence>
    </header>
  );
}

/** The landing point for the add-to-bag flight: it bounces, and its count rolls over, on arrival. */
function BagButton() {
  const { open } = useUI();
  const { count } = useCart();
  const { bagRef, airborne, landings } = useFlight();
  const controls = useAnimationControls();
  const shown = count - airborne;

  useEffect(() => {
    if (landings) controls.start({ scale: [1, 1.16, 0.96, 1], y: [0, 2, -1, 0], transition: { duration: 0.55, times: [0, 0.35, 0.7, 1], ease: 'easeOut' } });
  }, [landings, controls]);

  return (
    <button ref={bagRef} type="button" className={iconButton} aria-label={`Shopping bag, ${count} ${count === 1 ? 'item' : 'items'}`} onClick={() => open('bag')}>
      <motion.span animate={controls} className="relative grid place-items-center">
        <ShoppingBag size={20} strokeWidth={1.4} />
        <AnimatePresence>
          {shown > 0 && (
            <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} exit={{ scale: 0 }} transition={{ duration: 0.3 }} className="absolute -top-1.5 -right-2 grid h-4.5 min-w-4.5 place-items-center rounded-full bg-ink px-1 text-[10.5px] leading-none font-semibold text-paper">
              <Ticker value={shown} />
            </motion.span>
          )}
        </AnimatePresence>
      </motion.span>
    </button>
  );
}
