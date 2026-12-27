import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowUp,
  ArrowUpRight,
  BadgeIndianRupee,
  Heart,
  History,
  MessageCircle,
  Minus,
  Plus,
  ReceiptText,
  ShoppingBag,
  SlidersHorizontal,
  Sparkles,
  Square,
  Trash2,
  X,
} from "lucide-react";
import { useGenie } from "../hooks/useGenie";
import { useSession } from "../hooks/Session";
import { GenieCart } from "./GenieCart";
import { GenieMessages } from "./GenieMessages";
import "../genie.css";

const suggestions = [
  [BadgeIndianRupee, "Meals under ₹300", "Find me food under ₹300"],
  [Heart, "My favourites", "Show my favourites"],
  [ShoppingBag, "Check my cart", "View cart"],
  [Sparkles, "Picks for now", "Suggest food right now"],
] as const;

function GenieMark() {
  return (
    <svg className="gn-mark" viewBox="0 0 120 100" aria-hidden="true">
      <circle cx="60" cy="50" r="47" fill="#fff0e4" />
      <g transform="rotate(-6 60 55)">
        <path d="M25 66a35 35 0 0 1 70 0Z" fill="#ef541d" />
        <path
          d="M35 52q5-10 14-12"
          stroke="#ffa27c"
          strokeWidth="5"
          strokeLinecap="round"
        />
        <circle cx="60" cy="26" r="6" fill="#ef541d" />
        <path d="M18 69h84l-8 9H26Z" fill="#bf380a" />
        <path
          d="M49 51v4m22-4v4m-15 2q4 5 8 0"
          stroke="white"
          strokeWidth="3.5"
          strokeLinecap="round"
          fill="none"
        />
      </g>
      <path
        fill="#f7a719"
        d="M94 6q1 14 13 15-12 1-13 14-2-13-14-14Q92 20 94 6ZM22 25q1 8 9 9-8 1-9 9-1-8-9-9 8-1 9-9Z"
      />
    </svg>
  );
}
export function GenieWidget() {
  // Mount once on first open so minimising preserves the draft and live stream.
  const [state, setState] = useState<"idle" | "open" | "minimized">("idle");
  const launcher = useRef<HTMLButtonElement>(null);
  const visible = state === "open";
  function minimize() {
    setState("minimized");
    requestAnimationFrame(() =>
      launcher.current?.focus({ preventScroll: true }),
    );
  }
  return (
    <>
      {!visible && (
        <button
          ref={launcher}
          className="gn-launch"
          onClick={() => setState("open")}
          aria-label="Ask Genie"
          aria-haspopup="dialog"
        >
          <Sparkles size={20} />
          <span>Ask Genie</span>
        </button>
      )}
      {state !== "idle" && <GenieChat visible={visible} minimize={minimize} />}
    </>
  );
}

function GenieChat({
  visible,
  minimize,
}: {
  visible: boolean;
  minimize: () => void;
}) {
  const { session } = useSession();
  const { id, chats, turns, busy, error, send, open, remove, stop } =
    useGenie();
  const [text, setText] = useState("");
  const [panel, setPanel] = useState<"history" | "cart" | null>(null);
  const feed = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const el = feed.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [turns, visible]);
  useEffect(() => {
    if (visible && !panel) input.current?.focus({ preventScroll: true });
  }, [visible, panel]);
  function close() {
    setPanel(null);
    minimize();
  }
  function submit(value: string) {
    if (busy || !value.trim()) return;
    setText("");
    setPanel(null);
    void send(value);
  }
  function select(next?: string) {
    setPanel(null);
    setText("");
    void open(next);
  }
  return (
    <div
      className="gn"
      role="dialog"
      aria-label="Twiggy Genie"
      hidden={!visible}
      data-panel={panel}
      onClick={(e) => {
        if (e.target instanceof Element && e.target.closest("a")) close();
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.stopPropagation();
          if (panel) setPanel(null);
          else close();
        }
      }}
    >
      <aside className="gn-history">
        <button className="gn-primary" disabled={busy} onClick={() => select()}>
          <Plus size={18} />
          New chat
        </button>
        <h3>Recent chats</h3>
        <div className="gn-list">
          {chats.isError ? (
            <button onClick={() => void chats.refetch()}>Retry history</button>
          ) : chats.isLoading ? (
            <p>Loading chats…</p>
          ) : !chats.data?.length ? (
            <p>Your conversations will appear here.</p>
          ) : (
            chats.data.map((chat) => (
              <div
                key={chat.id}
                className={chat.id === id ? "gn-selected" : ""}
              >
                <button disabled={busy} onClick={() => select(chat.id)}>
                  <MessageCircle size={15} />
                  <span>{chat.text}</span>
                </button>
                <button
                  disabled={busy}
                  aria-label="Delete conversation"
                  onClick={() => void remove(chat.id)}
                >
                  <Trash2 size={14} />
                </button>
              </div>
            ))
          )}
        </div>
        <Link to="/orders">
          <ReceiptText size={17} />
          My orders
        </Link>
        <Link to="/preferences">
          <SlidersHorizontal size={17} />
          Food preferences
        </Link>
      </aside>
      <section inert={!!panel} className="gn-chat" aria-label="Genie chat">
        <div className="gn-bar">
          <button aria-label="Chat history" onClick={() => setPanel("history")}>
            <History />
          </button>
          <h2>
            <Sparkles size={19} />
            Twiggy Genie
          </h2>
          <button aria-label="Show live cart" onClick={() => setPanel("cart")}>
            <ShoppingBag />
          </button>
          <button
            aria-label="New conversation"
            disabled={busy}
            onClick={() => select()}
          >
            <Plus />
          </button>
          <button aria-label="Minimize Genie" onClick={close}>
            <Minus />
          </button>
        </div>
        <div ref={feed} className="gn-feed" aria-live="polite">
          {turns.length === 0 ? (
            <div className="gn-welcome">
              <GenieMark />
              <h2>
                What are you craving
                {session?.user.name
                  ? ", " + session.user.name.split(" ")[0]
                  : ""}
                ?
              </h2>
              <p>
                Ask in English or Hinglish. Try “Abhi kya khaun?” for ideas in{" "}
                {session?.user.city}.
              </p>
              <div className="gn-prompts">
                {suggestions.map(([Icon, title, prompt]) => (
                  <button
                    key={title}
                    disabled={busy}
                    onClick={() => submit(prompt)}
                  >
                    <Icon size={19} />
                    {title}
                    <ArrowUpRight size={15} />
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <GenieMessages
              turns={turns}
              busy={busy}
              send={submit}
              retry={(v) => {
                setText(v);
                input.current?.focus();
              }}
            />
          )}
        </div>
        {error && <p role="alert">{error}</p>}
        <div className="gn-compose">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submit(text);
            }}
          >
            <textarea
              aria-label="Message Genie"
              readOnly={busy}
              rows={2}
              maxLength={4000}
              ref={input}
              value={text}
              placeholder={
                busy
                  ? "Waiting for Genie to finish…"
                  : "Ask Genie for a dish, a restaurant or your cart…"
              }
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  submit(text);
                }
              }}
            />
            {busy ? (
              <button type="button" onClick={stop} aria-label="Stop reply">
                <Square size={16} fill="currentColor" />
              </button>
            ) : (
              <button disabled={!text.trim()} aria-label="Send message">
                <ArrowUp />
              </button>
            )}
          </form>
          <p>You'll see a preview before any order is placed.</p>
        </div>
      </section>
      <GenieCart busy={busy} preview={() => submit("Preview order")} />
      {panel && (
        <button
          className="gn-close"
          onClick={() => setPanel(null)}
          aria-label="Close panel"
        >
          <X />
        </button>
      )}
    </div>
  );
}
