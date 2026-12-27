import { useState } from "react";
import { ProfileEditor } from "./ProfileEditor";
import { Link } from "react-router-dom";
import { diets } from "../account";
import type { Profile } from "../api/profile";
import { Field } from "./Fields";

export function ProfileDetails({ profile }: { profile: Profile }) {
  const [editing, edit] = useState(false);
  const [saved, notify] = useState(false);
  const allergies = profile.allergens
    .map((a) => a.replaceAll("_", " "))
    .join(", ");
  return (
    <div className="stack">
      {editing ? (
        <ProfileEditor
          profile={profile}
          close={(ok) => {
            edit(false);
            notify(ok);
          }}
        />
      ) : (
        <section className="panel stack">
          <div className="between">
            <h2>Personal details</h2>
            <button
              className="pill"
              onClick={() => {
                edit(true);
                notify(false);
              }}
            >
              Edit profile
            </button>
          </div>
          {saved && <p role="status">Profile saved.</p>}
          <Field label="Full name">
            <input readOnly value={profile.name} />
          </Field>
          <Field label="Email">
            <input readOnly type="email" value={profile.email} />
          </Field>
          <Field label="Mobile number">
            <input
              readOnly
              value={profile.phone ?? ""}
              placeholder="Not provided"
            />
          </Field>
          <div className="between">
            <b>Preferred city</b>
            {profile.city}
          </div>
          <p>
            Member since{" "}
            {new Date(profile.created_at).toLocaleDateString("en-IN", {
              dateStyle: "medium",
              timeZone: "Asia/Kolkata",
            })}
          </p>
        </section>
      )}
      <section className="panel stack">
        <div className="between">
          <h2>Food preferences</h2>
          <Link className="textlink" to="/preferences">
            Edit preferences
          </Link>
        </div>
        <div className="between">
          <b>Diet</b>
          {profile.diet ? diets[profile.diet] : "Not set"}
        </div>
        <div className="between">
          <b>Allergens</b>
          {allergies ||
            (profile.preferences_complete ? "None selected" : "Not confirmed")}
        </div>
        <div className="between">
          <b>Budget per order</b>
          <span>₹{profile.budget.toLocaleString("en-IN")}</span>
        </div>
      </section>
      <section className="panel stack">
        <h2>Saved addresses</h2>
        {profile.addresses.length === 0 ? (
          <p>No saved addresses.</p>
        ) : (
          profile.addresses.map((a) => (
            <div key={a.id}>
              <b>
                {a.label}
                {a.id === profile.default_address_id ? " · Default" : ""}
              </b>
              <p>
                {a.house}, {a.line}, {a.locality}, {a.city} {a.postal}
              </p>
            </div>
          ))
        )}
      </section>
    </div>
  );
}
