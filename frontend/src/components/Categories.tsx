import { photos } from "../catalogue";
export function Categories({
  cuisines,
  cuisine,
  onSelect,
}: {
  cuisines: string[];
  cuisine: string | null;
  onSelect: (value: string | null) => void;
}) {
  return (
    <section>
      <h2>What are you craving?</h2>
      <div className="categories">
        {Object.entries(photos)
          .filter(([c]) => cuisines.includes(c))
          .map(([c, [id]]) => (
            <button
              key={c}
              aria-pressed={cuisine === c}
              onClick={() => onSelect(c === cuisine ? null : c)}
            >
              <img alt="" src={"/" + id + ".webp"} />
              {c}
            </button>
          ))}
      </div>
    </section>
  );
}
