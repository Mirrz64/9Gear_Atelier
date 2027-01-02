"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AccountBar } from "@/components/AccountBar";
import { AuthGate } from "@/components/AuthGate";
import {
  ApiError,
  createStudio,
  CURRENCIES,
  deleteStudio,
  deleteLogo,
  fileUrl,
  getStudio,
  listStudios,
  studioName,
  saveStudio,
  UNITS,
  uploadLogo,
  type PriceItem,
  type Studio,
} from "@/lib/api";

export default function StudioPage() {
  return (
    <AuthGate>
      <StudioSettings />
    </AuthGate>
  );
}

function StudioSettings() {
  const [studio, setStudio] = useState<Studio | null>(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [all, setAll] = useState<Studio[]>([]);
  const [newName, setNewName] = useState("");

  useEffect(() => {
    listStudios()
      .then((r) => {
        setAll(r.studios);
        setStudio(r.studios[0]);
      })
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : "Settings could not be loaded."));
  }, []);

  if (!studio) {
    return (
      <div className="shell">
        <p className={error ? "notice" : "muted"}>{error ?? "Loading your studio…"}</p>
      </div>
    );
  }

  const set = <K extends keyof Studio>(key: K, value: Studio[K]) => setStudio({ ...studio, [key]: value });
  const setItem = (i: number, patch: Partial<PriceItem>) =>
    set("price_list", studio.price_list.map((p, j) => (j === i ? { ...p, ...patch } : p)));

  async function run(action: () => Promise<void>, fallback: string) {
    setError(null);
    setMessage(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : fallback);
    }
  }

  // Loaded fresh, so unsaved typing in one studio is never carried into another.
  const open = (id?: string) =>
    run(async () => {
      setStudio(await getStudio({ studio: id }));
      setAll((await listStudios()).studios);
    }, "That studio could not be opened.");

  const add = () =>
    run(async () => {
      const made = await createStudio(newName.trim(), studio.id);
      setNewName("");
      await open(made.id);
      setMessage("New studio made, starting with a copy of the settings. Give it its own logo.");
    }, "The studio could not be made.");

  const removeStudio = () =>
    run(async () => {
      if (!studio.id || !window.confirm(`Delete the studio "${studioName(studio)}"? This can't be undone.`)) return;
      await deleteStudio(studio.id);
      await open("default");
    }, "The studio could not be deleted.");

  async function save() {
    if (!studio) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      setStudio(await saveStudio(studio, { studio: studio.id }));
      setAll((await listStudios()).studios);
      setMessage("Saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Settings could not be saved.");
    } finally {
      setSaving(false);
    }
  }

  async function changeLogo(file: File | undefined) {
    if (!file) return;
    setError(null);
    try {
      const updated = await uploadLogo(file, studio!.id);
      setStudio({ ...studio!, has_logo: updated.has_logo, logo_url: updated.logo_url });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The logo could not be uploaded.");
    }
  }

  async function removeLogo() {
    const updated = await deleteLogo(studio!.id);
    setStudio({ ...studio!, has_logo: updated.has_logo, logo_url: updated.logo_url });
  }

  return (
    <div className="shell">
      <header className="masthead">
        <Link href="/design" className="wordmark">
          9Gear Atelier
        </Link>
        <p className="masthead__line">Studio settings</p>
        <AccountBar current="studio" />
      </header>

      <div className="project-bar">
        <label>
          Studio{" "}
          <select className="field__input project-bar__select" value={studio.id} onChange={(e) => open(e.target.value)}>
            {all.map((s) => (
              <option key={s.id} value={s.id}>
                {studioName(s)}
              </option>
            ))}
          </select>
        </label>
        <input
          className="field__input project-bar__select"
          placeholder="New studio name"
          aria-label="New studio name"
          value={newName}
          maxLength={60}
          onChange={(e) => setNewName(e.target.value)}
        />
        <button type="button" className="secondary" disabled={!newName.trim()} onClick={add}>
          Create studio
        </button>
        {studio.id !== "default" && (
          <button type="button" className="text-button" onClick={removeStudio}>
            Delete this studio
          </button>
        )}
        <span className="muted">Switching studios drops unsaved changes.</span>
      </div>

      <div className="studio">
        <section className="controls">
          <div className="group">
            <h2 className="group__title">Your business</h2>
            <p className="field__help">This appears on every proposal you send.</p>
            <div className="logo-row">
              {studio.logo_url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={fileUrl(studio.logo_url)} alt="Your logo" className="logo-row__img" />
              ) : (
                <span className="logo-row__empty">No logo</span>
              )}
              <input
                id="logo"
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="visually-hidden"
                onChange={(e) => {
                  changeLogo(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
              <label htmlFor="logo" className="fabric__button">
                {studio.logo_url ? "Change logo" : "Upload logo"}
              </label>
              {studio.logo_url && (
                <button type="button" className="text-button" onClick={removeLogo}>
                  Remove
                </button>
              )}
            </div>
            <Field label="Studio name (only you see this)" value={studio.label ?? ""} onChange={(v) => set("label", v)} />
            <Field label="Business name" value={studio.business_name} onChange={(v) => set("business_name", v)} />
            <Field label="Tagline" value={studio.tagline} onChange={(v) => set("tagline", v)} placeholder="Luxury event styling in Lagos" />
            <div className="field-pair">
              <Field label="Email" value={studio.email} onChange={(v) => set("email", v)} type="email" />
              <Field label="Phone" value={studio.phone} onChange={(v) => set("phone", v)} type="tel" />
              <Field label="Website" value={studio.website ?? ""} onChange={(v) => set("website", v)} />
              <Field label="Footer note (shown on proposals, reveal pages and mood boards)" value={studio.footer_note ?? ""} onChange={(v) => set("footer_note", v)} />
            </div>
            <div className="field">
              <label htmlFor="brand" className="field__label">
                Brand colour
              </label>
              <div className="brand-row">
                <input
                  id="brand"
                  type="color"
                  value={studio.brand_colour}
                  onChange={(e) => set("brand_colour", e.target.value.toUpperCase())}
                />
                <span className="custom__hex">{studio.brand_colour}</span>
              </div>
            </div>
          </div>

          <div className="group">
            <h2 className="group__title">Pricing</h2>
            <div className="field-pair">
              <div className="field">
                <label htmlFor="currency" className="field__label">
                  Currency
                </label>
                <select
                  id="currency"
                  className="field__input"
                  value={studio.currency}
                  onChange={(e) => set("currency", e.target.value)}
                >
                  {CURRENCIES.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </div>
              <NumberField label="Markup %" value={studio.markup_percent} onChange={(v) => set("markup_percent", v)} />
            </div>
            <div className="field-pair">
              <NumberField label="VAT %" value={studio.vat_percent} onChange={(v) => set("vat_percent", v)} />
              <NumberField label="Deposit %" value={studio.deposit_percent} onChange={(v) => set("deposit_percent", v)} />
            </div>
            <div className="field">
              <label htmlFor="terms" className="field__label">
                Terms shown on proposals
              </label>
              <textarea
                id="terms"
                className="field__input"
                rows={4}
                value={studio.terms}
                onChange={(e) => set("terms", e.target.value)}
              />
            </div>
          </div>
        </section>

        <section className="controls">
          <div className="group">
            <h2 className="group__title">Price list</h2>
            <p className="field__help">
              Your hire or supply prices. Quotes match decor items to these automatically, so &quot;Gold chiavari chair&quot;
              picks up your &quot;Chiavari chair&quot; price. Add a supplier to build a shopping list, and the decor list will use your item names. Each row takes your price, then what it costs you. Costs are private and are used to show your profit.
            </p>
            <div className="price-table" role="table" aria-label="Price list">
              {studio.price_list.map((item, i) => (
                <div key={i} className="price-row" role="row">
                  <input
                    className="field__input"
                    aria-label="Item"
                    value={item.name}
                    placeholder="Chiavari chair"
                    onChange={(e) => setItem(i, { name: e.target.value })}
                  />
                  <input
                    className="field__input"
                    aria-label="Supplier"
                    value={item.supplier ?? ""}
                    placeholder="Supplier (optional)"
                    onChange={(e) => setItem(i, { supplier: e.target.value })}
                  />
                  <select
                    className="field__input"
                    aria-label="Unit"
                    value={item.unit}
                    onChange={(e) => setItem(i, { unit: e.target.value })}
                  >
                    {UNITS.map((u) => (
                      <option key={u}>{u}</option>
                    ))}
                  </select>
                  <input
                    className="field__input"
                    aria-label="Price"
                    type="number"
                    min={0}
                    step="0.01"
                    value={item.price}
                    onChange={(e) => setItem(i, { price: Number(e.target.value) || 0 })}
                  />
                  <input
                    className="field__input"
                    aria-label="Your cost"
                    type="number"
                    min={0}
                    step="0.01"
                    placeholder="Your cost"
                    value={item.cost ?? ""}
                    onChange={(e) => setItem(i, { cost: e.target.value === "" ? null : Number(e.target.value) })}
                  />
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => set("price_list", studio.price_list.filter((_, j) => j !== i))}
                  >
                    Remove
                  </button>
                </div>
              ))}
            </div>
            <button
              type="button"
              className="custom__add"
              onClick={() => set("price_list", [...studio.price_list, { name: "", unit: "each", price: 0, supplier: "" }])}
            >
              Add item
            </button>
          </div>

          <div className="actions">
            {error && (
              <p className="notice" role="alert">
                {error}
              </p>
            )}
            {message && <p className="muted" role="status">{message}</p>}
            <button type="button" className="primary" disabled={saving} onClick={save}>
              {saving ? "Saving…" : "Save studio settings"}
            </button>
            <Link href="/design" className="text-button">
              Back to designing
            </Link>
          </div>
        </section>
      </div>
    </div>
  );
}

function Field(props: { label: string; value: string; onChange: (v: string) => void; type?: string; placeholder?: string }) {
  const id = props.label.toLowerCase().replace(/\W+/g, "-");
  return (
    <div className="field">
      <label htmlFor={id} className="field__label">
        {props.label}
      </label>
      <input
        id={id}
        className="field__input"
        type={props.type ?? "text"}
        value={props.value}
        placeholder={props.placeholder}
        onChange={(e) => props.onChange(e.target.value)}
      />
    </div>
  );
}

function NumberField(props: { label: string; value: number; onChange: (v: number) => void }) {
  const id = props.label.toLowerCase().replace(/\W+/g, "-");
  return (
    <div className="field">
      <label htmlFor={id} className="field__label">
        {props.label}
      </label>
      <input
        id={id}
        className="field__input"
        type="number"
        min={0}
        step="0.5"
        value={props.value}
        onChange={(e) => props.onChange(Number(e.target.value) || 0)}
      />
    </div>
  );
}
