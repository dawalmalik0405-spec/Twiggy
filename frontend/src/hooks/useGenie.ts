import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  conversations,
  deleteChat,
  history,
  stream,
  type Turn,
} from "../api/genie";
import { useSession } from "./Session";

export function useGenie() {
  const session = useSession().session!;
  const cache = useQueryClient();
  const key = ["genie", session.user.id];
  const chats = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => conversations(session, signal),
    retry: false,
  });
  const [id, setId] = useState<string>();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const current = useRef<AbortController | null>(null);
  useEffect(() => () => current.current?.abort(), []);
  function refresh() {
    for (const name of ["cart", "orders", "order", "genie"])
      void cache.invalidateQueries({ queryKey: [name, session.user.id] });
  }
  function start() {
    if (current.current) return null;
    current.current = new AbortController();
    setBusy(true);
    setError("");
    return current.current;
  }
  function finish() {
    current.current = null;
    setBusy(false);
  }
  async function open(next?: string) {
    const control = start();
    if (!control) return;
    try {
      const rows = next ? await history(session, next, control.signal) : [];
      setId(next);
      setTurns(rows);
    } catch {
      setError("Couldn't open this chat. Try again.");
    } finally {
      finish();
    }
  }
  async function remove(chat: string) {
    if (
      current.current ||
      !window.confirm(
        "Delete this conversation? Your cart and orders will stay.",
      )
    )
      return;
    try {
      await deleteChat(session, chat);
      if (chat === id) void open();
      void chats.refetch();
    } catch {
      setError("Couldn't delete this conversation.");
    }
  }
  async function send(raw: string) {
    const message = raw.trim();
    if (!message) return;
    const control = start();
    if (!control) return;
    const previous = turns.at(-1);
    let turn: Turn = {
      id: crypto.randomUUID(),
      user: message,
      reply: "",
      tools: [],
    };
    const update = (patch: Partial<Turn>) => {
      turn = { ...turn, ...patch };
      setTurns([...turns, turn]);
    };
    update({});
    try {
      await stream(
        session,
        control.signal,
        (event) => {
          switch (event.type) {
            case "tool_start":
              update({
                tools: [...turn.tools, event.name],
                running: event.name,
              });
              break;
            case "tool_end":
              update({ running: undefined });
              break;
            case "cart":
              void cache.invalidateQueries({
                queryKey: ["cart", session.user.id],
              });
              break;
            case "approval":
              update({ approval: event.kind_name });
              break;
            case "order":
              update({ order: event.order });
              break;
            case "dishes":
              update({ dishes: event.dishes });
              break;
            case "delta":
              update({ reply: turn.reply + event.text });
              break;
            case "done":
              setId(event.chat_id);
              update({ reply: event.reply, id: event.turn_id || turn.id });
              break;
          }
        },
        {
          message,
          chat_id: id,
          reply_to: previous?.approval ? previous.id : undefined,
        },
      );
    } catch (err) {
      update({
        failed: true,
        approval: undefined,
        running: undefined,
        reply: control.signal.aborted
          ? "Stopped. Check your cart and orders before repeating a request."
          : err instanceof Error
            ? err.message
            : "Connection interrupted.",
      });
    } finally {
      finish();
      refresh();
    }
  }
  return {
    id,
    chats,
    turns,
    busy,
    error,
    send,
    open,
    remove,
    stop: () => current.current?.abort(),
  };
}
