export type Summary = {
  restaurant: string;
  address: string;
  items: {
    id: string;
    name: string;
    quantity: number;
    price: number;
    diet: string;
    allergens: string[];
  }[];
  subtotal: number;
  total: number;
  eta: number;
};
export type Preview = Summary & {
  confirmationId: string;
  expiresAt: string;
  warnings: string[];
  stage: "review" | "second";
  requiresSecond: boolean;
};
export const stages = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
] as const;
export type Status = (typeof stages)[number] | "CANCELLED";
export type Order = Summary & {
  id: string;
  createdAt: string;
  status: Status;
  history: { status: Status; at: string }[];
  canCancel: boolean;
};
export const labels: Record<Status, string> = {
  PLACED: "Order placed",
  ACCEPTED: "Order accepted",
  PREPARING: "Preparing food",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};
export function time(value: string) {
  return new Date(value).toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    dateStyle: "medium",
    timeStyle: "short",
  });
}
export type Action = (id: string) => Promise<void>;
