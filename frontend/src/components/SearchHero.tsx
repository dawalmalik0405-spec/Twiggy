import { useState, useEffect } from "react";
import { Search, ArrowRight, X } from "lucide-react";
import type { Restaurant } from "../catalogue";
type Props = {
  selected?: Restaurant;
  q: string;
  onSearch: (q: string, replace?: boolean) => void;
  available: boolean;
};
export function SearchHero({ selected, q, onSearch, available }: Props) {
  const [input, setInput] = useState(q);
  useEffect(() => {
    setInput(q);
  }, [q]);
  useEffect(() => {
    if (input === q) return;
    const timer = setTimeout(() => onSearch(input, true), 280);
    return () => clearTimeout(timer);
  }, [input, q, onSearch]);
  return (
    <section className={selected ? "hero compact" : "hero"}>
      {selected ? (
        <>
          <h1>{selected.name}</h1>
          <p>
            {selected.cuisine} · {selected.rating} ★ ·{" "}
            {selected.is_open ? "Open" : "Closed"}
          </p>
        </>
      ) : (
        <h1>
          Good food,
          <br />
          just a <em>tap away.</em>
        </h1>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSearch(input);
          document
            .getElementById("results")
            ?.scrollIntoView({ block: "start" });
        }}
      >
        <Search />
        <input
          disabled={!available}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          aria-label="Search"
          placeholder={
            selected
              ? "Search this menu"
              : "Search for restaurants, dishes or cuisines"
          }
        />
        {input && (
          <button
            type="button"
            aria-label="Clear search"
            onClick={() => {
              setInput("");
              onSearch("");
            }}
          >
            <X />
          </button>
        )}
        <button
          disabled={!available}
          className="go"
          aria-label="Search catalogue"
        >
          <ArrowRight />
        </button>
      </form>
    </section>
  );
}
