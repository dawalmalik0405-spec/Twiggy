import { Heart, RefreshCw } from "lucide-react";
import { useFavourite } from "../hooks/useFavourites";

export function FavouriteButton({
  id,
  name,
  overlay = false,
}: {
  id: string;
  name: string;
  overlay?: boolean;
}) {
  const { saved, busy, failed, error, toggle } = useFavourite(id);
  const label = failed
    ? "Retry loading favourites"
    : saved
      ? "Remove " + name + " from favourites"
      : "Save " + name + " to favourites";
  return (
    <>
      <button
        type="button"
        className={overlay ? "heart" : "favourite-button"}
        title={label}
        aria-label={label}
        aria-pressed={saved}
        disabled={busy}
        onClick={toggle}
      >
        {failed ? (
          <RefreshCw size={19} />
        ) : (
          <Heart size={19} fill={saved ? "currentColor" : "none"} />
        )}
      </button>
      {error && (
        <small role="alert">
          Couldn’t confirm the change. Check your favourites.
        </small>
      )}
    </>
  );
}
