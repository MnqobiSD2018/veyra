import type { Transition, Variants } from 'framer-motion';

export const EASE = [0.22, 0.7, 0.16, 1] as const;
export const slide: Transition = { duration: 0.5, ease: EASE };

export const stagger: Variants = { hidden: {}, show: { transition: { staggerChildren: 0.06 } } };
export const riseItem: Variants = {
  hidden: { opacity: 0, y: 22 },
  show: { opacity: 1, y: 0, transition: { duration: 0.6, ease: EASE } },
};
