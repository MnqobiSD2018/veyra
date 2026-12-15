import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import type { Shot } from '@/types';
import { imageUrl } from '@/utils/image';
import { AddedNotice, type Added } from '@/components/cart/AddedNotice';

interface FlyRequest { image: Shot; from?: Element | null; quantity: number; label: Omit<Added, 'id' | 'image' | 'top'> }
interface Flight { id: number; image: Shot; x: number; y: number; width: number; height: number; toX: number; toY: number }

interface FlightValue {
  /** Attach to the header's bag icon: the landing point. */
  bagRef: React.RefObject<HTMLButtonElement | null>;
  fly: (request: FlyRequest) => void;
  /** Units added to the cart whose thumbnail has not landed yet. The header count waits for these. */
  airborne: number;
  /** Increments on each landing; drives the bag icon's bounce. */
  landings: number;
}

const FlightContext = createContext<FlightValue | null>(null);
const FLIGHT_MS = 1050;
const THUMB = 84;
let nextId = 0;

const onScreen = (r: DOMRect) => r.bottom > 80 && r.top < innerHeight - 40 && r.width > 0;

export function FlightProvider({ children }: { children: ReactNode }) {
  const reduced = useReducedMotion();
  const bagRef = useRef<HTMLButtonElement>(null);
  const [flights, setFlights] = useState<Flight[]>([]);
  const [airborne, setAirborne] = useState(0);
  const [landings, setLandings] = useState(0);
  const [added, setAdded] = useState<Added | null>(null);
  const hide = useRef<ReturnType<typeof setTimeout>>(undefined);

  const fly = useCallback<FlightValue['fly']>(({ image, from, quantity, label }) => {
    const id = ++nextId;
    const land = () => {
      setFlights((cur) => cur.filter((f) => f.id !== id));
      setAirborne((n) => Math.max(0, n - quantity));
      setLandings((n) => n + 1);
      setAdded({ id, image, top: (bagRef.current?.getBoundingClientRect().bottom ?? 64) + 16, ...label });
      clearTimeout(hide.current);
      hide.current = setTimeout(() => setAdded(null), 3600);
    };
    const start = from?.getBoundingClientRect();
    const end = bagRef.current?.getBoundingClientRect();
    if (reduced || !start || !end || !onScreen(start)) return land();

    setAirborne((n) => n + quantity);
    setFlights((cur) => [...cur, {
      id, image, width: start.width, height: start.height, x: start.left, y: start.top,
      toX: end.left + end.width / 2, toY: end.top + end.height / 2,
    }]);
    // A timer, not onAnimationComplete, so the count still settles if the tab is hidden mid-flight.
    setTimeout(land, FLIGHT_MS);
  }, [reduced]);

  const value = useMemo(() => ({ bagRef, fly, airborne, landings }), [fly, airborne, landings]);

  return (
    <FlightContext value={value}>
      {children}
      <div aria-hidden className="pointer-events-none fixed inset-0 z-[90] overflow-hidden">
        {flights.map((f) => <FlyingThumb key={f.id} flight={f} />)}
      </div>
      <AnimatePresence>{added && <AddedNotice key="added" added={added} onClose={() => setAdded(null)} />}</AnimatePresence>
    </FlightContext>
  );
}

/**
 * Two movements: the photograph lifts off the page and contracts to a thumbnail, then travels to
 * the bag. Easing x and y differently bends the path into an arc without computing a curve.
 */
function FlyingThumb({ flight: f }: { flight: Flight }) {
  const cx = f.x + f.width / 2;
  const cy = f.y + f.height / 2;
  const small = Math.min(1, THUMB / f.width);
  const dx = f.toX - cx;
  const dy = f.toY - cy;
  const times = [0, 0.36, 0.94, 1];
  return (
    <motion.div
      className="absolute top-0 left-0 overflow-hidden bg-ivory shadow-[0_18px_40px_-12px_rgb(17_17_17/0.35)] will-change-transform"
      style={{ width: f.width, height: f.height, left: f.x, top: f.y }}
      initial={{ x: 0, y: 0, scale: 1, opacity: 1 }}
      animate={{
        x: [0, dx * 0.04, dx, dx],
        y: [0, -18, dy, dy],
        scale: [1, small, small * 0.3, small * 0.2],
        opacity: [1, 1, 0.9, 0],
      }}
      transition={{
        duration: FLIGHT_MS / 1000,
        times,
        x: { duration: FLIGHT_MS / 1000, times, ease: ['easeOut', [0.5, 0, 0.6, 1], 'linear'] },
        y: { duration: FLIGHT_MS / 1000, times, ease: [[0.22, 0.7, 0.16, 1], [0.3, 0.1, 0.3, 1], 'linear'] },
        scale: { duration: FLIGHT_MS / 1000, times, ease: [[0.22, 0.7, 0.16, 1], 'easeIn', 'linear'] },
      }}
    >
      <img src={imageUrl(f.image, { width: 480, ratio: '3:4' })} alt="" className="size-full object-cover" />
    </motion.div>
  );
}

export function useFlight() {
  const v = useContext(FlightContext);
  if (!v) throw new Error('useFlight must be used inside FlightProvider');
  return v;
}
