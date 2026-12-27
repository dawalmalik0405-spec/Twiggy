import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  ChevronDown,
  LogOut,
  UserRound,
  SlidersHorizontal,
} from "lucide-react";
import { useSession } from "../hooks/Session";
export function ProfileMenu() {
  const { session, busy, signOut, logoutError } = useSession();
  const [open, toggle] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    function outside(e: Event) {
      if (!box.current?.contains(e.target as Node)) toggle(false);
    }
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape") {
        toggle(false);
        trigger.current?.focus();
      }
    }
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  if (!session) return null;
  const { name, email } = session.user;
  return (
    <div className="profile-menu" ref={box}>
      <button
        ref={trigger}
        aria-label="Profile menu"
        aria-expanded={open}
        onClick={() => toggle(!open)}
      >
        <span>{Array.from(name)[0].toUpperCase()}</span>
        <ChevronDown size={16} />
      </button>
      {open && (
        <div className="account-popover">
          <b>{name}</b>
          <p>{email}</p>
          <Link onClick={() => toggle(false)} to="/profile">
            <UserRound />
            My account
          </Link>
          <Link onClick={() => toggle(false)} to="/preferences">
            <SlidersHorizontal />
            Food preferences
          </Link>
          <button disabled={busy} onClick={signOut}>
            <LogOut />
            {busy ? "Logging out…" : "Log out"}
          </button>
          {logoutError && <p role="alert">{logoutError}</p>}
        </div>
      )}
    </div>
  );
}
