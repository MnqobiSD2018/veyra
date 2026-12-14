import { MotionConfig } from 'framer-motion';
import { RouterProvider } from 'react-router-dom';
import { AuthProvider } from '@/context/AuthContext';
import { CartProvider } from '@/context/CartContext';
import { ToastProvider } from '@/context/ToastContext';
import { WishlistProvider } from '@/context/WishlistContext';
import { router } from '@/routes';

export function App() {
  return (
    <MotionConfig reducedMotion="user">
      <AuthProvider>
        <WishlistProvider>
          <CartProvider>
            <ToastProvider>
              <RouterProvider router={router} />
            </ToastProvider>
          </CartProvider>
        </WishlistProvider>
      </AuthProvider>
    </MotionConfig>
  );
}
