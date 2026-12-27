import { z } from "zod";
import { API_BASE_URL } from "../config";
import { stages } from "../orders";
import type { Session } from "./auth";

const status = z.enum([...stages, "CANCELLED"] as const);
const summary = z.object({
  restaurant: z.string(),
  address: z.string(),
  subtotal: z.number(),
  total: z.number(),
  eta_minutes: z.number(),
  warnings: z.array(z.string()),
  items: z.array(
    z
      .object({
        id: z.string(),
        name: z.string(),
        price: z.number(),
        quantity: z.number(),
        veg_type: z.string(),
        allergens: z.array(z.string()),
      })
      .transform((d) => ({ ...d, diet: d.veg_type })),
  ),
});
const preview = summary
  .extend({
    confirmation_id: z.string(),
    expires_at: z.string(),
    requires_second: z.boolean(),
    stage: z.enum(["review", "second"]),
  })
  .transform((p) => ({
    ...p,
    eta: p.eta_minutes,
    confirmationId: p.confirmation_id,
    expiresAt: p.expires_at,
    requiresSecond: p.requires_second,
  }));
const order = summary
  .extend({
    id: z.string(),
    created_at: z.string(),
    status,
    can_cancel: z.boolean(),
    history: z.array(z.object({ status, at: z.string() })),
  })
  .transform((o) => ({
    ...o,
    eta: o.eta_minutes,
    createdAt: o.created_at,
    canCancel: o.can_cancel,
  }));
const history = z.object({ orders: z.array(order), has_more: z.boolean() });
const failure = z.object({
  message: z.string(),
  code: z.string(),
  approval_token: z.string().optional(),
  proposed_total: z.number().optional(),
});

export class OrderError extends Error {}

async function send(
  session: Session,
  path: string,
  body?: object,
  signal?: AbortSignal,
) {
  const headers = new Headers({
    Authorization: "Bearer " + session.access_token,
  });
  if (body) headers.set("Content-Type", "application/json");
  const timeout = AbortSignal.timeout(30000);
  return fetch(API_BASE_URL + "/orders" + path, {
    method: body ? "POST" : "GET",
    headers,
    body: JSON.stringify(body),
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
  });
}

async function read(response: Response) {
  const data = await response.json();
  if (!response.ok) throw new OrderError(failure.parse(data).message);
  return data;
}

export async function previewOrder(
  session: Session,
  address_id: string,
  version: number,
) {
  return preview.parse(
    await read(await send(session, "/preview", { address_id, version })),
  );
}
export async function placeOrder(session: Session, confirmation_id: string) {
  const response = await send(session, "", { confirmation_id });
  const data = await read(response);
  return response.status === 202 ? preview.parse(data) : order.parse(data);
}
export async function getOrders(
  session: Session,
  page: number,
  section: string,
  signal: AbortSignal,
) {
  return history.parse(
    await read(
      await send(
        session,
        "?page=" + page + "&section=" + section.toLowerCase(),
        undefined,
        signal,
      ),
    ),
  );
}
export async function getOrder(
  session: Session,
  id: string,
  track: boolean,
  signal: AbortSignal,
) {
  const path = "/" + encodeURIComponent(id) + (track ? "/track" : "");
  return order.parse(await read(await send(session, path, undefined, signal)));
}
export async function cancelOrder(session: Session, id: string) {
  return order.parse(
    await read(
      await send(session, "/" + encodeURIComponent(id) + "/cancel", {}),
    ),
  );
}
export async function reorder(session: Session, id: string) {
  const path = "/" + encodeURIComponent(id) + "/reorder";
  const response = await send(session, path, {});
  if (response.ok) return true;
  const error = failure.parse(await response.json());
  if (
    !error.approval_token ||
    !["RESTAURANT_CONFLICT", "BUDGET_EXCEEDED"].includes(error.code)
  )
    throw new OrderError(error.message);
  if (
    !window.confirm(error.message + "\nProposed total ₹" + error.proposed_total)
  )
    return false;
  await read(
    await send(session, path, { approval_token: error.approval_token }),
  );
  return true;
}
