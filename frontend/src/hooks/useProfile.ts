import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useSession } from "./Session";
import { getProfile, updateProfile, type Update } from "../api/profile";
export function useProfile() {
  const { session } = useSession();
  return useQuery({
    queryKey: ["profile", session?.user.id],
    queryFn: ({ signal }) => getProfile(session!, signal),
    enabled: !!session,
    retry: false,
    gcTime: 0,
  });
}
export function useSaveProfile() {
  const { session, updateUser } = useSession();
  const cache = useQueryClient();
  return useMutation({
    mutationFn: (change: Update) => updateProfile(session!, change),
    onSuccess: async (saved) => {
      const queryKey = ["profile", saved.id];
      await cache.cancelQueries({ queryKey });
      if (cache.getQueryState(queryKey)) cache.setQueryData(queryKey, saved);
      updateUser(saved);
      await cache.invalidateQueries({ queryKey: ["cart", saved.id] });
    },
  });
}
