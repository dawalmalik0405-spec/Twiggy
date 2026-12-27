import {
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { favouriteList, setFavourite } from "../api/favourites";
import { getCatalogue } from "../api/restaurants";
import { useSession } from "./Session";

function favouritesKey(userId?: string) {
  return ["favourites", userId] as const;
}

export function useFavourites() {
  const { session } = useSession();
  return useQuery({
    queryKey: favouritesKey(session?.user.id),
    queryFn: ({ signal }) =>
      getCatalogue(session!, "/favourites", signal, favouriteList),
    enabled: !!session,
    staleTime: 15000,
    gcTime: 0,
    retry: false,
  });
}

export function useFavourite(id: string) {
  const { session } = useSession();
  const cache = useQueryClient();
  const list = useFavourites();
  const queryKey = favouritesKey(session?.user.id);
  const mutationKey = [...queryKey, id];
  const busy = useIsMutating({ mutationKey }) > 0;
  const saved =
    !!list.data &&
    (list.data.restaurants.some((r) => r.id === id) ||
      list.data.dishes.some((d) => d.id === id) ||
      list.data.unavailable_ids.includes(id));
  const change = useMutation({
    mutationKey,
    mutationFn: (save: boolean) => setFavourite(session!, id, save),
    retry: false,
    onSettled: () => cache.invalidateQueries({ queryKey }),
  });
  return {
    saved,
    busy: busy || list.isPending,
    failed: list.isError,
    error: change.isError,
    toggle: () => {
      if (list.isError) {
        void list.refetch();
        return;
      }
      if (list.data && !cache.isMutating({ mutationKey }))
        change.mutate(!saved);
    },
  };
}
