import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useTitle } from '@/hooks/useTitle';
import { newsletterApi } from '@/services/content';

/** Where the newsletter email's button lands: confirms the sign-up (or, with &unsubscribe=1, takes the address off). */
export default function NewsletterPage() {
  useTitle('Newsletter');
  const [params] = useSearchParams();
  const email = params.get('email') ?? '';
  const token = params.get('token') ?? '';
  const leaving = params.get('unsubscribe') === '1';
  const [state, setState] = useState<'working' | 'done' | 'failed'>('working');
  const [message, setMessage] = useState('');
  useEffect(() => {
    if (!email || !token) { setState('failed'); return; }
    newsletterApi.confirm(email, token, leaving).then(() => setState('done'), (e: Error) => { setMessage(e.message); setState('failed'); });
  }, [email, token, leaving]);
  return (
    <div className="shell max-w-3xl pt-16 pb-28 lg:pt-24" aria-live="polite">
      {state === 'working' && <div className="skeleton h-16 max-w-md" />}
      {state === 'done' && <>
        <h1 className="display text-[clamp(2.4rem,6vw,4.5rem)]">{leaving ? 'You’re off the list' : 'You’re on the list'}</h1>
        <p className="mt-4 text-lg text-soft">{leaving ? `We won’t send newsletters to ${email} any more.` : `We’ll write to ${email} when something good arrives. Every email has a link to stop them.`}</p>
        <Link to="/shop" className="link-drawn mt-8 inline-block">Shop the latest pieces</Link>
      </>}
      {state === 'failed' && <>
        <h1 className="display text-[clamp(2.4rem,6vw,4.5rem)]">That link didn’t work</h1>
        <p className="mt-4 text-lg text-soft">{message || 'Use the button in the email we sent you.'} You can sign up again at the bottom of any page.</p>
      </>}
    </div>
  );
}
