import { z } from "zod";
import { cities } from "../account";
import { API_BASE_URL } from "../config";
import type { Session } from "./auth";
import type { address } from "../account";

const savedAddress = z.object({
  id: z.string(),
  label: z.string(),
  house: z.string(),
  line: z.string(),
  locality: z.string(),
  city: z.enum(cities),
  postal: z.string(),
  lat: z.number().nullable(),
  lng: z.number().nullable(),
});

export const addressBook = z.object({
  addresses: z.array(savedAddress),
  default_address_id: z.string().nullable(),
});

export async function getAddresses(session: Session, signal: AbortSignal) {
  const response = await fetch(API_BASE_URL + "/addresses", {
    headers: { Authorization: "Bearer " + session.access_token },
    signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
  });
  if (!response.ok) throw new Error("Could not load saved addresses.");
  return addressBook.parse(await response.json());
}

export type AddressChange =
  | { action: "save"; id?: string; values: z.infer<typeof address> }
  | { action: "delete" | "default"; id: string };

export async function changeAddress(session: Session, change: AddressChange) {
  const path = change.id ? "/" + encodeURIComponent(change.id) : "";
  const headers = { Authorization: "Bearer " + session.access_token };
  const options: RequestInit = { headers, signal: AbortSignal.timeout(15000) };
  if (change.action === "save") {
    const { lat, lng, isDefault, ...fields } = change.values;
    options.method = change.id ? "PATCH" : "POST";
    options.headers = { ...headers, "Content-Type": "application/json" };
    options.body = JSON.stringify({
      ...fields,
      lat: lat ? Number(lat) : null,
      lng: lng ? Number(lng) : null,
      make_default: isDefault,
    });
  } else {
    options.method = change.action === "default" ? "PUT" : "DELETE";
  }
  const suffix = change.action === "default" ? "/default" : "";
  const response = await fetch(
    API_BASE_URL + "/addresses" + path + suffix,
    options,
  );
  if (response.status === 401) throw new Error("Please sign in again.");
  if (response.status === 404)
    throw new Error("This address is no longer available.");
  if (response.status === 409)
    throw new Error("Addresses changed. Review the latest list and try again.");
  if (response.status === 422)
    throw new Error("Check your address fields and coordinates.");
  if (!response.ok)
    throw new Error(
      "Could not confirm the change. Check saved addresses before retrying.",
    );
  return addressBook.parse(await response.json());
}
