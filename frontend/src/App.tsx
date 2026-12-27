import { useEffect, useState, Component, type ReactNode } from "react";
import { SessionProvider, useSession } from "./hooks/Session";
import { CartContext, useCart } from "./hooks/useCart";
import { Routes, Route, Link, useLocation, Navigate } from "react-router-dom";
import { Header } from "./components/Header";
import { CartDrawer } from "./components/CartDrawer";
import { HomePage } from "./pages/HomePage";
import { AuthPage } from "./pages/AuthPage";
import { ProfilePage } from "./pages/ProfilePage";
import { PreferencesPage } from "./pages/PreferencesPage";
import { AddressesPage } from "./pages/AddressesPage";
import { CartPage } from "./pages/CartPage";
import { CheckoutPage } from "./pages/CheckoutPage";
import { OrdersPage, OrderPage } from "./pages/OrdersPage";
import { Page } from "./components/Page";
import { GenieWidget } from "./components/GenieWidget";

class ErrorBoundary extends Component<{ children: ReactNode }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <Page title="Something went wrong">
        <a className="action" href="/">
          Reload Twiggy
        </a>
      </Page>
    ) : (
      this.props.children
    );
  }
}
export function App() {
  return (
    <ErrorBoundary>
      <SessionProvider>
        <Gate />
      </SessionProvider>
    </ErrorBoundary>
  );
}
function Gate() {
  const location = useLocation();
  const { session, loading } = useSession();
  const authPage =
    location.pathname === "/register" || location.pathname === "/login";
  if (loading)
    return (
      <main className="page" role="status">
        Checking your session…
      </main>
    );
  if (!session) {
    if (!authPage)
      return (
        <Navigate
          replace
          to="/login"
          state={{ from: location.pathname + location.search }}
        />
      );
    return (
      <AuthPage
        key={location.pathname}
        registerMode={location.pathname === "/register"}
      />
    );
  }
  if (authPage) {
    const from = location.state?.from;
    const safe = typeof from === "string" && /^\/(?![\/\\])/.test(from);
    return <Navigate replace to={safe ? from : "/"} />;
  }
  return <PrivateApp key={session.user.id} />;
}
function PrivateApp() {
  const { cart, count, error, retry, approve } = useCart();
  const location = useLocation();
  const [drawer, setDrawer] = useState(false);
  useEffect(() => {
    setDrawer(false);
  }, [location.pathname, location.search]);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [location.pathname]);
  return (
    <CartContext.Provider value={cart}>
      <Header onCart={() => setDrawer(true)} quantity={count || undefined} />
      {error && (
        <div
          role="alert"
          className="flex justify-center items-center gap-3 my-4"
        >
          Cart unavailable.{" "}
          <button className="pill" onClick={() => retry()}>
            Retry loading cart
          </button>
        </div>
      )}
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/genie" element={<Navigate replace to="/" />} />
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/preferences" element={<PreferencesPage />} />
        <Route path="/onboarding" element={<PreferencesPage onboarding />} />
        <Route path="/addresses" element={<AddressesPage />} />
        <Route
          path="/cart"
          element={<CartPage cart={cart} approve={approve} />}
        />
        <Route path="/checkout" element={<CheckoutPage />} />
        <Route path="/orders" element={<OrdersPage />} />
        <Route path="/orders/:id" element={<OrderPage />} />
        <Route path="/orders/:id/success" element={<OrderPage success />} />
        <Route
          path="*"
          element={
            <Page title="Page not found">
              <Link className="action" to="/">
                Explore restaurants
              </Link>
            </Page>
          }
        />
      </Routes>
      <div hidden={drawer}>
        <GenieWidget />
      </div>
      {drawer && <CartDrawer cart={cart} onClose={() => setDrawer(false)} />}
    </CartContext.Provider>
  );
}
