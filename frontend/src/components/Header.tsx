import { Link, useLocation } from "react-router-dom";
import {
  Utensils,
  MapPin,
  Compass,
  Heart,
  ShoppingBag,
  UserRound,
  ReceiptText,
} from "lucide-react";
import { cities } from "../account";
import { ProfileMenu } from "./ProfileMenu";
import { useSession } from "../hooks/Session";
export function Header({
  onCart,
  quantity,
}: {
  onCart: () => void;
  quantity?: number;
}) {
  const { pathname, search } = useLocation();
  const accountCity = useSession().session?.user.city;
  const params = new URLSearchParams(search);
  const city = cities.find((c) => c === params.get("city")) ?? accountCity;
  const home = city ? "/?city=" + city : "/";
  const favs = pathname === "/" && params.has("saved");
  return (
    <header>
      <nav>
        <Link className="brand" to={home}>
          <Utensils />
          twiggy
        </Link>
        <Link className="location" to="/addresses">
          <MapPin size={18} />
          {city || "Location"}
        </Link>
        <div className="links">
          <Link
            className={pathname === "/" && !favs ? "current" : ""}
            to={home}
          >
            <Compass />
            Explore
          </Link>
          <Link
            className={favs ? "current" : ""}
            to={home + (city ? "&" : "?") + "saved=1"}
          >
            <Heart />
            Favourites
          </Link>
          <Link
            className={pathname.startsWith("/orders") ? "current" : ""}
            to="/orders"
          >
            <ReceiptText />
            Orders
          </Link>
          <Link
            className="mobile-account"
            data-active={
              [
                "/profile",
                "/login",
                "/register",
                "/preferences",
                "/addresses",
              ].includes(pathname)
                ? "current"
                : ""
            }
            to="/profile"
          >
            <UserRound />
            Account
          </Link>
        </div>
        <button className="bag" aria-label="Cart" onClick={onCart}>
          <ShoppingBag />
          <span>Cart</span>
          {quantity}
        </button>
        <ProfileMenu key={pathname + search} />
      </nav>
    </header>
  );
}
