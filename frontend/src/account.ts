import { z } from "zod";
export const cities = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Chennai",
  "Pune",
] as const;
export const diets = {
  veg: "Vegetarian",
  nonveg: "Non-vegetarian",
  jain: "Jain",
  eggetarian: "Eggetarian",
};
export const allergens = {
  peanut: "Peanut",
  tree_nut: "Tree nut",
  dairy: "Dairy",
  gluten: "Gluten",
  egg: "Egg",
  soy: "Soy",
  shellfish: "Shellfish",
};
const name = z.string().trim().min(2, "Enter your name").max(80);
const email = z.string().trim().pipe(z.email("Enter a valid email"));
const city = z
  .string()
  .refine((value) => cities.some((c) => c === value), "Select a city");
export const credentials = z.object({
  name: z.string().optional(),
  city: z.string().optional(),
  confirm: z.string().optional(),
  email,
  password: z.string().min(1, "Enter your password"),
});
export const registration = credentials
  .extend({
    name,
    city,
    password: z
      .string()
      .min(8, "Use at least 8 characters")
      .max(128)
      .refine((v) => !!v.trim(), "Password cannot be blank"),
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, {
    path: ["confirm"],
    message: "Passwords must match",
  });
export const personal = z.object({
  city,
  name,
  email,
  phone: z
    .string()
    .regex(/^(?:\+91)?\d{10}$|^$/, "Enter a 10-digit mobile number"),
});
export const preferences = z.object({
  diet: z.enum(Object.keys(diets), { error: "Choose a diet" }),
  allergens: z.array(z.enum(Object.keys(allergens))),
  budget: z.number({ error: "Enter a budget" }).int().positive(),
});
const required = z.string().trim().min(1, "Required").max(140);
export const address = z
  .object({
    label: required,
    house: required,
    line: required,
    locality: required,
    city,
    postal: z.string().regex(/^[1-9]\d{5}$/, "Enter a six-digit PIN code"),
    lat: z.string(),
    lng: z.string(),
    isDefault: z.boolean(),
  })
  .superRefine(({ lat, lng }, ctx) => {
    if (!lat && !lng) return;
    for (const [key, value, max] of [
      ["lat", lat, 90],
      ["lng", lng, 180],
    ] as const) {
      if (
        !value.trim() ||
        !Number.isFinite(Number(value)) ||
        Math.abs(Number(value)) > max
      )
        ctx.addIssue({
          code: "custom",
          path: [key],
          message: "Enter a coordinate from −" + max + " to " + max,
        });
    }
  });
