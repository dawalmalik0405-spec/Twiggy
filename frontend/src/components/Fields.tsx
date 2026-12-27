import { useState, type ReactNode } from "react";
import { Eye, EyeOff } from "lucide-react";
import type { UseFormRegisterReturn } from "react-hook-form";
import { cities } from "../account";
export function Field({
  label,
  error,
  children,
}: {
  label: string;
  error?: string;
  children: ReactNode;
}) {
  return (
    <div className="field">
      <label>
        {label}
        {children}
      </label>
      {error && <small role="alert">{error}</small>}
    </div>
  );
}
export function CityField({
  binding,
  error,
}: {
  binding: UseFormRegisterReturn;
  error?: string;
}) {
  return (
    <Field label="City" error={error}>
      <select {...binding}>
        <option value="">Choose city</option>
        {cities.map((c) => (
          <option key={c}>{c}</option>
        ))}
      </select>
    </Field>
  );
}
export function PasswordField({
  binding,
  error,
  label = "Password",
  create = false,
}: {
  binding: UseFormRegisterReturn;
  error?: string;
  label?: string;
  create?: boolean;
}) {
  const [show, toggle] = useState(false);
  return (
    <div className="field">
      <label htmlFor={binding.name}>{label}</label>
      <div className="secret">
        <input
          id={binding.name}
          type={show ? "text" : "password"}
          autoComplete={create ? "new-password" : "current-password"}
          {...binding}
        />
        <button
          type="button"
          aria-label={(show ? "Hide " : "Show ") + label}
          onClick={() => toggle(!show)}
        >
          {show ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </div>
      {error && <small role="alert">{error}</small>}
    </div>
  );
}
export function DraftActions({
  label,
  valid,
}: {
  label: string;
  valid: boolean;
}) {
  return (
    <>
      <div className="actions">
        <button className="action secondary" type="submit">
          Check details
        </button>
        <button className="action" type="button" disabled>
          {label}
        </button>
      </div>
      <p className="hint" role="status">
        {valid
          ? "Details look valid. Nothing was sent or saved."
          : "Only local validation is available. Changes aren’t saved."}
      </p>
    </>
  );
}
