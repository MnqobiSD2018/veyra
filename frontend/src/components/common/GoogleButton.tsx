import { useEffect, useRef, useState } from 'react';
import { useAuth } from '@/context/AuthContext';
import type { ApiError } from '@/services/api';

/**
 * "Continue with Google", using Google Identity Services. Google returns a signed ID token, which the
 * VEYRA API verifies with Google's own library before signing anyone in. Shown only once the site has a
 * Google client ID configured; until then there is no button at all rather than one that does nothing.
 */

interface GoogleId {
  initialize: (o: { client_id: string; callback: (r: { credential: string }) => void; ux_mode?: 'popup'; context?: string }) => void;
  renderButton: (el: HTMLElement, o: Record<string, unknown>) => void;
}
declare global { interface Window { google?: { accounts: { id: GoogleId } } } }

let loader: Promise<void> | null = null;
function loadGoogle(): Promise<void> {
  loader ??= new Promise((resolve, reject) => {
    const s = document.createElement('script');
    s.src = 'https://accounts.google.com/gsi/client';
    s.async = true;
    s.onload = () => resolve();
    s.onerror = () => { loader = null; reject(new Error('Google sign-in could not load.')); };
    document.head.appendChild(s);
  });
  return loader;
}

export function GoogleButton({ context, onError, onSuccess }: { context: 'signin' | 'signup'; onError: (message: string) => void; onSuccess?: () => void }) {
  const { googleClientId, loginWithGoogle } = useAuth();
  const box = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!googleClientId || !box.current) return;
    let live = true;
    loadGoogle()
      .then(() => {
        if (!live || !box.current || !window.google) return;
        window.google.accounts.id.initialize({
          client_id: googleClientId,
          ux_mode: 'popup',
          context,
          callback: ({ credential }) => {
            loginWithGoogle(credential).then(onSuccess, (e: ApiError) => onError(e.message));
          },
        });
        window.google.accounts.id.renderButton(box.current, {
          type: 'standard', theme: 'outline', size: 'large', shape: 'rectangular', logo_alignment: 'center',
          text: context === 'signup' ? 'signup_with' : 'continue_with', width: Math.min(box.current.offsetWidth || 400, 400),
        });
      })
      .catch(() => live && setFailed(true));
    return () => { live = false; };
  }, [googleClientId, context, loginWithGoogle, onError, onSuccess]);

  if (!googleClientId) return null;
  return (
    <div className="mt-8">
      <div ref={box} className="flex min-h-11 justify-center" />
      {failed && <p className="mt-2 text-sm text-soft">Google sign-in couldn’t load. Check your connection, or use your email below.</p>}
      <p className="mt-3 text-center text-xs text-soft">By continuing with Google you agree to our <a href="/info/terms" className="underline">Terms</a> and <a href="/info/privacy" className="underline">Privacy Policy</a>.</p>
      <div className="mt-6 flex items-center gap-4 text-xs tracking-[0.2em] text-soft uppercase"><span className="h-px flex-1 bg-line" />or<span className="h-px flex-1 bg-line" /></div>
    </div>
  );
}
