import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { useTitle } from '@/hooks/useTitle';
import { authService } from '@/services/auth';
import { ApiError } from '@/services/api';
import { Button } from '@/components/common/Button';
import { FormAlert } from '@/components/common/FormAlert';
import { AuthShell } from './AuthShell';

export default function VerifyEmailPage() {
  useTitle('Confirm your email');
  const [params] = useSearchParams();
  const { user, setUser } = useAuth();
  const [state, setState] = useState<'checking' | 'done' | 'failed'>('checking');
  const [message, setMessage] = useState('');
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return; // links work once, so never send it twice (StrictMode runs effects twice)
    started.current = true;
    const uid = params.get('uid'), token = params.get('token');
    if (!uid || !token) { setState('failed'); setMessage('This link is incomplete.'); return; }
    authService.verifyEmail(uid, token)
      .then((u) => { if (u) setUser(u); setState('done'); })
      .catch((e: unknown) => { setState('failed'); setMessage(e instanceof ApiError ? (e.field('token') ?? e.message) : 'Something went wrong.'); });
  }, [params, setUser]);

  if (state === 'checking') return <AuthShell title="Confirming your email" intro="One moment…"><div className="skeleton mt-8 h-12" /></AuthShell>;
  if (state === 'done') {
    return (
      <AuthShell title="Email confirmed" intro="Thank you. Your email address is verified.">
        <Link to={user ? '/account' : '/login'} className="mt-8 inline-block"><Button>{user ? 'Go to your account' : 'Log in'}</Button></Link>
      </AuthShell>
    );
  }
  return (
    <AuthShell title="We couldn’t confirm your email" intro="The link may have expired or already been used.">
      <FormAlert className="mt-8">{message}</FormAlert>
      <p className="mt-6 text-soft">{user ? 'You can send a fresh link from your account.' : 'Log in and you can send a fresh link from your account.'}</p>
      <Link to={user ? '/account' : '/login'} className="link-drawn mt-4 inline-block font-medium">{user ? 'Go to your account' : 'Log in'}</Link>
    </AuthShell>
  );
}
