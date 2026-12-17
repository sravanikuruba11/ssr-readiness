"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

type Criterion = {
  criterion: string;
  title: string;
  score: number;
  status: string;
  findings: string[];
  recommendations: string[];
};

type SectionReadiness = {
  section: string;
  detected: boolean;
  score: number;
  status: string;
  findings: string[];
};

type Result = {
  analysis_id: string;
  filename: string;
  overall_score: number;
  readiness_level: string;
  extracted_characters: number;
  detected_sections: string[];
  section_readiness: SectionReadiness[];
  criteria: Criterion[];
  critical_gaps: string[];
  weak_sections: string[];
  evidence_warnings: string[];
  consistency_warnings: string[];
  priority_actions: string[];
  summary: string;
  limitations: string[];
  analysis_method: string;
  analysis_version: string;
  profile_file: string | null;
  supporting_files: string[];
};

type AnalysisSummary = {
  analysis_id: string;
  filename: string;
  overall_score: number;
  readiness_level: string;
  created_at: string;
  institution_name: string;
};

type AnalysisPage = {
  items: AnalysisSummary[];
  total: number;
  limit: number;
  offset: number;
};

type SortOption = "newest" | "oldest" | "score_desc" | "score_asc";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const MAX_FILE_BYTES = 20 * 1024 * 1024;
const MAX_FILE_LABEL = "20 MB total";
const HISTORY_PAGE_SIZE = 20;

function formatFileSize(bytes: number) {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function ResultList({ items }: { items: string[] }) {
  if (!items.length) {
    return <p className="empty-note">Nothing flagged in this area.</p>;
  }

  return (
    <ul className="result-list">
      {items.map((item, index) => (
        <li key={`${item}-${index}`}>{item}</li>
      ))}
    </ul>
  );
}

function SectionHeading({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description?: string;
}) {
  return (
    <div className="section-heading">
      <p className="eyebrow">{eyebrow}</p>
      <h2>{title}</h2>
      {description && <p className="section-description">{description}</p>}
    </div>
  );
}

export default function Home() {
  const router = useRouter();
  const fileInput = useRef<HTMLInputElement>(null);
  const [institutionName, setInstitutionName] = useState("");
  const [accountName, setAccountName] = useState("");
  const [authChecking, setAuthChecking] = useState(true);
  const [authError, setAuthError] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [profileFile, setProfileFile] = useState<File | null>(null);
  const [supportingFiles, setSupportingFiles] = useState<File[]>([]);
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [lead, setLead] = useState({
    name: "",
    official_email: "",
    institution: "",
    designation: "",
    consent: false,
  });
  const [leadMessage, setLeadMessage] = useState("");
  const [leadError, setLeadError] = useState(false);
  const [activeTab, setActiveTab] = useState<"upload" | "history">("upload");
  const [historyPage, setHistoryPage] = useState<AnalysisPage | null>(null);
  const [historyOffset, setHistoryOffset] = useState(0);
  const [historySort, setHistorySort] = useState<SortOption>("newest");
  const [activeAnalysisId, setActiveAnalysisId] = useState<string | null>(null);
  // Profile editing state
  const [editingProfile, setEditingProfile] = useState(false);
  const [profileDraft, setProfileDraft] = useState({ full_name: "", institution_name: "" });
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileError, setProfileError] = useState("");
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");

  useEffect(() => {
    let active = true;

    async function verifySession() {
      try {
        const response = await fetch(`${API}/api/v1/auth/me`, {
          credentials: "include",
        });
        if (response.status === 401) {
          router.replace("/login");
          return;
        }
        if (!response.ok) throw new Error("Could not verify your login.");

        const account = await response.json();
        if (active) {
          setAccountName(account.full_name);
          setInstitutionName(account.institution_name);
          setLead((current) => ({
            ...current,
            name: account.full_name,
            official_email: account.email,
            institution: account.institution_name,
          }));
        }
      } catch {
        if (active) setAuthError("Could not connect to the account service. Check that the backend is running.");
      } finally {
        if (active) setAuthChecking(false);
      }
    }

    void verifySession();
    return () => {
      active = false;
    };
  }, [router]);

  async function logout() {
    setError("");
    try {
      const response = await fetch(`${API}/api/v1/auth/logout`, {
        method: "POST",
        credentials: "include",
      });
      if (!response.ok) throw new Error("Unable to log out. Please try again.");
      router.replace("/login");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to log out. Please try again.");
    }
  }

  function openProfileEditor() {
    setProfileDraft({ full_name: accountName, institution_name: institutionName });
    setProfileError("");
    setEditingProfile(true);
  }

  async function saveProfile(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = {
      full_name: profileDraft.full_name.trim(),
      institution_name: profileDraft.institution_name.trim(),
    };
    if (!trimmed.full_name || !trimmed.institution_name) {
      setProfileError("Both fields are required.");
      return;
    }
    setProfileSaving(true);
    setProfileError("");
    try {
      const response = await fetch(`${API}/api/v1/auth/profile`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify(trimmed),
      });
      const data = await response.json();
      if (response.status === 401) { router.replace("/login"); return; }
      if (!response.ok) throw new Error(data.detail || "Could not save your profile.");
      setAccountName(data.full_name);
      setInstitutionName(data.institution_name);
      setLead((current) => ({
        ...current,
        name: data.full_name,
        institution: data.institution_name,
      }));
      setEditingProfile(false);
    } catch (caught) {
      setProfileError(caught instanceof Error ? caught.message : "Could not save your profile.");
    } finally {
      setProfileSaving(false);
    }
  }

  async function fetchHistory(offset = historyOffset, sort = historySort) {
    setHistoryLoading(true);
    setHistoryError("");
    try {
      const params = new URLSearchParams({
        limit: String(HISTORY_PAGE_SIZE),
        offset: String(offset),
        sort,
      });
      const response = await fetch(`${API}/api/v1/analyses?${params}`, {
        credentials: "include",
      });
      if (response.status === 401) { router.replace("/login"); return; }
      if (!response.ok) throw new Error("Could not load analysis history.");
      setHistoryPage(await response.json());
      setHistoryOffset(offset);
      setHistorySort(sort);
    } catch (caught) {
      setHistoryError(caught instanceof Error ? caught.message : "Could not load history.");
    } finally {
      setHistoryLoading(false);
    }
  }

  async function loadHistoryResult(analysisId: string) {
    setError("");
    try {
      const response = await fetch(`${API}/api/v1/analyses/${analysisId}`, {
        credentials: "include",
      });
      if (response.status === 401) { router.replace("/login"); return; }
      if (!response.ok) throw new Error("Could not load this analysis.");
      setResult(await response.json());
      setActiveAnalysisId(analysisId);
      setActiveTab("upload");
      // Scroll to results after React re-renders
      setTimeout(() => {
        document.getElementById("results-title")?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 100);
    } catch (caught) {
      setHistoryError(caught instanceof Error ? caught.message : "Could not load analysis.");
    }
  }

  function validateUploadSet(
    mainFile: File | null,
    institutionFile: File | null,
    evidence: File[],
  ) {
    const selected = [mainFile, institutionFile, ...evidence].filter(
      (candidate): candidate is File => candidate !== null,
    );
    if (selected.some((candidate) => !/\.(pdf|docx)$/i.test(candidate.name))) {
      return "Choose PDF or DOCX documents only.";
    }
    if (selected.reduce((total, candidate) => total + candidate.size, 0) > MAX_FILE_BYTES) {
      return `The combined upload is larger than ${MAX_FILE_LABEL}. Choose smaller documents.`;
    }
    return "";
  }

  function selectFile(selected: File | undefined) {
    if (!selected) return;
    const validation = validateUploadSet(selected, profileFile, supportingFiles);
    if (validation) {
      setError(validation);
      return;
    }
    setError("");
    setFile(selected);
    setResult(null);
  }

  function selectProfileFile(selected: File | undefined) {
    if (!selected) return;
    const validation = validateUploadSet(file, selected, supportingFiles);
    if (validation) {
      setError(validation);
      return;
    }
    setError("");
    setProfileFile(selected);
    setResult(null);
  }

  function selectSupportingFiles(selected: File[]) {
    const validation = validateUploadSet(file, profileFile, selected);
    if (validation) {
      setError(validation);
      return;
    }
    setError("");
    setSupportingFiles(selected);
    setResult(null);
  }

  async function runAnalysis() {
    if (!file) return;
    setBusy(true);
    setError("");
    setResult(null);

    try {
      const form = new FormData();
      form.append("file", file);
      if (profileFile) form.append("profile_file", profileFile);
      supportingFiles.forEach((supportingFile) => form.append("evidence_files", supportingFile));
      const response = await fetch(`${API}/api/v1/analyze`, {
        method: "POST",
        credentials: "include",
        body: form,
      });
      const data = await response.json();
      if (response.status === 401) {
        router.replace("/login");
        return;
      }
      if (!response.ok) {
        throw new Error(data.detail || "The analysis could not be completed.");
      }
      setResult(data);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "Something went wrong while analyzing this document.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function downloadReport() {
    if (!result) return;
    setDownloading(true);
    setError("");

    try {
      const response = await fetch(`${API}/api/v1/report`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ result }),
      });
      if (response.status === 401) {
        router.replace("/login");
        return;
      }
      if (!response.ok) {
        throw new Error("The PDF report could not be generated. Please try again.");
      }

      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "ssr-readiness-report.pdf";
      link.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "The PDF report could not be downloaded.",
      );
    } finally {
      setDownloading(false);
    }
  }

  async function submitLead(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLeadMessage("");
    setLeadError(false);

    try {
      const response = await fetch(`${API}/api/v1/leads`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify(lead),
      });
      const data = await response.json();
      if (response.status === 401) {
        router.replace("/login");
        return;
      }
      if (!response.ok) throw new Error(data.detail || "Your details could not be submitted.");
      setLeadMessage("Thanks — your request has been received.");
      setLead({
        name: "",
        official_email: "",
        institution: "",
        designation: "",
        consent: false,
      });
    } catch (caught) {
      setLeadError(true);
      setLeadMessage(
        caught instanceof Error ? caught.message : "Your details could not be submitted.",
      );
    }
  }

  const scoreColor =
    result && result.overall_score >= 75
      ? "var(--green)"
      : result && result.overall_score >= 50
        ? "var(--amber)"
        : "var(--red)";

  if (authChecking) {
    return (
      <main className="auth-page">
        <p className="auth-description" role="status">Checking your sign-in…</p>
      </main>
    );
  }

  if (authError) {
    return (
      <main className="auth-page">
        <section className="auth-card" aria-labelledby="session-error-title">
          <p className="eyebrow">SSR READINESS</p>
          <h2 id="session-error-title">Workspace unavailable</h2>
          <p className="auth-description" role="alert">{authError}</p>
          <button className="welcome-primary-button auth-submit" onClick={() => window.location.reload()}>
            Try again
          </button>
        </section>
      </main>
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Workspace navigation">
        <a className="brand" href="#home" aria-label="SSR Readiness home">
          <span className="brand-mark" aria-hidden="true">✓</span>
          <span className="brand-name">
            <strong>SSR Readiness</strong>
            <span>Readiness workspace</span>
          </span>
        </a>
        <a className="sidebar-new-analysis" href="#upload-panel" onClick={() => setActiveTab("upload")}>
          <span aria-hidden="true">＋</span> New analysis
        </a>
        <p className="sidebar-label">WORKSPACE</p>
        <nav className="sidebar-nav">
          <a
            className={`sidebar-link${activeTab === "upload" ? " active" : ""}`}
            href="#upload-panel"
            onClick={() => setActiveTab("upload")}
          >
            <span aria-hidden="true">▧</span> Import center
          </a>
          <a
            className={`sidebar-link${activeTab === "history" ? " active" : ""}`}
            href="#history-panel"
            onClick={() => { setActiveTab("history"); fetchHistory(0, historySort); }}
          >
            <span aria-hidden="true">◷</span> Past reviews
          </a>
          {result && (
            <a className="sidebar-link" href="#results-title">
              <span aria-hidden="true">◈</span> Review results
            </a>
          )}
          <a className="sidebar-link" href="#how-it-works">
            <span aria-hidden="true">ⓘ</span> How it works
          </a>
        </nav>
        <div className="sidebar-current">
          <p className="sidebar-label">CURRENT DOCUMENT</p>
          {file ? (
            <span title={file.name}>{file.name}</span>
          ) : (
            <span className="sidebar-empty">No SSR selected yet</span>
          )}
        </div>
        <div className="sidebar-footer">
          <span className="sidebar-status-dot" aria-hidden="true" />
          Files are processed in memory
        </div>
      </aside>

      <main className="app-main" id="home">
        <header className="topbar">
          <span className="topbar-context">Institution workspace</span>
        <div className="topbar-meta">
          <span className="account-name">{accountName}</span>
          <span className="account-institution">{institutionName}</span>
          <span className="secure-indicator">
            <span aria-hidden="true" />
            Institute-linked results
          </span>
          <button className="logout-button" type="button" onClick={logout}>Log out</button>
        </div>
      </header>

      <div className="page-shell">
        <section className="intro">
          <div className="intro-copy">
            <p className="eyebrow">SSR READINESS WORKSPACE</p>
            <h1>
              Review your SSR with
              <br />
              <span>greater clarity.</span>
            </h1>
            <p className="intro-description">
              Check section coverage, review evidence references, and identify practical
              next steps before submission.
            </p>
          </div>
        </section>

        <div className="workspace-grid">
          <section className="panel upload-panel import-panel" id="upload-panel" aria-labelledby="upload-title">
            <div className="panel-heading">
              <div className="import-heading-copy">
                <h2 id="upload-title">Start a new review</h2>
                <p>Choose your SSR and any optional supporting documents.</p>
              </div>
              <span className="supported-formats">PDF · DOCX</span>
            </div>

            <div className="institution-name-field">
              Institute name
              {editingProfile ? (
                <form className="profile-edit-form" onSubmit={saveProfile}>
                  <input
                    className="profile-edit-input"
                    type="text"
                    value={profileDraft.full_name}
                    onChange={(e) => setProfileDraft({ ...profileDraft, full_name: e.target.value })}
                    placeholder="Full name"
                    maxLength={150}
                    required
                    disabled={profileSaving}
                    aria-label="Full name"
                  />
                  <input
                    className="profile-edit-input"
                    type="text"
                    value={profileDraft.institution_name}
                    onChange={(e) => setProfileDraft({ ...profileDraft, institution_name: e.target.value })}
                    placeholder="Institution name"
                    maxLength={300}
                    required
                    disabled={profileSaving}
                    aria-label="Institution name"
                  />
                  {profileError && (
                    <p className="message message-error profile-edit-error" role="alert">
                      {profileError}
                    </p>
                  )}
                  <div className="profile-edit-actions">
                    <button className="profile-save-btn" type="submit" disabled={profileSaving}>
                      {profileSaving ? "Saving…" : "Save"}
                    </button>
                    <button
                      className="profile-cancel-btn"
                      type="button"
                      onClick={() => setEditingProfile(false)}
                      disabled={profileSaving}
                    >
                      Cancel
                    </button>
                  </div>
                </form>
              ) : (
                <div className="institution-name-row">
                  <span className="institution-name-display">{institutionName}</span>
                  <button
                    className="profile-edit-btn"
                    type="button"
                    onClick={openProfileEditor}
                    aria-label="Edit institution name"
                  >
                    Edit
                  </button>
                </div>
              )}
            </div>

            <div
              role="button"
              tabIndex={0}
              className={`dropzone${dragging ? " is-dragging" : ""}${file ? " has-file" : ""}`}
              onClick={() => fileInput.current?.click()}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  fileInput.current?.click();
                }
              }}
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                selectFile(event.dataTransfer.files[0]);
              }}
              aria-label="Choose or drop a PDF or DOCX report"
            >
              <span className="upload-icon" aria-hidden="true">
                {file ? "✓" : "↑"}
              </span>
              {file ? (
                <span className="file-details">
                  <strong>{file.name}</strong>
                  <span>{formatFileSize(file.size)} · Ready to review</span>
                </span>
              ) : (
                <span className="dropzone-copy">
                  <strong>Drop your SSR here, or browse</strong>
                  <span>PDF or DOCX · Up to {MAX_FILE_LABEL}</span>
                </span>
              )}
              {file && <span className="change-file">Change file</span>}
            </div>
            <input
              ref={fileInput}
              id="report-file"
              className="visually-hidden"
              type="file"
              accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
              onChange={(event) => selectFile(event.target.files?.[0])}
              disabled={busy}
              aria-label="Choose a report file"
            />

            <div className="optional-uploads">
              <div className="optional-upload-grid">
                <label className="optional-upload">
                  <span className="optional-upload-icon" aria-hidden="true">▤</span>
                  <strong>Institution profile</strong>
                  <span className="optional-upload-description">Optional background context</span>
                  <input
                    type="file"
                    accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    onChange={(event) => {
                      selectProfileFile(event.currentTarget.files?.[0]);
                      event.currentTarget.value = "";
                    }}
                    disabled={busy}
                  />
                </label>
                <label className="optional-upload">
                  <span className="optional-upload-icon evidence-icon" aria-hidden="true">⌁</span>
                  <strong>Supporting evidence</strong>
                  <span className="optional-upload-description">Optional · select multiple files</span>
                  <input
                    type="file"
                    multiple
                    accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    onChange={(event) => {
                      const selected = Array.from(event.currentTarget.files ?? []);
                      if (selected.length > 0) selectSupportingFiles(selected);
                      event.currentTarget.value = "";
                    }}
                    disabled={busy}
                  />
                </label>
              </div>
              {profileFile && (
                <div className="selected-upload">
                  <span>{profileFile.name} · {formatFileSize(profileFile.size)}</span>
                  <button
                    type="button"
                    onClick={() => {
                      setProfileFile(null);
                      setResult(null);
                    }}
                    disabled={busy}
                  >
                    Remove
                  </button>
                </div>
              )}
              {supportingFiles.length > 0 && (
                <div className="selected-upload">
                  <ul>
                    {supportingFiles.map((supportingFile, index) => (
                      <li key={`${supportingFile.name}-${supportingFile.size}-${index}`}>
                        {supportingFile.name} · {formatFileSize(supportingFile.size)}
                      </li>
                    ))}
                  </ul>
                  <button
                    type="button"
                    onClick={() => {
                      setSupportingFiles([]);
                      setResult(null);
                    }}
                    disabled={busy}
                  >
                    Remove all
                  </button>
                </div>
              )}
              <p className="upload-total">
                All files together must be under {MAX_FILE_LABEL}. Evidence uploads are only
                checked for cited IDs; their contents are not independently verified.
              </p>
            </div>

            {error && (
              <p className="message message-error" role="alert">
                {error}
              </p>
            )}

            <button
              className="primary-button"
              type="button"
              onClick={runAnalysis}
              disabled={!file || busy}
            >
              {busy ? (
                <>
                  <span className="spinner" aria-hidden="true" />
                  Reviewing your report…
                </>
              ) : (
                <>
                  Analyze my SSR <span aria-hidden="true">→</span>
                </>
              )}
            </button>

            <div className="privacy-note">
              <span aria-hidden="true">◈</span>
              <p>
                Source documents are processed in memory and not retained. The analysis
                summary is saved with your institution's name. Avoid uploading confidential
                data to an unapproved environment.
              </p>
            </div>
          </section>

          <aside className="panel guide-panel" id="how-it-works">
            <p className="eyebrow">YOUR REVIEW, AT A GLANCE</p>
            <h2>A better-prepared submission starts here.</h2>
            <p className="guide-description">
              The readiness check looks for the signals that make a report easier to
              review and support.
            </p>
            <div className="guide-list">
              <div className="guide-item">
                <span className="guide-check" aria-hidden="true">
                  1
                </span>
                <div>
                  <strong>Section coverage</strong>
                  <p>See which criteria are present or need attention.</p>
                </div>
              </div>
              <div className="guide-item">
                <span className="guide-check" aria-hidden="true">
                  2
                </span>
                <div>
                  <strong>Evidence signals</strong>
                  <p>Surface references and supporting detail to review.</p>
                </div>
              </div>
              <div className="guide-item">
                <span className="guide-check" aria-hidden="true">
                  3
                </span>
                <div>
                  <strong>Prioritized next steps</strong>
                  <p>Turn findings into a focused action list.</p>
                </div>
              </div>
            </div>
            <p className="guide-footnote">
              An illustrative readiness aid — not an official accreditation evaluation.
            </p>
          </aside>
        </div>

        {activeTab === "history" && (
          <section className="panel history-panel" id="history-panel" aria-labelledby="history-title">
            <div className="history-panel-header">
              <div>
                <h2 id="history-title">Past reviews</h2>
                <p>All analyses run for your institution, most recent first.</p>
              </div>
              <div className="history-controls">
                <select
                  className="history-sort-select"
                  value={historySort}
                  aria-label="Sort order"
                  onChange={(e) => {
                    const sort = e.target.value as SortOption;
                    fetchHistory(0, sort);
                  }}
                >
                  <option value="newest">Newest first</option>
                  <option value="oldest">Oldest first</option>
                  <option value="score_desc">Highest score</option>
                  <option value="score_asc">Lowest score</option>
                </select>
                <button
                  className="secondary-button"
                  type="button"
                  onClick={() => fetchHistory(historyOffset, historySort)}
                  disabled={historyLoading}
                  aria-label="Refresh history"
                >
                  {historyLoading ? (
                    <><span className="spinner" aria-hidden="true" /> Loading…</>
                  ) : "↺  Refresh"}
                </button>
              </div>
            </div>

            {historyError && (
              <p className="message message-error" role="alert">{historyError}</p>
            )}

            {historyLoading && !historyPage && (
              <div className="history-loading" role="status" aria-live="polite">
                <span className="spinner spinner-dark" aria-hidden="true" />
                <span>Loading your analysis history…</span>
              </div>
            )}

            {!historyLoading && historyPage && historyPage.items.length === 0 && (
              <p className="empty-state">
                No past analyses found for your institution. Run your first review above.
              </p>
            )}

            {historyPage && historyPage.items.length > 0 && (
              <>
                <table className="history-table" aria-label="Analysis history">
                  <thead>
                    <tr>
                      <th scope="col">File</th>
                      <th scope="col">Score</th>
                      <th scope="col">Readiness</th>
                      <th scope="col">Date</th>
                      <th scope="col"><span className="visually-hidden">Actions</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {historyPage.items.map((item) => {
                      const isActive = item.analysis_id === activeAnalysisId;
                      const scoreClass =
                        item.overall_score >= 75
                          ? "history-score history-score-green"
                          : item.overall_score >= 50
                          ? "history-score history-score-amber"
                          : "history-score history-score-red";
                      return (
                        <tr
                          key={item.analysis_id}
                          className={isActive ? "history-row-active" : undefined}
                          aria-current={isActive ? "true" : undefined}
                        >
                          <td className="history-filename" title={item.filename}>
                            {item.filename}
                            {isActive && <span className="history-active-badge">Viewing</span>}
                          </td>
                          <td>
                            <span className={scoreClass}>{item.overall_score}/100</span>
                          </td>
                          <td className="history-readiness">{item.readiness_level}</td>
                          <td className="history-date">
                            {new Date(item.created_at).toLocaleDateString(undefined, {
                              year: "numeric", month: "short", day: "numeric",
                            })}
                          </td>
                          <td>
                            <button
                              className="history-load-btn"
                              type="button"
                              onClick={() => loadHistoryResult(item.analysis_id)}
                            >
                              View →
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>

                {/* Pagination */}
                {historyPage.total > HISTORY_PAGE_SIZE && (
                  <div className="history-pagination" role="navigation" aria-label="History pages">
                    <span className="history-pagination-info">
                      {historyPage.offset + 1}–{Math.min(
                        historyPage.offset + HISTORY_PAGE_SIZE,
                        historyPage.total,
                      )} of {historyPage.total}
                    </span>
                    <div className="history-pagination-buttons">
                      <button
                        className="history-page-btn"
                        type="button"
                        disabled={historyPage.offset === 0 || historyLoading}
                        onClick={() =>
                          fetchHistory(
                            Math.max(0, historyPage.offset - HISTORY_PAGE_SIZE),
                            historySort,
                          )
                        }
                        aria-label="Previous page"
                      >
                        ← Previous
                      </button>
                      <button
                        className="history-page-btn"
                        type="button"
                        disabled={
                          historyPage.offset + HISTORY_PAGE_SIZE >= historyPage.total ||
                          historyLoading
                        }
                        onClick={() =>
                          fetchHistory(
                            historyPage.offset + HISTORY_PAGE_SIZE,
                            historySort,
                          )
                        }
                        aria-label="Next page"
                      >
                        Next →
                      </button>
                    </div>
                  </div>
                )}
              </>
            )}
          </section>
        )}

        {busy && (
          <div className="loading-panel" role="status" aria-live="polite">
            <span className="spinner spinner-dark" aria-hidden="true" />
            <div>
              <strong>Reviewing your document</strong>
              <p>Extracting text and checking criterion coverage. This may take a moment.</p>
            </div>
          </div>
        )}

        {result && (
          <section className="results" aria-labelledby="results-title">
            <div className="results-heading">
              <div>
                <p className="eyebrow">YOUR READINESS REVIEW</p>
                <h2 id="results-title">Here’s where things stand.</h2>
                <p className="reviewed-file">
                  Report reviewed: <strong>{result.filename}</strong>
                </p>
                {result.profile_file && (
                  <p className="reviewed-file">
                    Institution profile: <strong>{result.profile_file}</strong>
                  </p>
                )}
                {result.supporting_files.length > 0 && (
                  <p className="reviewed-file">
                    Supporting evidence: <strong>{result.supporting_files.join(", ")}</strong>
                  </p>
                )}
              </div>
              <button
                className="secondary-button"
                type="button"
                onClick={downloadReport}
                disabled={downloading}
              >
                {downloading ? "Preparing PDF…" : "↓  Download report"}
              </button>
            </div>

            <div className="metrics-grid">
              <article className="metric-card score-card">
                <p className="metric-label">OVERALL READINESS</p>
                <div className="score-row">
                  <strong className="score-value">{result.overall_score}</strong>
                  <span className="score-out-of">/ 100</span>
                  <span className="score-status">{result.readiness_level}</span>
                </div>
                <div
                  className="score-track"
                  role="progressbar"
                  aria-label="Overall readiness score"
                  aria-valuenow={result.overall_score}
                  aria-valuemin={0}
                  aria-valuemax={100}
                >
                  <span
                    style={{
                      width: `${Math.min(100, Math.max(0, result.overall_score))}%`,
                      backgroundColor: scoreColor,
                    }}
                  />
                </div>
                <p className="metric-caption">A useful starting point for your review</p>
              </article>
              <article className="metric-card">
                <p className="metric-label">CRITERIA REVIEWED</p>
                <strong className="metric-value">{result.criteria.length}</strong>
                <p className="metric-caption">
                  {result.detected_sections.length} sections detected in your report
                </p>
              </article>
              <article className="metric-card">
                <p className="metric-label">TEXT ANALYZED</p>
                <strong className="metric-value">
                  {result.extracted_characters.toLocaleString()}
                </strong>
                <p className="metric-caption">Characters extracted from your document</p>
              </article>
            </div>

            <section className="panel content-panel" aria-labelledby="criteria-title">
              <SectionHeading
                eyebrow="SECTION COVERAGE"
                title="Readiness by section"
                description="Detected sections are scored using transparent completeness and evidence heuristics."
              />
              <div className="section-readiness-list">
                {result.section_readiness.map((section) => (
                  <article className="section-readiness-item" key={section.section}>
                    <div className="section-readiness-heading">
                      <strong>{section.section}</strong>
                      <span className={section.detected ? "section-detected" : "section-missing"}>
                        {section.status}{section.detected ? ` · ${section.score}/100` : ""}
                      </span>
                    </div>
                    {section.findings.length > 0 && <ResultList items={section.findings} />}
                  </article>
                ))}
              </div>
            </section>

            <section className="panel content-panel" aria-labelledby="criteria-title">
              <SectionHeading
                eyebrow="CRITERIA BREAKDOWN"
                title="A closer look at each criterion"
                description="Use these scores as a guide to decide where a human review may help."
              />
              {result.criteria.length ? (
                <div className="criteria-list">
                  {result.criteria.map((criterion) => (
                    <article className="criterion" key={criterion.criterion}>
                      <div className="criterion-topline">
                        <div>
                          <p className="criterion-name">
                            <span>{criterion.criterion}</span> {criterion.title}
                          </p>
                          <p className="criterion-status">{criterion.status}</p>
                        </div>
                        <strong className="criterion-score">
                          {criterion.score}
                          <span>/100</span>
                        </strong>
                      </div>
                      <div className="criterion-track">
                        <span
                          style={{
                            width: `${Math.min(100, Math.max(0, criterion.score))}%`,
                          }}
                        />
                      </div>
                      {criterion.findings.length > 0 && (
                        <div className="criterion-findings">
                          <span>What we noticed</span>
                          <ResultList items={criterion.findings} />
                        </div>
                      )}
                      {criterion.recommendations.length > 0 && (
                        <div className="criterion-findings recommendation">
                          <span>Suggested next steps</span>
                          <ResultList items={criterion.recommendations} />
                        </div>
                      )}
                    </article>
                  ))}
                </div>
              ) : (
                <p className="empty-state">
                  No criteria were detected. Check that the document contains selectable
                  text; scanned PDFs may need OCR before review.
                </p>
              )}
            </section>

            <section className="findings-grid" aria-label="Review findings">
              <article className="panel finding-card">
                <span className="finding-icon finding-red" aria-hidden="true">
                  !
                </span>
                <div>
                  <h3>Critical gaps</h3>
                  <ResultList items={result.critical_gaps} />
                </div>
              </article>
              <article className="panel finding-card">
                <span className="finding-icon finding-amber" aria-hidden="true">
                  ◷
                </span>
                <div>
                  <h3>Sections to strengthen</h3>
                  <ResultList items={result.weak_sections} />
                </div>
              </article>
              <article className="panel finding-card">
                <span className="finding-icon finding-blue" aria-hidden="true">
                  ↗
                </span>
                <div>
                  <h3>Evidence to verify</h3>
                  <ResultList items={result.evidence_warnings} />
                </div>
              </article>
              <article className="panel finding-card">
                <span className="finding-icon finding-purple" aria-hidden="true">
                  ≋
                </span>
                <div>
                  <h3>Consistency checks</h3>
                  <ResultList items={result.consistency_warnings} />
                </div>
              </article>
            </section>

            <section className="panel action-panel">
              <div className="action-column">
                <SectionHeading
                  eyebrow="MAKE YOUR NEXT MOVE"
                  title="Priority actions"
                  description="A focused list to help you move from findings to improvements."
                />
                <ResultList items={result.priority_actions} />
              </div>
              <div className="summary-column">
                <p className="eyebrow">REVIEW SUMMARY</p>
                <p className="summary-copy">{result.summary}</p>
                {result.limitations.length > 0 && (
                  <div className="limitations">
                    <strong>Keep in mind</strong>
                    <ResultList items={result.limitations} />
                  </div>
                )}
                <p className="analysis-method">
                  Analysis: {result.analysis_method} ({result.analysis_version}). No AI service is used.
                </p>
              </div>
            </section>

            <section className="panel contact-panel">
              <div className="contact-intro">
                <p className="eyebrow">OPTIONAL FOLLOW-UP</p>
                <h2>Want to continue the conversation?</h2>
                <p>
                  Leave your details if you’d like someone to follow up about your review.
                </p>
              </div>
              <form className="contact-form" onSubmit={submitLead}>
                <label>
                  Full name
                  <input
                    required
                    autoComplete="name"
                    value={lead.name}
                    onChange={(event) => setLead({ ...lead, name: event.target.value })}
                    placeholder="Your name"
                  />
                </label>
                <label>
                  Official email
                  <input
                    required
                    type="email"
                    autoComplete="email"
                    value={lead.official_email}
                    onChange={(event) =>
                      setLead({ ...lead, official_email: event.target.value })
                    }
                    placeholder="you@institution.edu"
                  />
                </label>
                <label>
                  Institution
                  <input
                    required
                    value={lead.institution}
                    onChange={(event) =>
                      setLead({ ...lead, institution: event.target.value })
                    }
                    placeholder="Institution name"
                  />
                </label>
                <label>
                  Designation
                  <input
                    required
                    value={lead.designation}
                    onChange={(event) =>
                      setLead({ ...lead, designation: event.target.value })
                    }
                    placeholder="Your role"
                  />
                </label>
                <label className="consent-label">
                  <input
                    type="checkbox"
                    checked={lead.consent}
                    onChange={(event) =>
                      setLead({ ...lead, consent: event.target.checked })
                    }
                    required
                  />
                  <span>
                    I consent to being contacted about this review. I can request
                    communication preference changes.
                  </span>
                </label>
                <button className="primary-button contact-submit" type="submit">
                  Request follow-up <span aria-hidden="true">→</span>
                </button>
                {leadMessage && (
                  <p
                    className={`message ${leadError ? "message-error" : "message-success"}`}
                    role={leadError ? "alert" : "status"}
                  >
                    {leadMessage}
                  </p>
                )}
                <p className="form-disclaimer">
                  Your details are saved securely so we can follow up. You can request removal at any time.
                </p>
              </form>
            </section>
          </section>
        )}

        <footer className="page-footer">
          <span>SSR Readiness <span aria-hidden="true">·</span> Readiness workspace</span>
          <span>For guidance only — always verify findings with your review team.</span>
        </footer>
        </div>
      </main>
    </div>
  );
}
