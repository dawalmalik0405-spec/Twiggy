import { z } from "zod";
import { API_BASE_URL } from "../config";
import type { Session } from "./auth";

const item = z
  .object({
    id: z.string(),
    restaurant_id: z.string(),
    restaurant_name: z.string().nullish(),
    name: z.string(),
    quantity: z.number().int(),
    price: z.number(),
    line_total: z.number(),
    prep_minutes: z.number(),
    rating: z.number(),
    veg_type: z.string(),
    jain_friendly: z.boolean(),
    spice_level: z.number(),
    allergens: z.array(z.string()),
    blocked_reason: z.string().nullable(),
  })
  .transform((row) => ({
    ...row,
    blockedReason: row.blocked_reason ?? undefined,
  }));

const cart = z.object({
  version: z.number().int(),
  restaurant: z
    .object({
      id: z.string(),
      name: z.string(),
      city: z.string(),
      cuisine: z.string(),
      is_open: z.boolean(),
      rating: z.number(),
      price_band: z.number(),
      distance_km: z.number(),
    })
    .nullable(),
  items: z.array(item),
  subtotal: z.number(),
  total: z.number(),
  budget: z.number(),
  remaining: z.number(),
  eta_minutes: z.number().nullable(),
  location_source: z.string().nullable(),
  warnings: z.array(z.string()),
  requires_second_confirmation: z.boolean(),
});

const warning = z.object({
  code: z.string(),
  message: z.string(),
  approval_token: z.string().optional(),
  proposed_total: z.number().optional(),
});
export type CartEdit =
  | { action: "add" | "update"; id: string; quantity: number }
  | { action: "remove"; id: string }
  | { action: "clear" };

export async function getCart(session: Session, signal: AbortSignal) {
  const response = await fetch(API_BASE_URL + "/cart", {
    headers: { Authorization: "Bearer " + session.access_token },
    signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
  });
  if (!response.ok) throw new Error("Could not load your cart.");
  return cart.parse(await response.json());
}

export async function editCart(
  session: Session,
  edit: CartEdit,
  version: number,
) {
  let approval: string | undefined;
  for (let attempt = 0; attempt < 2; attempt++) {
    const options: RequestInit = { signal: AbortSignal.timeout(15000) };
    const headers = new Headers({
      Authorization: "Bearer " + session.access_token,
    });
    let path = "/cart";
    if (edit.action !== "clear") path += "/items";
    if (edit.action !== "clear" && edit.action !== "add")
      path += "/" + encodeURIComponent(edit.id);
    if (edit.action === "clear" || edit.action === "remove") {
      options.method = "DELETE";
      path += "?version=" + version;
    } else {
      options.method = edit.action === "add" ? "POST" : "PATCH";
      headers.set("Content-Type", "application/json");
      options.body = JSON.stringify({
        dish_id: edit.action === "add" ? edit.id : undefined,
        quantity: edit.quantity,
        version,
        approval_token: approval,
      });
    }
    const response = await fetch(API_BASE_URL + path, { ...options, headers });
    const body = await response.json();
    if (response.ok) return cart.parse(body);
    const error = warning.parse(body);
    if (
      response.status !== 409 ||
      !error.approval_token ||
      approval ||
      !["RESTAURANT_CONFLICT", "BUDGET_EXCEEDED"].includes(error.code)
    ) {
      throw new Error(error.message);
    }
    if (
      !window.confirm(
        error.message + "\nProposed total ₹" + error.proposed_total,
      )
    )
      return null;
    approval = error.approval_token;
  }
  throw new Error("Please review your cart.");
}
