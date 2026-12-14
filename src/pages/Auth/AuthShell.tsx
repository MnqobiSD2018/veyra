import type { ReactNode } from 'react';
import { motion } from 'framer-motion';
import { campaign } from '@/data/categories';
import { Photo } from '@/components/common/Photo';
import { EASE } from '@/utils/motion';

export function AuthShell({ title, intro, children }: { title: string; intro: string; children: ReactNode }) {
  return (
    <div className="grid lg:min-h-[46rem] lg:grid-cols-2">
      <motion.div className="relative hidden overflow-hidden bg-ivory lg:block" initial={{ clipPath: 'inset(0 100% 0 0)' }} animate={{ clipPath: 'inset(0 0% 0 0)' }} transition={{ duration: 1.1, ease: EASE }}>
        <Photo shot={campaign.auth} alt="Model in a black roll-neck and wide-brimmed hat" sizes="50vw" maxWidth={1920} focus="62% 50%" priority />
      </motion.div>
      <div className="flex items-center px-[clamp(1rem,5vw,5rem)] py-14 lg:py-20">
        <div className="mx-auto w-full max-w-md">
          <h1 className="display text-[clamp(2.4rem,4.5vw,3.75rem)]">{title}</h1>
          <p className="mt-3 text-soft">{intro}</p>
          {children}
          <p className="mt-8 border-l-2 border-champagne pl-4 text-sm text-soft">Accounts are simulated in this prototype. Nothing is verified and your password is never stored, so please don’t use a real one.</p>
        </div>
      </div>
    </div>
  );
}
