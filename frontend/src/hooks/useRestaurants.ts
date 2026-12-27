import { useQuery } from "@tanstack/react-query";
import type { z } from "zod";
import {
  getCatalogue,
  getRestaurants,
  restaurantParams,
  menuPage,
} from "../api/restaurants";
import { useSession } from "./Session";

export function useCatalogue<T>(path: string, schema: z.ZodType<T>) {
  const { session } = useSession();
  return useQuery({
    queryKey: ["catalogue", session?.user.id, path],
    queryFn: ({ signal }) => getCatalogue(session!, path, signal, schema),
    enabled: !!session,
    gcTime: 0,
    retry: false,
  });
}

export function useMenu(id: string, query: string) {
  const { session } = useSession();
  const path = "/restaurants/" + encodeURIComponent(id) + "/menu?" + query;
  return useQuery({
    queryKey: ["menu", session?.user.id, id, query],
    queryFn: ({ signal }) => getCatalogue(session!, path, signal, menuPage),
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[1] === session?.user.id &&
      previous?.restaurant.id === id
        ? previous
        : undefined,
    enabled: !!session,
    retry: false,
    gcTime: 0,
  });
}

export function useRestaurants(params: URLSearchParams, city: string) {
  const { session } = useSession();
  const query = restaurantParams(params, city);
  return useQuery({
    queryKey: ["restaurants", session?.user.id, query],
    queryFn: ({ signal }) => getRestaurants(session!, query, signal),
    enabled: !!session && !params.has("saved"),
    placeholderData: (previous) =>
      previous?.city === city ? previous : undefined,
    gcTime: 0,
    retry: false,
  });
}
