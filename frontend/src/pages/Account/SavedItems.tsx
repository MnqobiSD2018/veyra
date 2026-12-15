import { useTitle } from '@/hooks/useTitle';
import { WishlistGrid } from '@/components/wishlist/WishlistGrid';
import { PanelHead } from './PanelHead';

export function SavedItems() {
  useTitle('Wishlist');
  return <><PanelHead title="Wishlist" /><WishlistGrid narrow /></>;
}
