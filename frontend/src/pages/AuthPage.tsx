import { Link, useLocation, useNavigate } from "react-router-dom";
import { useSession } from "../hooks/Session";
import { Utensils } from "lucide-react";
import { registerAccount } from "../api/register";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import type { z } from "zod";
import { credentials, registration } from "../account";
import { Field, CityField, PasswordField } from "../components/Fields";

type Values = z.infer<typeof credentials>;
export function AuthPage({ registerMode = false }: { registerMode?: boolean }) {
  const navigate = useNavigate();
  const { state } = useLocation();
  const { signIn, connectionError } = useSession();
  const from = state?.from;
  const {
    register,
    handleSubmit,

    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    defaultValues: { email: state?.email ?? "" },
    resolver: zodResolver(registerMode ? registration : credentials),
  });
  async function submit(values: Values) {
    if (isSubmitting) return;
    try {
      if (registerMode) {
        const user = await registerAccount(registration.parse(values));
        navigate("/login", {
          replace: true,
          state: { from, email: user.email, created: true },
        });
      } else await signIn(values.email, values.password);
    } catch (error) {
      const message =
        error instanceof Error && error.constructor === Error
          ? error.message
          : "Cannot reach Twiggy. Please try again.";
      setError("root", { message });
    }
  }
  return (
    <main className="page auth-page">
      <div className="brand">
        <Utensils />
        twiggy
      </div>
      <h1>{registerMode ? "Create your account" : "Welcome back"}</h1>
      <div className="split auth">
        <form
          className="panel stack"
          noValidate
          onSubmit={handleSubmit(submit)}
        >
          <h2>{registerMode ? "Join Twiggy" : "Sign in to Twiggy"}</h2>
          {state?.created && !registerMode && (
            <p className="notice" role="status">
              Account created. Sign in to continue.
            </p>
          )}
          {connectionError && (
            <p className="hint">
              Couldn’t restore your session. Check the server connection.
            </p>
          )}
          {registerMode && (
            <Field label="Full name" error={errors.name?.message}>
              <input autoComplete="name" {...register("name")} />
            </Field>
          )}
          <Field label="Email" error={errors.email?.message}>
            <input type="email" autoComplete="email" {...register("email")} />
          </Field>
          <PasswordField
            create={registerMode}
            binding={register("password")}
            error={errors.password?.message}
          />
          {registerMode && (
            <>
              <PasswordField
                create
                label="Confirm password"
                binding={register("confirm")}
                error={errors.confirm?.message}
              />
              <CityField
                binding={register("city")}
                error={errors.city?.message}
              />
            </>
          )}
          {errors.root && <p role="alert">{errors.root.message}</p>}
          <button className="action" type="submit" disabled={isSubmitting}>
            {registerMode
              ? isSubmitting
                ? "Creating account…"
                : "Create account"
              : isSubmitting
                ? "Signing in…"
                : "Sign in"}
          </button>
          <p>
            {registerMode ? "Already a member?" : "New to Twiggy?"}{" "}
            <Link
              className="textlink"
              state={{ from }}
              to={registerMode ? "/login" : "/register"}
            >
              {registerMode ? "Sign in" : "Create account"}
            </Link>
          </p>
        </form>
        <aside className="photo-panel">
          <div>
            <h2>Food your way.</h2>
            <p>Choose a diet, list allergens and set a budget.</p>
          </div>
        </aside>
      </div>
    </main>
  );
}
