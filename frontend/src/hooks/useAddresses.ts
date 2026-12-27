import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  changeAddress,
  getAddresses,
  type AddressChange,
} from "../api/addresses";
import { useSession } from "./Session";

export function useAddresses() {
  const { session } = useSession();
  return useQuery({
    queryKey: ["addresses", session?.user.id],
    queryFn: ({ signal }) => getAddresses(session!, signal),
    enabled: !!session,
    retry: false,
    gcTime: 0,
  });
}

export function useAddressChange() {
  const { session } = useSession();
  const cache = useQueryClient();
  const queryKey = ["addresses", session?.user.id];
  return useMutation({
    mutationFn: (change: AddressChange) => changeAddress(session!, change),
    retry: false,
    gcTime: 0,
    onSuccess: async (book) => {
      await cache.cancelQueries({ queryKey });
      if (cache.getQueryState(queryKey)) cache.setQueryData(queryKey, book);
    },
    onError: () => cache.invalidateQueries({ queryKey }),
    onSettled: async () => {
      await Promise.all(
        ["profile", "cart"].map((key) =>
          cache.invalidateQueries({ queryKey: [key, session?.user.id] }),
        ),
      );
    },
  });
}
