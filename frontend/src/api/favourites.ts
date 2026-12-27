import { z } from "zod";
import { dishDetails, restaurantInfo } from "./restaurants";
import { API_BASE_URL } from "../config";
import type { Session } from "./auth";

export const favouriteList = z.object({
  restaurants: z.array(restaurantInfo),
  dishes: z.array(dishDetails),
  unavailable_ids: z.array(z.string()),
});

const favouriteState = z.object({
  favourite_id: z.string(),
  saved: z.boolean(),
});

export async function setFavourite(
  session: Session,
  id: string,
  save: boolean,
) {
  const headers = new Headers({
    Authorization: "Bearer " + session.access_token,
  });
  if (save) headers.set("Content-Type", "application/json");
  const response = await fetch(
    API_BASE_URL + "/favourites" + (save ? "" : "/" + encodeURIComponent(id)),
    {
      method: save ? "POST" : "DELETE",
      headers,
      body: save ? JSON.stringify({ item_id: id }) : undefined,
      signal: AbortSignal.timeout(15000),
    },
  );
  if (!response.ok) throw new Error("Could not update favourites.");
  const state = favouriteState.parse(await response.json());
  if (state.favourite_id !== id || state.saved !== save)
    throw new Error("Unexpected favourite state.");
}
