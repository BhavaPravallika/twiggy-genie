import { useState, type FormEvent } from "react";
import { updateProfile } from "../api";
import {
  SUPPORTED_ALLERGENS,
  SUPPORTED_CITIES,
  type DietType,
  type UserProfile,
} from "../types";
import { IconClose, IconShield } from "./Icons";

interface ProfileModalProps {
  token: string;
  profile: UserProfile;
  inline?: boolean;
  onUpdated: (profile: UserProfile) => void;
  onClose?: () => void;
}

export function ProfileModal({
  token,
  profile,
  inline = false,
  onUpdated,
  onClose,
}: ProfileModalProps) {
  const [fullName, setFullName] = useState(profile.full_name ?? "");
  const [diet, setDiet] = useState<DietType>(profile.diet);
  const [allergens, setAllergens] = useState<string[]>(profile.allergens);
  const [city, setCity] = useState(profile.city ?? "Bengaluru");
  const [defaultAddress, setDefaultAddress] = useState(
    profile.default_address ?? ""
  );
  const [budget, setBudget] = useState(
    profile.budget ? String(profile.budget) : ""
  );
  const [lat, setLat] = useState(
    profile.address_lat != null ? String(profile.address_lat) : ""
  );
  const [lng, setLng] = useState(
    profile.address_lng != null ? String(profile.address_lng) : ""
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState(false);

  function toggleAllergen(code: string) {
    setSavedNotice(false);
    setAllergens((prev) =>
      prev.includes(code) ? prev.filter((item) => item !== code) : [...prev, code]
    );
  }

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSavedNotice(false);
    try {
      const updated = await updateProfile(token, {
        full_name: fullName.trim() || undefined,
        diet,
        allergens,
        city,
        default_address: defaultAddress.trim() || undefined,
        budget: budget.trim() ? Math.round(Number(budget)) : undefined,
        address_lat: lat.trim() ? Number(lat) : undefined,
        address_lng: lng.trim() ? Number(lng) : undefined,
      });
      onUpdated(updated);
      setSavedNotice(true);
      if (!inline && onClose) {
        onClose();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile.");
    } finally {
      setSaving(false);
    }
  }

  const cardContent = (
    <div className={inline ? "profile-page-card" : "modal-card"}>
      <div className="modal-header">
        <div>
          <span className="eyebrow-coral">
            <IconShield size={13} /> Guardrails & Delivery
          </span>
          <h2>Profile Settings</h2>
          <span className="muted">{profile.email}</span>
        </div>
        {!inline && onClose && (
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close profile"
          >
            <IconClose size={18} />
          </button>
        )}
      </div>

      <form onSubmit={handleSave} className="auth-form">
        <div className="field-row">
          <label className="field">
            <span>Full Name</span>
            <input
              type="text"
              value={fullName}
              onChange={(e) => {
                setFullName(e.target.value);
                setSavedNotice(false);
              }}
            />
          </label>
          <label className="field">
            <span>City</span>
            <select
              value={city}
              onChange={(e) => {
                setCity(e.target.value);
                setSavedNotice(false);
              }}
            >
              {SUPPORTED_CITIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="field-row">
          <label className="field">
            <span>Diet Preference</span>
            <select
              value={diet}
              onChange={(e) => {
                setDiet(e.target.value as DietType);
                setSavedNotice(false);
              }}
            >
              <option value="veg">Veg</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="jain">Jain</option>
              <option value="nonveg">Non-Veg</option>
            </select>
          </label>
          <label className="field">
            <span>Default Budget (INR)</span>
            <input
              type="number"
              min={50}
              value={budget}
              onChange={(e) => {
                setBudget(e.target.value);
                setSavedNotice(false);
              }}
            />
          </label>
        </div>

        <label className="field">
          <span>Delivery Address</span>
          <input
            type="text"
            value={defaultAddress}
            onChange={(e) => {
              setDefaultAddress(e.target.value);
              setSavedNotice(false);
            }}
          />
        </label>

        <div className="field-row">
          <label className="field">
            <span>Latitude (optional)</span>
            <input
              type="number"
              step="any"
              value={lat}
              onChange={(e) => {
                setLat(e.target.value);
                setSavedNotice(false);
              }}
            />
          </label>
          <label className="field">
            <span>Longitude (optional)</span>
            <input
              type="number"
              step="any"
              value={lng}
              onChange={(e) => {
                setLng(e.target.value);
                setSavedNotice(false);
              }}
            />
          </label>
        </div>

        <div className="field">
          <span>Allergens to Exclude</span>
          <div className="chip-grid">
            {SUPPORTED_ALLERGENS.map((code) => (
              <button
                type="button"
                key={code}
                className={`chip ${
                  allergens.includes(code) ? "selected" : ""
                }`}
                onClick={() => toggleAllergen(code)}
              >
                {code.replace("_", " ")}
              </button>
            ))}
          </div>
        </div>

        {error && <div className="alert error">{error}</div>}
        {savedNotice && (
          <div className="alert success">Profile and guardrails saved.</div>
        )}

        <div className="modal-actions">
          {!inline && onClose && (
            <button type="button" className="btn ghost" onClick={onClose}>
              Cancel
            </button>
          )}
          <button type="submit" className="btn primary" disabled={saving}>
            {saving ? "Saving..." : "Save Profile"}
          </button>
        </div>
      </form>
    </div>
  );

  if (inline) {
    return <section className="profile-view">{cardContent}</section>;
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true">
      {cardContent}
    </div>
  );
}
