import Link from "next/link";

export default function WelcomePage() {
  return (
    <main className="welcome-page">
      <header className="welcome-header">
        <Link className="brand" href="/" aria-label="SSR Readiness home">
          <span className="brand-mark" aria-hidden="true">✓</span>
          <span className="brand-name">
            <strong>SSR Readiness</strong>
            <span>Institution workspace</span>
          </span>
        </Link>
        <Link className="welcome-login-link" href="/login">Log in</Link>
      </header>

      <section className="welcome-content">
        <div className="welcome-copy">
          <p className="eyebrow">SELF STUDY REPORT · PRE-SUBMISSION REVIEW</p>
          <h1>
            Prepare your SSR
            <br />
            with <span>greater clarity.</span>
          </h1>
          <p className="welcome-description">
            Review section coverage, check evidence references, and find practical
            next steps before your institution submits its report.
          </p>
          <div className="welcome-actions">
            <Link className="welcome-primary-button" href="/login">
              Get started <span aria-hidden="true">→</span>
            </Link>
            <Link className="welcome-secondary-button" href="/signup">
              Create an account
            </Link>
          </div>
          <p className="welcome-disclaimer">
            A practical readiness aid—not an official accreditation evaluation.
          </p>
        </div>

        <div className="welcome-preview" aria-label="Readiness workspace preview">
          <div className="preview-topbar">
            <span className="preview-mark" aria-hidden="true">✓</span>
            <span>SSR Readiness</span>
            <span className="preview-status"><span aria-hidden="true" /> Workspace</span>
          </div>
          <div className="preview-content">
            <p className="eyebrow">EXAMPLE REVIEW PREVIEW</p>
            <div className="preview-score-row">
              <div>
                <strong>Report review</strong>
                <span>Section coverage and next steps</span>
              </div>
              <span className="preview-score">72<small>/100</small></span>
            </div>
            <div className="preview-progress"><span /></div>
            <div className="preview-items">
              <div><span className="preview-item-icon">✓</span><span>Criterion sections</span><strong>Reviewed</strong></div>
              <div><span className="preview-item-icon">↗</span><span>Evidence references</span><strong>Check</strong></div>
              <div><span className="preview-item-icon">→</span><span>Priority actions</span><strong>Ready</strong></div>
            </div>
          </div>
        </div>
      </section>

      <footer className="welcome-footer">
        <span>SSR Readiness</span>
        <span>Clearer reviews. More focused next steps.</span>
      </footer>
    </main>
  );
}
