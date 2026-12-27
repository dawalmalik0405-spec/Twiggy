import { z } from "zod";
import { API_BASE_URL } from "../config";
import { created } from "./register";

const responseSchema = z.object({
  access_token: z.string().min(1),
  expires_at: z.string().datetime({ offset: true }),
  user: created,
});
export type Session = z.infer<typeof responseSchema>;

async function send(path: string, body?: object) {
  return fetch(API_BASE_URL + "/auth/" + path, {
    method: "POST",
    credentials: "include",
    signal: AbortSignal.timeout(20000),
    headers: { "Content-Type": "application/json", "X-Twiggy": "web" },
    body: body ? JSON.stringify(body) : undefined,
  });
}
export async function login(email: string, password: string) {
  const r = await send("login", { email, password });
  if (r.status === 401) throw new Error("Incorrect email or password.");
  if (r.status === 429)
    throw new Error("Too many attempts. Please wait one minute.");
  if (!r.ok) throw new Error("Could not sign in. Please try again.");
  return responseSchema.parse(await r.json());
}
export async function restore() {
  const r = await send("refresh");
  if (r.status === 401) return null;
  if (!r.ok) throw new Error("Session unavailable");
  return responseSchema.parse(await r.json());
}
export async function logout() {
  const r = await send("logout");
  if (r.status !== 204) throw new Error("Logout failed");
}
export async function current(token: string) {
  const r = await fetch(API_BASE_URL + "/auth/me", {
    headers: { Authorization: "Bearer " + token },
    signal: AbortSignal.timeout(15000),
  });
  if (r.status === 401) return null;
  if (!r.ok) throw new Error("Profile unavailable");
  return created.parse(await r.json());
}
