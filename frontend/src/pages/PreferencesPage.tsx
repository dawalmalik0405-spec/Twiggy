import { PreferencesForm } from "../components/PreferencesForm";
import { useProfile } from "../hooks/useProfile";
import { MapPin, ShieldCheck } from "lucide-react";
import { Page, Row } from "../components/Page";
export function PreferencesPage({
  onboarding = false,
}: {
  onboarding?: boolean;
}) {
  const query = useProfile();
  return (
    <Page
      title={onboarding ? "Make Twiggy yours" : "Food preferences"}
      back="/profile"
      label="Account"
    >
      <div className="split">
        {query.isPending ? (
          <p role="status">Loading preferences…</p>
        ) : query.isError ? (
          <section className="panel stack">
            <p role="alert">Couldn’t load preferences.</p>
            <button
              className="action secondary"
              disabled={query.isFetching}
              onClick={() => query.refetch()}
            >
              Retry
            </button>
          </section>
        ) : (
          <PreferencesForm profile={query.data} />
        )}
        <aside className="panel stack">
          <ShieldCheck className="current" size={30} />
          <h2>Before you order</h2>
          <p>
            Saved preferences will limit eligible dishes. The catalogue lists
            known allergens and cannot rule out cross-contact.
          </p>
          <p>Orders over your budget will require separate approval.</p>
          <Row to="/addresses">
            <MapPin />
            Delivery addresses
          </Row>
        </aside>
      </div>
    </Page>
  );
}
