import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { LocateFixed, MapPin } from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Page, Unavailable } from "../components/Page";
import { Field, CityField } from "../components/Fields";
import { address, cities } from "../account";
import { useAddresses, useAddressChange } from "../hooks/useAddresses";

export function AddressesPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const checkoutCity = cities.find(
    (city) => city === location.state?.checkoutCity,
  );
  const book = useAddresses();
  const change = useAddressChange();
  const [locating, setLocating] = useState(false);
  const busy = change.isPending || locating;
  const {
    register,
    handleSubmit,
    setValue,
    reset,
    trigger,
    formState: { errors, isValid },
  } = useForm({
    resolver: zodResolver(address),
    mode: "onChange",
    defaultValues: {
      label: "",
      house: "",
      line: "",
      locality: "",
      city: checkoutCity ?? "",
      postal: "",
      lat: "",
      lng: "",
      isDefault: false,
    },
  });
  const [message, report] = useState("");
  const [editing, edit] = useState<string>();
  const editingDefault = !!editing && editing === book.data?.default_address_id;
  function clearForm() {
    edit(undefined);
    reset();
    report("");
  }
  const save = handleSubmit((values) => {
    if (busy || !book.isSuccess) return;
    change.mutate(
      { action: "save", id: editing, values },
      {
        onSuccess: (saved) => {
          if (checkoutCity && values.city === checkoutCity) {
            const addressId =
              editing ??
              saved.addresses.find(
                (a) =>
                  !book.data?.addresses.some(
                    (previous) => previous.id === a.id,
                  ),
              )?.id;
            navigate("/checkout", { replace: true, state: { addressId } });
            return;
          }
          clearForm();
          report(editing ? "Address updated." : "Address saved.");
        },
      },
    );
  });
  function locate() {
    if (!navigator.geolocation)
      return report("Location is unavailable. Enter coordinates manually.");
    setLocating(true);
    report("Finding your location…");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLocating(false);
        setValue("lat", String(coords.latitude), { shouldValidate: true });
        setValue("lng", String(coords.longitude), { shouldValidate: true });
        report("Coordinates filled. Please check your address.");
      },
      () => {
        setLocating(false);
        report("Could not use your location. Enter coordinates manually.");
      },
      { timeout: 10000 },
    );
  }
  return (
    <Page
      title="Delivery addresses"
      back={checkoutCity ? "/checkout" : "/profile"}
      label={checkoutCity ? "Checkout" : "Account"}
    >
      <div className="split">
        <form className="panel stack" noValidate onSubmit={save}>
          <fieldset disabled={busy} style={{ display: "contents" }}>
            <h2>{editing ? "Edit address" : "Add an address"}</h2>
            {checkoutCity && (
              <p>Save an address in {checkoutCity} to return to checkout.</p>
            )}
            <div className="pair">
              <Field label="Address label" error={errors.label?.message}>
                <input {...register("label")} />
              </Field>
              <Field label="Flat or house number" error={errors.house?.message}>
                <input {...register("house")} />
              </Field>
            </div>
            <Field label="Street and building" error={errors.line?.message}>
              <input autoComplete="address-line1" {...register("line")} />
            </Field>
            <Field label="Locality" error={errors.locality?.message}>
              <input {...register("locality")} />
            </Field>
            <div className="pair">
              <CityField
                binding={register("city", {
                  onChange: () => {
                    setValue("lat", "");
                    setValue("lng", "");
                    report("");
                  },
                })}
                error={errors.city?.message}
              />
              <Field label="PIN code" error={errors.postal?.message}>
                <input
                  inputMode="numeric"
                  autoComplete="postal-code"
                  {...register("postal")}
                />
              </Field>
            </div>
            <button className="textlink" type="button" onClick={locate}>
              <LocateFixed size={18} />
              Use my location
            </button>
            {message && <p role="status">{message}</p>}
            <div className="pair">
              <Field label="Latitude (optional)" error={errors.lat?.message}>
                <input type="number" step="any" {...register("lat")} />
              </Field>
              <Field label="Longitude (optional)" error={errors.lng?.message}>
                <input type="number" step="any" {...register("lng")} />
              </Field>
            </div>
            {editingDefault ? (
              <p>This is your default address.</p>
            ) : (
              <label className="check">
                <input type="checkbox" {...register("isDefault")} />
                Make this my default address
              </label>
            )}
            {change.isError && change.variables.action === "save" && (
              <p role="alert">{change.error.message}</p>
            )}
            <div className="actions">
              <button type="button" onClick={() => trigger()}>
                Check details
              </button>
              <button
                type="submit"
                className="primary"
                disabled={!book.isSuccess || !isValid || busy}
              >
                {change.isPending && change.variables.action === "save"
                  ? "Saving…"
                  : editing
                    ? "Save changes"
                    : "Save address"}
              </button>
            </div>
            {editing && (
              <button
                type="button"
                onClick={() => {
                  change.reset();
                  clearForm();
                }}
              >
                Cancel edit
              </button>
            )}
          </fieldset>
        </form>
        <aside className="panel stack">
          <MapPin className="current" />
          <h2>Saved addresses</h2>
          {change.isError && change.variables.action !== "save" && (
            <p role="alert">{change.error.message}</p>
          )}
          {book.isPending ? (
            <p role="status">Loading saved addresses…</p>
          ) : book.isError ? (
            <>
              <Unavailable>Could not load saved addresses.</Unavailable>
              <button onClick={() => book.refetch()} disabled={book.isFetching}>
                Try again
              </button>
            </>
          ) : !book.data.addresses.length ? (
            <p>No saved addresses.</p>
          ) : (
            book.data.addresses.map((a) => (
              <section className="stack" key={a.id}>
                <h3>
                  {a.label}{" "}
                  {a.id === book.data.default_address_id && "· Default"}
                </h3>
                <p>
                  {a.house}, {a.line}, {a.locality}, {a.city} {a.postal}
                </p>
                <div className="actions">
                  <button
                    disabled={busy || !!editing}
                    onClick={() => {
                      report("");
                      change.reset();
                      reset(
                        {
                          ...a,
                          lat: String(a.lat ?? ""),
                          lng: String(a.lng ?? ""),
                          isDefault: false,
                        },
                        { keepDefaultValues: true },
                      );
                      edit(a.id);
                      window.scrollTo(0, 0);
                    }}
                  >
                    Edit
                  </button>
                  {a.id !== book.data.default_address_id && (
                    <button
                      disabled={busy || !!editing}
                      onClick={() => {
                        report("");
                        change.mutate({ action: "default", id: a.id });
                      }}
                    >
                      Set default
                    </button>
                  )}
                  <button
                    disabled={busy || !!editing}
                    onClick={() => {
                      if (window.confirm("Delete this address?")) {
                        report("");
                        change.mutate({ action: "delete", id: a.id });
                      }
                    }}
                  >
                    Delete
                  </button>
                </div>
              </section>
            ))
          )}
          <Link className="textlink" to="/preferences">
            Food preferences →
          </Link>
        </aside>
      </div>
    </Page>
  );
}
