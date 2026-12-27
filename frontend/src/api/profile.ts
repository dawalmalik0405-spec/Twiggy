import { z } from "zod";
import { API_BASE_URL } from "../config";
import { addressBook } from "./addresses";
import { created } from "./register";
import type { Session } from "./auth";

const profile = created.extend({
  phone: z.string().nullable(),
  diet: z.enum(["veg", "nonveg", "jain", "eggetarian"]).nullable(),
  allergens: z.array(z.string()),
  budget: z.number().int(),
  preferences_complete: z.boolean(),
  ...addressBook.shape,
  account_type: z.literal("customer"),
  created_at: z.iso.datetime({ offset: true }),
  updated_at: z.iso.datetime({ offset: true }),
});
export type Profile = z.infer<typeof profile>;

export async function getProfile(
  session: Session,
  signal: AbortSignal,
): Promise<Profile> {
  const response = await fetch(API_BASE_URL + "/profile", {
    headers: { Authorization: "Bearer " + session.access_token },
    signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
  });
  if (response.status === 401)
    throw new Error("Please sign in again to view your profile.");
  if (!response.ok) throw new Error("Could not load your profile.");
  const result = profile.parse(await response.json());
  if (result.id !== session.user.id)
    throw new Error("Unexpected profile owner");
  return result;
}
export type Update =
  | {
      section: "personal";
      values: {
        name?: string;
        email?: string;
        phone?: string | null;
        city?: string;
      };
    }
  | {
      section: "preferences";
      values: { diet: string; allergens: string[]; budget: number };
    };
export async function updateProfile(session: Session, update: Update) {
  const path =
    update.section === "preferences" ? "/profile/preferences" : "/profile";
  const response = await fetch(API_BASE_URL + path, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + session.access_token,
    },
    body: JSON.stringify(update.values),
    signal: AbortSignal.timeout(15000),
  });
  if (response.status === 409)
    throw new Error("That email is already registered.");
  if (response.status === 401) throw new Error("Please sign in again.");
  if (response.status === 422)
    throw new Error("Please check your details and try again.");
  if (!response.ok) throw new Error("Couldn’t save changes. Try again.");
  const saved = profile.parse(await response.json());
  if (saved.id !== session.user.id) throw new Error("Unexpected profile owner");
  return saved;
}
