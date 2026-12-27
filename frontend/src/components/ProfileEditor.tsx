import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { personal } from "../account";
import type { Profile } from "../api/profile";
import { Field, CityField } from "./Fields";
import { useSaveProfile } from "../hooks/useProfile";

export function ProfileEditor({
  profile,
  close,
}: {
  profile: Profile;
  close: (saved: boolean) => void;
}) {
  const save = useSaveProfile();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting, isDirty, dirtyFields },
  } = useForm({
    resolver: zodResolver(personal),
    defaultValues: {
      name: profile.name,
      email: profile.email,
      city: profile.city,
      phone: profile.phone ?? "",
    },
  });
  return (
    <form
      className="panel stack"
      noValidate
      onSubmit={handleSubmit(async (values) => {
        const changes = Object.fromEntries(
          Object.entries(values).filter(
            ([key]) => dirtyFields[key as keyof typeof values],
          ),
        );
        try {
          await save.mutateAsync({
            section: "personal",
            values: {
              ...changes,
              ...(dirtyFields.phone ? { phone: values.phone || null } : {}),
            },
          });
          close(true);
        } catch {
          /* Error shown below */
        }
      })}
    >
      <h2>Edit personal details</h2>
      <Field label="Full name" error={errors.name?.message}>
        <input autoComplete="name" {...register("name")} />
      </Field>
      <Field label="Email" error={errors.email?.message}>
        <input type="email" autoComplete="email" {...register("email")} />
      </Field>
      {dirtyFields.email && (
        <p className="hint">Use your new email the next time you sign in.</p>
      )}
      <Field label="Mobile number" error={errors.phone?.message}>
        <input type="tel" autoComplete="tel" {...register("phone")} />
      </Field>
      <CityField binding={register("city")} error={errors.city?.message} />
      {save.isError && <p role="alert">{save.error.message}</p>}
      <div className="actions">
        <button
          type="submit"
          disabled={!isDirty || isSubmitting}
          className="action"
        >
          {isSubmitting ? "Saving…" : "Save profile"}
        </button>
        <button
          type="button"
          disabled={isSubmitting}
          className="action secondary"
          onClick={() => close(false)}
        >
          Cancel
        </button>
      </div>
    </form>
  );
}
