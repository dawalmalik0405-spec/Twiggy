import { z } from "zod";
import { API_BASE_URL } from "../config";
import { cities, registration } from "../account";

export const created = z.object({
  id: z.string().min(1),
  name: z.string(),
  email: z.string(),
  city: z.enum(cities),
});
export async function registerAccount({
  name,
  email,
  password,
  city,
}: z.infer<typeof registration>) {
  const response = await fetch(API_BASE_URL + "/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, email, password, city }),
    signal: AbortSignal.timeout(20000),
  });
  if (response.status === 409)
    throw new Error("That email is already registered.");
  if (response.status === 422)
    throw new Error("Check your name, email, password and city.");
  if (response.status === 429)
    throw new Error("Too many attempts. Please wait a minute.");
  if (response.status !== 201)
    throw new Error("Could not verify registration. Please try again later.");
  return created.parse(await response.json());
}
