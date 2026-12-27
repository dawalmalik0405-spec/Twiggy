import {
  createContext,
  useContext,
  useEffect,
  useState,
  useRef,
  useCallback,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";
import { login, logout, restore, type Session } from "../api/auth";

type Auth = {
  session: Session | null;
  loading: boolean;
  busy: boolean;
  connectionError: boolean;
  logoutError: string;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  updateUser: (user: Session["user"]) => void;
};
const Context = createContext<Auth | null>(null);
export function useSession() {
  const auth = useContext(Context);
  if (!auth) throw new Error("SessionProvider is missing");
  return auth;
}
// Serialize changes to the shared cookie across tabs.
async function exclusive(work: () => Promise<void>) {
  if (navigator.locks) await navigator.locks.request("twiggy-session", work);
  else await work();
}
export function SessionProvider({ children }: { children: ReactNode }) {
  const cache = useQueryClient();
  const events = useRef<BroadcastChannel | null>(null);
  const [session, set] = useState<Session | null>(null);
  const [loading, start] = useState(true);
  const [busy, pending] = useState(false);
  const [connectionError, failed] = useState(false);
  const [logoutError, warn] = useState("");
  const apply = useCallback(
    (next: Session | null) => {
      if (!next) cache.clear();
      set(next);
      failed(false);
      warn("");
    },
    [cache],
  );
  const refresh = useCallback(async () => {
    try {
      await exclusive(async () => apply(await restore()));
    } catch {
      apply(null);
      failed(true);
    } finally {
      start(false);
    }
  }, [apply]);
  useEffect(() => {
    void refresh();
    const channel = new BroadcastChannel("twiggy-auth");
    events.current = channel;
    channel.onmessage = (e) => {
      if (e.data === "logout") apply(null);
      else if (e.data === "login") void refresh();
    };
    return () => channel.close();
  }, [apply, refresh]);
  useEffect(() => {
    if (!session) return;
    const wait = Math.max(
      1000,
      Date.parse(session.expires_at) - Date.now() - 30000,
    );
    const timer = setTimeout(() => void refresh(), wait);
    return () => clearTimeout(timer);
  }, [session, refresh]);
  function notify(event: string) {
    events.current?.postMessage(event);
  }
  async function signIn(email: string, password: string) {
    await exclusive(async () => {
      const next = await login(email, password);
      cache.clear();
      apply(next);
      notify("login");
    });
  }
  async function signOut() {
    pending(true);
    try {
      await exclusive(async () => {
        await logout();
        apply(null);
        notify("logout");
      });
    } catch {
      warn("Unable to log out. Check your connection and retry.");
    } finally {
      pending(false);
    }
  }
  return (
    <Context.Provider
      value={{
        session,
        loading,
        busy,
        connectionError,
        logoutError,
        signIn,
        signOut,
        updateUser: ({ id, name, email, city }) =>
          set((prev) =>
            prev?.user.id === id
              ? { ...prev, user: { id, name, email, city } }
              : prev,
          ),
      }}
    >
      {children}
    </Context.Provider>
  );
}
