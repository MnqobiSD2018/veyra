import { useTitle } from '@/hooks/useTitle';
import { Button } from '@/components/common/Button';
import { EmptyState } from '@/components/common/EmptyState';

export function NotFoundPage() {
  useTitle('Page not found');
  return <EmptyState as="h1" title="This page is off the rail" text="The link may be old, or the piece may have moved. Everything else is still hanging where it should be."><Button to="/shop">Shop all</Button><Button variant="outline" to="/">Back to home</Button></EmptyState>;
}

export function ErrorPage() {
  return (
    <main className="mx-auto max-w-md px-6 py-24 text-center">
      <h1 className="display text-4xl">This page did not load</h1>
      <p className="mt-3 text-soft">Your bag and wishlist are safe. Reload to try again.</p>
      <button type="button" onClick={() => location.reload()} className="caps mt-8 min-h-12 bg-ink px-7 text-paper">Reload</button>
    </main>
  );
}
