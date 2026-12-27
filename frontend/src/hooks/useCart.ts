import { createContext, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { editCart, getCart, type CartEdit } from "../api/cart";
import type { Cart } from "../components/CartDrawer";
import { useSession } from "./Session";

export const CartContext = createContext<Cart | undefined>(undefined);

export function useCart() {
  const { session } = useSession();
  const cache = useQueryClient();
  const locked = useRef(false);
  const queryKey = ["cart", session?.user.id];
  const query = useQuery({
    queryKey,
    enabled: !!session,
    gcTime: 0,
    retry: false,
    queryFn: ({ signal }) => getCart(session!, signal),
  });
  const mutation = useMutation({
    mutationFn: (edit: CartEdit) =>
      editCart(session!, edit, query.data!.version),
    retry: false,
    gcTime: 0,
    onSuccess: async (result) => {
      if (!result) return;
      await cache.cancelQueries({ queryKey });
      if (cache.getQueryState(queryKey)) cache.setQueryData(queryKey, result);
    },
    onError: async (error) => {
      window.alert(
        error.name === "Error"
          ? error.message
          : "Couldn't confirm that change. Check your cart before retrying.",
      );
      await cache.invalidateQueries({ queryKey });
    },
    onSettled: () => {
      locked.current = false;
    },
  });
  function submit(edit: CartEdit) {
    if (locked.current || !query.data || query.isError) return;
    locked.current = true;
    mutation.mutate(edit);
  }
  const data = query.data;
  const quantities = Object.fromEntries(
    (data?.items ?? []).map((item) => [item.id, item.quantity]),
  );
  const cart: Cart | undefined =
    data && !query.isError
      ? {
          ...data,
          quantities,
          busy: mutation.isPending,
          eta: data.eta_minutes,
          clear: () => submit({ action: "clear" }),
          adjust: (dish, delta) => {
            const current = quantities[dish.id] ?? 0;
            const quantity = current + delta;
            if (quantity <= 0) submit({ action: "remove", id: dish.id });
            else
              submit({
                action: current ? "update" : "add",
                id: dish.id,
                quantity,
              });
          },
        }
      : undefined;
  return {
    cart,
    error: query.isError,
    retry: query.refetch,
    count: data?.items.reduce((count, item) => count + item.quantity, 0),
    approve: () => {
      const item = data?.items[0];
      if (item)
        submit({ action: "update", id: item.id, quantity: item.quantity });
    },
  };
}
