import { API_BASE_URL } from "../config";
import type { Session } from "./auth";

export type Conversation = { id: string; text: string; at: string };
export type Choice = {
  id: string;
  name: string;
  price: number;
  restaurant: string;
  restaurant_id: string;
  city: string;
  eta: number;
  diet: string;
};
export type Tracking = {
  id: string;
  restaurant: string;
  status: string;
  can_cancel: boolean;
  total: number;
  eta_minutes: number;
};
export type Turn = {
  id: string;
  user: string;
  reply: string;
  tools: string[];
  dishes?: Choice[];
  order?: Tracking;
  approval?: string;
  running?: string;
  failed?: boolean;
};
export type GenieEvent =
  | { type: "tool_start" | "tool_end"; name: string; ok?: boolean }
  | { type: "delta"; text: string }
  | { type: "order"; order: Tracking }
  | { type: "cart" }
  | { type: "dishes"; dishes: Choice[] }
  | { type: "approval"; kind_name: string }
  | { type: "error"; message: string }
  | { type: "done"; reply: string; turn_id: string; chat_id: string };

async function request(session: Session, path: string, init: RequestInit = {}) {
  const response = await fetch(API_BASE_URL + "/genie" + path, {
    ...init,
    headers: {
      Authorization: "Bearer " + session.access_token,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
    },
  });
  if (!response.ok)
    throw new Error(
      response.status === 401
        ? "Sign in again to continue."
        : response.status === 404
          ? "This conversation is no longer available."
          : "Genie couldn't connect. Please try again.",
    );
  return response;
}

export async function conversations(
  session: Session,
  signal: AbortSignal,
): Promise<Conversation[]> {
  return (await request(session, "/conversations", { signal })).json();
}
export async function history(
  session: Session,
  id: string,
  signal: AbortSignal,
): Promise<Turn[]> {
  return (
    await request(session, "/conversations/" + encodeURIComponent(id), {
      signal,
    })
  ).json();
}
export async function deleteChat(session: Session, id: string) {
  await request(session, "/conversations/" + encodeURIComponent(id), {
    method: "DELETE",
  });
}
export async function stream(
  session: Session,
  signal: AbortSignal,
  receive: (e: GenieEvent) => void,
  params: { message: string; chat_id?: string; reply_to?: string } | string,
) {
  const tracking = typeof params === "string";
  const response = await request(
    session,
    tracking ? "/orders/" + encodeURIComponent(params) + "/events" : "/chat",
    tracking
      ? { signal }
      : { signal, method: "POST", body: JSON.stringify(params) },
  );
  if (!response.body) throw new Error("No stream available.");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "",
    done = false;
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buffer += chunk.value;
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";
      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        const event: GenieEvent = JSON.parse(line.slice(6));
        if (event.type === "error") throw new Error(event.message);
        if (event.type === "done") done = true;
        receive(event);
      }
    }
    if (!tracking && !done)
      throw new Error(
        "Connection interrupted. Check your cart and orders before retrying.",
      );
  } finally {
    await reader.cancel().catch(() => {});
  }
}
