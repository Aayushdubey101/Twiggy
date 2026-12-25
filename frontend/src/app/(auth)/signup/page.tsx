"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { apiRequest, setStoredToken } from "@/lib/api-client";
import { notifyAuthUpdated, notifyCartUpdated, setSelectedCity } from "@/lib/events";

interface AuthResponse {
  access_token: string;
  user_id: string;
}

export default function SignupPage() {
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [diet, setDiet] = useState("veg");
  const [city, setCity] = useState("Prayagraj");
  const [budgetRupees, setBudgetRupees] = useState("500");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const budgetPaise = Math.max(0, Math.round(Number(budgetRupees || "0") * 100));
      const data = await apiRequest<AuthResponse>("/api/v1/auth/signup", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName,
          email,
          password,
          diet,
          city,
          budget_paise: budgetPaise,
        }),
      });
      setStoredToken(data.access_token);
      setSelectedCity(city);
      notifyAuthUpdated();
      notifyCartUpdated();
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Signup failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-md py-8">
      <div
        className="rounded-2xl border p-6 shadow-sm"
        style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
      >
        <h1 className="text-2xl font-bold">Create your Twiggy account</h1>
        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label htmlFor="signup-name" className="mb-1 block text-sm font-medium">Full name</label>
            <input
              id="signup-name"
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
            />
          </div>
          <div>
            <label htmlFor="signup-email" className="mb-1 block text-sm font-medium">Email</label>
            <input
              id="signup-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
            />
          </div>
          <div>
            <label htmlFor="signup-password" className="mb-1 block text-sm font-medium">Password (min 8 chars)</label>
            <input
              id="signup-password"
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="signup-diet" className="mb-1 block text-sm font-medium">Diet</label>
              <select
                id="signup-diet"
                value={diet}
                onChange={(e) => setDiet(e.target.value)}
                className="w-full rounded-lg border px-3 py-2 text-sm"
                style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
              >
                <option value="veg">Veg</option>
                <option value="jain">Jain</option>
                <option value="eggetarian">Eggetarian</option>
                <option value="nonveg">Non-Veg</option>
              </select>
            </div>
            <div>
              <label htmlFor="signup-budget" className="mb-1 block text-sm font-medium">Budget (₹)</label>
              <input
                id="signup-budget"
                type="number"
                min={0}
                value={budgetRupees}
                onChange={(e) => setBudgetRupees(e.target.value)}
                className="w-full rounded-lg border px-3 py-2 text-sm tabular"
                style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
              />
            </div>
          </div>
          <div>
            <label htmlFor="signup-city" className="mb-1 block text-sm font-medium">City</label>
            <input
              id="signup-city"
              type="text"
              required
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              style={{ borderColor: "var(--border)", backgroundColor: "var(--bg)" }}
            />
          </div>

          {error ? (
            <div
              className="rounded-lg px-3 py-2 text-sm"
              style={{ backgroundColor: "var(--danger-soft)", color: "var(--danger)" }}
            >
              {error}
            </div>
          ) : null}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-lg px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-60"
            style={{ backgroundColor: "var(--brand)" }}
          >
            {loading ? "Creating account..." : "Sign up"}
          </button>
        </form>

        <p className="mt-4 text-center text-sm" style={{ color: "var(--text-muted)" }}>
          Already have an account?{" "}
          <Link href="/login" className="font-medium underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
