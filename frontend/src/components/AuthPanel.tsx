import { useState, type FormEvent } from "react";
import { login, signup } from "../api";
import {
  SUPPORTED_ALLERGENS,
  SUPPORTED_CITIES,
  type DietType,
} from "../types";

interface AuthPanelProps {
  onAuthenticated: (token: string) => void;
}

export function AuthPanel({ onAuthenticated }: AuthPanelProps) {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [city, setCity] = useState<string>("Bengaluru");
  const [defaultAddress, setDefaultAddress] = useState("");
  const [budget, setBudget] = useState<string>("500");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function toggleAllergen(code: string) {
    setAllergens((prev) =>
      prev.includes(code) ? prev.filter((item) => item !== code) : [...prev, code]
    );
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === "login") {
        const res = await login({ email, password });
        onAuthenticated(res.token);
      } else {
        const parsedBudget = budget.trim() ? Number(budget) : undefined;
        const res = await signup({
          email,
          password,
          full_name: fullName.trim() || undefined,
          diet,
          allergens,
          city,
          default_address: defaultAddress.trim() || undefined,
          budget:
            parsedBudget && Number.isFinite(parsedBudget) && parsedBudget > 0
              ? Math.round(parsedBudget)
              : undefined,
        });
        onAuthenticated(res.token);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-wrapper">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="brand-badge">Twiggy + Genie</span>
          <h1>AI Food Ordering</h1>
          <p>
            Sign in or create an account with your dietary preferences and
            allergen guardrails.
          </p>
        </div>

        <div className="auth-tabs" role="tablist">
          <button
            type="button"
            className={`tab-btn ${mode === "login" ? "active" : ""}`}
            onClick={() => {
              setMode("login");
              setError(null);
            }}
          >
            Login
          </button>
          <button
            type="button"
            className={`tab-btn ${mode === "signup" ? "active" : ""}`}
            onClick={() => {
              setMode("signup");
              setError(null);
            }}
          >
            Sign Up
          </button>
        </div>

        <form onSubmit={handleSubmit} className="auth-form">
          <label className="field">
            <span>Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
            />
          </label>

          <label className="field">
            <span>Password</span>
            <input
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimum 6 characters"
            />
          </label>

          {mode === "signup" && (
            <>
              <div className="field-row">
                <label className="field">
                  <span>Full Name</span>
                  <input
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Asha Rao"
                  />
                </label>

                <label className="field">
                  <span>City</span>
                  <select
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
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
                    onChange={(e) => setDiet(e.target.value as DietType)}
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
                    onChange={(e) => setBudget(e.target.value)}
                  />
                </label>
              </div>

              <label className="field">
                <span>Delivery Address</span>
                <input
                  type="text"
                  value={defaultAddress}
                  onChange={(e) => setDefaultAddress(e.target.value)}
                  placeholder="Street, neighborhood"
                />
              </label>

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
            </>
          )}

          {error && <div className="alert error">{error}</div>}

          <button type="submit" className="btn primary full" disabled={loading}>
            {loading
              ? "Please wait..."
              : mode === "login"
              ? "Login to Genie"
              : "Create Account"}
          </button>
        </form>
      </div>
    </div>
  );
}
