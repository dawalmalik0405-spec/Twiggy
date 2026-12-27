import { useForm } from "react-hook-form";
import type { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { preferences, diets, allergens } from "../account";
import type { Profile } from "../api/profile";
import { useSaveProfile } from "../hooks/useProfile";
import { Field } from "./Fields";
export function PreferencesForm({ profile }: { profile: Profile }) {
  const initial = {
    diet: profile.diet ?? undefined,
    allergens: profile.allergens,
    budget: profile.budget,
  };
  const save = useSaveProfile();
  const {
    register,
    reset,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isSubmitting, isDirty },
  } = useForm<z.infer<typeof preferences>>({
    resolver: zodResolver(preferences),
    defaultValues: initial,
  });
  const budget = watch("budget");

  return (
    <form
      noValidate
      className="panel stack"
      onSubmit={handleSubmit(async (values) => {
        try {
          const result = await save.mutateAsync({
            section: "preferences",
            values,
          });
          reset({
            diet: result.diet ?? undefined,
            budget: result.budget,
            allergens: result.allergens,
          });
        } catch {
          /* Error shown below */
        }
      })}
    >
      <fieldset>
        <legend>Diet</legend>
        <div className="choices">
          {Object.entries(diets).map(([k, v]) => (
            <label key={k}>
              <input type="radio" value={k} {...register("diet")} />
              {v}
            </label>
          ))}
        </div>
        {errors.diet && <small role="alert">{errors.diet.message}</small>}
      </fieldset>
      <fieldset>
        <legend>Allergens to avoid</legend>
        <div className="choices">
          {Object.entries(allergens).map(([k, v]) => (
            <label key={k}>
              <input type="checkbox" value={k} {...register("allergens")} />
              {v}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>Budget per order</legend>
        <div className="actions">
          {[200, 300, 500, 1000].map((v) => (
            <button
              className="pill"
              type="button"
              key={v}
              aria-pressed={budget === v}
              onClick={() =>
                setValue("budget", v, {
                  shouldValidate: true,
                  shouldDirty: true,
                })
              }
            >
              ₹{v}
            </button>
          ))}
        </div>
        <Field label="Amount in rupees" error={errors.budget?.message}>
          <input
            type="number"
            min="1"
            inputMode="numeric"
            {...register("budget", { valueAsNumber: true })}
          />
        </Field>
      </fieldset>
      <p className="hint">
        Saving confirms your allergen selection. Leave all boxes unchecked only
        if you have no listed allergens to avoid.
      </p>
      {save.isError && <p role="alert">{save.error.message}</p>}
      {save.isSuccess && !isDirty && <p role="status">Preferences saved.</p>}
      <div className="actions">
        <button className="action" disabled={isSubmitting} type="submit">
          {isSubmitting ? "Saving…" : "Save preferences"}
        </button>
        <button
          className="action secondary"
          type="button"
          disabled={isSubmitting}
          onClick={() => {
            reset(initial);
            save.reset();
          }}
        >
          Cancel
        </button>
      </div>
    </form>
  );
}
