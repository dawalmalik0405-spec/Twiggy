const images: [RegExp, number][] = [
  [/dosa/i, 0],
  [/chicken biryani/i, 1],
  [/paneer butter/i, 2],
  [/noodles/i, 3],
  [/pani puri/i, 4],
  [/gulab/i, 5],
  [/quinoa/i, 6],
  [/prawn/i, 7],
  [/idli/i, 8],
  [/pav bhaji/i, 9],
  [/brownie/i, 10],
  [/fish fry/i, 11],
  [/grilled chicken/i, 12],
  [/fried rice/i, 13],
  [/chilli paneer/i, 14],
  [/chole/i, 15],
];
export function DishPhoto({ name }: { name: string }) {
  const asset = images.find(([pattern]) => pattern.test(name));
  return asset ? (
    <img src={"/" + asset[1] + ".webp"} alt="" loading="lazy" />
  ) : null;
}
