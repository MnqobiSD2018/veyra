import type { ReactNode } from 'react';
import { motion } from 'framer-motion';
import { EASE } from '@/utils/motion';

/** An empty hanger, drawn on arrival, with one clear next step. */
export function EmptyState({ title, text, as: Title = 'h2', children }: { title: string; text: string; as?: 'h1' | 'h2'; children?: ReactNode }) {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center px-6 py-16 text-center sm:py-24">
      <svg viewBox="0 0 120 72" className="mb-8 w-32 text-champagne" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden>
        <motion.path d="M51 14a9 9 0 1 1 13 8c-3 1.6-4 3-4 6v4L8 62c-4 2.600-2 6 2 6h100c4 0 6-3.400 2-6L60 32" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 1.5, ease: EASE }} />
      </svg>
      <Title className="display text-3xl sm:text-4xl">{title}</Title>
      <p className="mt-3 text-soft">{text}</p>
      {children && <div className="mt-8 flex flex-wrap justify-center gap-3">{children}</div>}
    </div>
  );
}
