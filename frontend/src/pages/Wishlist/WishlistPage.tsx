import { useWishlist } from '@/context/WishlistContext';
import { useTitle } from '@/hooks/useTitle';
import { WishlistGrid } from '@/components/wishlist/WishlistGrid';
import { plural } from '@/utils/format';

export default function WishlistPage() {
  const { items } = useWishlist();
  useTitle('Wishlist');
  return (
    <div className="shell pt-10 pb-24 lg:pt-16">
      <header className="mb-8 lg:mb-12"><h1 className="display text-[clamp(2.4rem,6vw,4.75rem)]">Wishlist</h1>{items.length > 0 && <p className="mt-2 text-soft">{plural(items.length, 'saved piece')}, kept in this browser.</p>}</header>
      <WishlistGrid />
    </div>
  );
}
