import { useProfile } from "../hooks/useProfile";
import { ProfileDetails } from "../components/ProfileDetails";
import {
  MapPin,
  Heart,
  ReceiptText,
  SlidersHorizontal,
  LogOut,
} from "lucide-react";
import { Page, Row } from "../components/Page";

import { useSession } from "../hooks/Session";
export function ProfilePage() {
  const { session, signOut, busy, logoutError } = useSession();
  const query = useProfile();
  if (!session) return null;
  const user = query.data ?? session.user;
  return (
    <Page title="Your account">
      <div className="split">
        {query.isPending ? (
          <p className="panel" role="status">
            Loading your profile…
          </p>
        ) : query.isError ? (
          <section className="panel stack">
            <p role="alert">
              {query.error.message.startsWith("Please sign in")
                ? query.error.message
                : "Couldn’t load your profile. Try again."}
            </p>
            <button
              className="action secondary"
              onClick={() => query.refetch()}
              disabled={query.isFetching}
            >
              Retry
            </button>
          </section>
        ) : (
          <ProfileDetails profile={query.data} />
        )}
        <aside className="panel">
          <h3>{user.name}</h3>
          <p>
            {user.email} · {user.city}
          </p>
          <Row to="/preferences">
            <SlidersHorizontal />
            Food preferences
          </Row>
          <Row to="/addresses">
            <MapPin />
            Delivery addresses
          </Row>
          <Row to="/?saved=1">
            <Heart />
            Favourites
          </Row>
          <Row to="/orders">
            <ReceiptText />
            Order history
          </Row>
          <button className="row current" disabled={busy} onClick={signOut}>
            <LogOut />
            Log out
          </button>
          {logoutError && <p role="alert">{logoutError}</p>}
        </aside>
      </div>
    </Page>
  );
}
