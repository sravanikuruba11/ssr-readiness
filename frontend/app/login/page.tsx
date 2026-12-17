"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function continueToWorkspace(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setBusy(true);
    const form = new FormData(event.currentTarget);

    try {
      const response = await fetch(`${API}/api/v1/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          email: form.get("email"),
          password: form.get("password"),
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Unable to log in. Please try again.");
      router.push("/workspace");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to log in. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <header className="auth-header">
        <Link className="brand" href="/" aria-label="SSR Readiness home">
          <span className="brand-mark" aria-hidden="true">✓</span>
          <span className="brand-name">
            <strong>SSR Readiness</strong>
            <span>Institution workspace</span>
          </span>
        </Link>
        <Link className="auth-header-link" href="/">Back to home</Link>
      </header>
      <div className="auth-layout">
        <aside className="auth-aside">
          <p className="eyebrow">YOUR SSR READINESS WORKSPACE</p>
          <h1>
            Good to have
            <br />
            you <span>back.</span>
          </h1>
          <p className="auth-aside-copy">
            Pick up your pre-submission review and keep your next steps in focus.
          </p>
          <div className="auth-benefits">
            <div><span aria-hidden="true">✓</span><p><strong>See section coverage</strong><small>Know what is present and what needs attention.</small></p></div>
            <div><span aria-hidden="true">↗</span><p><strong>Review evidence signals</strong><small>Find references to verify before submission.</small></p></div>
            <div><span aria-hidden="true">→</span><p><strong>Plan the next step</strong><small>Turn findings into a focused action list.</small></p></div>
          </div>
          <p className="auth-aside-footnote">A practical guide for your team—not an official accreditation score.</p>
        </aside>
        <section className="auth-card" aria-labelledby="login-title">
          <p className="eyebrow">WELCOME BACK</p>
          <h2 id="login-title">Log in to your workspace</h2>
          <p className="auth-description">Continue to your SSR readiness workspace.</p>
          <form className="auth-form" onSubmit={continueToWorkspace}>
            <label>
              Email address
              <input type="email" name="email" autoComplete="email" placeholder="you@institution.edu" required />
            </label>
            <label>
              Password
              <input type="password" name="password" autoComplete="current-password" minLength={8} placeholder="Enter your password" required />
            </label>
            {error && <p className="message message-error" role="alert">{error}</p>}
            <button className="welcome-primary-button auth-submit" type="submit" disabled={busy}>
              {busy ? "Logging in…" : "Log in"} {!busy && <span aria-hidden="true">→</span>}
            </button>
          </form>
          <p className="auth-switch">
            Don’t have an account? <Link href="/signup">Sign up</Link>
          </p>
          <p className="auth-prototype-note" role="note">
            Sign in with the email address and password you used to register.
          </p>
        </section>
      </div>
    </main>
  );
}
