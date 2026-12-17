"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function SignupPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function createAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (form.get("password") !== form.get("confirmPassword")) {
      setError("The passwords don’t match. Please check and try again.");
      return;
    }

    setError("");
    setBusy(true);
    try {
      const response = await fetch(`${API}/api/v1/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          full_name: form.get("name"),
          institution_name: form.get("institution"),
          email: form.get("email"),
          password: form.get("password"),
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Unable to create your account.");
      router.push("/workspace");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create your account.");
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
      <div className="auth-layout signup-layout">
        <aside className="auth-aside">
          <p className="eyebrow">A CLEARER WAY TO PREPARE</p>
          <h1>
            Give your next
            <br />
            review a <span>strong start.</span>
          </h1>
          <p className="auth-aside-copy">
            Create a workspace to bring your SSR, supporting evidence, and review priorities together.
          </p>
          <div className="auth-benefits">
            <div><span aria-hidden="true">01</span><p><strong>Upload your report</strong><small>Start with your SSR in PDF or DOCX format.</small></p></div>
            <div><span aria-hidden="true">02</span><p><strong>Review the findings</strong><small>See criterion coverage and evidence signals.</small></p></div>
            <div><span aria-hidden="true">03</span><p><strong>Focus on what is next</strong><small>Get practical, prioritized actions for your team.</small></p></div>
          </div>
          <p className="auth-aside-footnote">Your reports are processed in memory by this demo.</p>
        </aside>
        <section className="auth-card" aria-labelledby="signup-title">
          <p className="eyebrow">GET STARTED</p>
          <h2 id="signup-title">Create your account</h2>
          <p className="auth-description">Set up a workspace for your SSR reviews.</p>
          <form className="auth-form" onSubmit={createAccount}>
            <label>
              Full name
              <input type="text" name="name" autoComplete="name" placeholder="Your name" required />
            </label>
            <label>
              Institution email
              <input type="email" name="email" autoComplete="email" placeholder="you@institution.edu" required />
            </label>
            <label>
              Institution name
              <input type="text" name="institution" autoComplete="organization" maxLength={300} placeholder="Your institution name" required />
            </label>
            <label>
              Password
              <input type="password" name="password" autoComplete="new-password" minLength={8} placeholder="At least 8 characters" required />
            </label>
            <label>
              Confirm password
              <input type="password" name="confirmPassword" autoComplete="new-password" minLength={8} placeholder="Enter your password again" required />
            </label>
            {error && <p className="message message-error" role="alert">{error}</p>}
            <button className="welcome-primary-button auth-submit" type="submit" disabled={busy}>
              {busy ? "Creating account…" : "Create account"} {!busy && <span aria-hidden="true">→</span>}
            </button>
          </form>
          <p className="auth-switch">
            Already have an account? <Link href="/login">Log in</Link>
          </p>
          <p className="auth-prototype-note" role="note">
            Your password is stored as a one-way hash and is never returned to the browser.
          </p>
        </section>
      </div>
    </main>
  );
}
