import { lazy, Suspense } from 'react';
import { createBrowserRouter, Navigate } from 'react-router-dom';
import { Layout } from '@/components/layout/Layout';
import { FlightProvider } from '@/context/FlightContext';
import { UIProvider } from '@/context/UIContext';
import { categoryPages } from '@/data/categories';
import { HomePage } from '@/pages/Home/HomePage';
import { CategoryRoute, CollectionRoute } from '@/pages/Shop/ShopPage';
import { TwoDollarEditPage } from '@/pages/TwoDollarEdit/TwoDollarEditPage';
import { ErrorPage, NotFoundPage } from '@/pages/Info/NotFoundPage';

const ProductPage = lazy(() => import('@/pages/ProductDetails/ProductPage'));
const SearchPage = lazy(() => import('@/pages/Search/SearchPage'));
const WishlistPage = lazy(() => import('@/pages/Wishlist/WishlistPage'));
const CartPage = lazy(() => import('@/pages/Cart/CartPage'));
const CheckoutPage = lazy(() => import('@/pages/Checkout/CheckoutPage'));
const ConfirmationPage = lazy(() => import('@/pages/Checkout/ConfirmationPage'));
const LoginPage = lazy(() => import('@/pages/Auth/LoginPage'));
const RegisterPage = lazy(() => import('@/pages/Auth/RegisterPage'));
const ApplyToSellPage = lazy(() => import('@/pages/Sell/SellPage'));
const SellerProductsPage = lazy(() => import('@/pages/Seller/ProductsPage'));
const SellerPhotosPage = lazy(() => import('@/pages/Seller/PhotosPage'));
const SellerDealsPage = lazy(() => import('@/pages/Seller/DealsPage'));
const SellerOverview = lazy(() => import('@/pages/Seller/OverviewPage'));
const SellerListings = lazy(() => import('@/pages/Seller/ListingsPage'));
const SellerListingForm = lazy(() => import('@/pages/Seller/ListingForm'));
const SellerAnalytics = lazy(() => import('@/pages/Seller/AnalyticsPage'));
const SellerEarnings = lazy(() => import('@/pages/Seller/StorePages').then((m) => ({ default: m.EarningsPage })));
const SellerReviews = lazy(() => import('@/pages/Seller/StorePages').then((m) => ({ default: m.ReviewsPage })));
const SellerPromotions = lazy(() => import('@/pages/Seller/StorePages').then((m) => ({ default: m.PromotionsPage })));
const SellerSettings = lazy(() => import('@/pages/Seller/StorePages').then((m) => ({ default: m.SettingsPage })));
const ForgotPasswordPage = lazy(() => import('@/pages/Auth/ForgotPasswordPage'));
const ResetPasswordPage = lazy(() => import('@/pages/Auth/ResetPasswordPage'));
const VerifyEmailPage = lazy(() => import('@/pages/Auth/VerifyEmailPage'));
const TrackPage = lazy(() => import('@/pages/Orders/TrackPage'));
const InfoPage = lazy(() => import('@/pages/Info/InfoPage'));
const account = () => import('@/pages/Account');
const AccountLayout = lazy(() => account().then((m) => ({ default: m.AccountLayout })));
const Overview = lazy(() => account().then((m) => ({ default: m.Overview })));
const Profile = lazy(() => account().then((m) => ({ default: m.Profile })));
const Addresses = lazy(() => account().then((m) => ({ default: m.Addresses })));
const SavedItems = lazy(() => account().then((m) => ({ default: m.SavedItems })));
const Settings = lazy(() => account().then((m) => ({ default: m.Settings })));
const OrderHistory = lazy(() => import('@/pages/Orders/OrderHistory'));
const OrderDetail = lazy(() => import('@/pages/Orders/OrderDetail'));
const PosLayout = lazy(() => import('@/pages/Pos/PosLayout').then((m) => ({ default: m.PosLayout })));
const SellPage = lazy(() => import('@/pages/Pos/SellPage'));
const SalesPage = lazy(() => import('@/pages/Pos/SalesPage'));
const SaleDetail = lazy(() => import('@/pages/Pos/SaleDetail'));
const TodayPage = lazy(() => import('@/pages/Pos/TodayPage'));
const StockPage = lazy(() => import('@/pages/Pos/StockPage'));
const StaffPage = lazy(() => import('@/pages/Pos/StaffPage'));
const SellerOrdersPage = lazy(() => import('@/pages/Seller/OrdersPage'));
const SellerOrderPage = lazy(() => import('@/pages/Seller/OrderPage'));
const PayoutsPage = lazy(() => import('@/pages/Seller/PayoutsPage'));
const Notifications = lazy(() => account().then((m) => ({ default: m.Notifications })));
const support = () => import('@/pages/Support/Support');
const SupportList = lazy(() => support().then((m) => ({ default: m.SupportList })));
const NewTicketPage = lazy(() => support().then((m) => ({ default: m.NewTicketPage })));
const TicketPage = lazy(() => support().then((m) => ({ default: m.TicketPage })));
const GuestTicketPage = lazy(() => support());
const NewsletterPage = lazy(() => import('@/pages/Info/NewsletterPage'));
/** Seller-area pages share the till's frame. */
const SellerPanel = ({ children }: { children: React.ReactNode }) => <div className="mx-auto w-full max-w-4xl px-4 py-8 sm:px-6">{children}</div>;

/** The bag flight and the confirmation link into the app, so these providers sit inside the router. */
const Shell = () => <UIProvider><FlightProvider><Layout /></FlightProvider></UIProvider>;

export const router = createBrowserRouter([
  {
    // The seller's till: its own frame, outside the storefront's header and footer.
    path: '/seller',
    element: <Suspense fallback={null}><PosLayout /></Suspense>,
    errorElement: <ErrorPage />,
    children: [
      { path: 'overview', element: <SellerOverview /> },
      { path: 'listings', element: <SellerListings /> },
      { path: 'listings/new', element: <SellerListingForm /> },
      { path: 'listings/:id', element: <SellerListingForm /> },
      { path: 'analytics', element: <SellerAnalytics /> },
      { path: 'earnings', element: <SellerEarnings /> },
      { path: 'reviews', element: <SellerReviews /> },
      { path: 'promotions', element: <SellerPromotions /> },
      { path: 'settings', element: <SellerSettings /> },
      { path: 'pos', element: <SellPage /> },
      { path: 'pos/sales', element: <SalesPage /> },
      { path: 'pos/sales/:number', element: <SaleDetail /> },
      { path: 'pos/today', element: <TodayPage /> },
      { path: 'pos/stock', element: <StockPage /> },
      { path: 'pos/staff', element: <StaffPage /> },
      { path: 'orders', element: <SellerOrdersPage /> },
      { path: 'orders/:number', element: <SellerOrderPage /> },
      { path: 'payouts', element: <PayoutsPage /> },
      { path: 'products', element: <SellerProductsPage /> },
      { path: 'products/:id', element: <SellerPhotosPage /> },
      { path: 'deals', element: <SellerDealsPage /> },
      { path: 'notifications', element: <SellerPanel><Notifications /></SellerPanel> },
      { path: 'support', element: <SellerPanel><SupportList audience="seller" /></SellerPanel> },
      { path: 'support/new', element: <SellerPanel><NewTicketPage audience="seller" /></SellerPanel> },
      { path: 'support/:number', element: <SellerPanel><TicketPage audience="seller" /></SellerPanel> },
    ],
  },
  {
    element: <Shell />,
    errorElement: <ErrorPage />,
    children: [
      { path: '/', element: <HomePage /> },
      ...Object.keys(categoryPages).map((slug) => ({ path: `/${slug}`, element: <CategoryRoute slug={slug} /> })),
      { path: '/collections/:slug', element: <CollectionRoute /> },
      { path: '/product/:slug', element: <ProductPage /> },
      { path: '/search', element: <SearchPage /> },
      { path: '/wishlist', element: <WishlistPage /> },
      { path: '/cart', element: <CartPage /> },
      { path: '/checkout', element: <CheckoutPage /> },
      { path: '/order-confirmation/:id', element: <ConfirmationPage /> },
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
      { path: '/sell', element: <ApplyToSellPage /> },
      { path: '/the-2-edit', element: <TwoDollarEditPage /> },
      { path: '/forgot-password', element: <ForgotPasswordPage /> },
      { path: '/reset-password', element: <ResetPasswordPage /> },
      { path: '/verify-email', element: <VerifyEmailPage /> },
      { path: '/track', element: <TrackPage /> },
      { path: '/info/:slug', element: <InfoPage /> },
      { path: '/support/:number', element: <GuestTicketPage /> },
      { path: '/newsletter', element: <NewsletterPage /> },
      { path: '/new-arrivals', element: <Navigate to="/new" replace /> },
      {
        path: '/account', element: <AccountLayout />,
        children: [
          { index: true, element: <Overview /> },
          { path: 'profile', element: <Profile /> },
          { path: 'addresses', element: <Addresses /> },
          { path: 'orders', element: <OrderHistory /> },
          { path: 'orders/:id', element: <OrderDetail /> },
          { path: 'wishlist', element: <SavedItems /> },
          { path: 'settings', element: <Settings /> },
          { path: 'notifications', element: <Notifications /> },
          { path: 'support', element: <SupportList /> },
          { path: 'support/new', element: <NewTicketPage /> },
          { path: 'support/:number', element: <TicketPage /> },
        ],
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]);
