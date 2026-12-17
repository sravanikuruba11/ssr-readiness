"""
SSR Readiness Analyzer — NAAC 7th Cycle

Produces sub-criterion level analysis for all 7 criteria, matching the
structure of an official NAAC SSR report (criteria → sub-criteria → findings).
"""
import re
import uuid
from datetime import date
from typing import Optional, Dict, List, Tuple

from app.core.rules import (
    SECTION_PATTERNS,
    SUB_CRITERIA,
    CRITERION_WEIGHTS,
    MIN_CHARS,
)
from app.models.schemas import (
    AnalysisResult,
    CriterionResult,
    SectionReadiness,
    SubCriterionResult,
    DVVDeviation,
)

# ── Evidence-reference regex ──────────────────────────────────────────────────
EVIDENCE_REFERENCE_PATTERN = re.compile(
    r"\b(?:annexure|appendix|evidence|supporting document)\s*"
    r"(?:ref(?:erence)?|no\.?|#|:|-)?\s*([A-Z]{1,6}(?:[-_/]?\d{1,6})+)\b",
    re.I,
)

QUANTITATIVE_PATTERN = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(%|percent|lakhs?|crore|students?|faculty|teachers?|"
    r"years?|courses?|programs?|publications?|patents?|projects?|awards?|"
    r"computers?|books?|journals?|mbps|kva|kw|kld|lpd|acres?|sq\.?\s*m)\b",
    re.I,
)


def _contains_reference(text: str) -> bool:
    patterns = [
        r"\b(annexure|appendix|supporting document|evidence|link|url)\b",
        r"https?://|www\.",
        r"\b[A-Z]{2,}[-_/]?[0-9]{2,}\b",
        r"\b(page|p\.)\s*\d+",
        r"\bview document\b",
    ]
    return any(re.search(p, text, re.I) for p in patterns)


def _extract_quantitative_data(text: str) -> List[str]:
    """Pull numeric data points from text (percentages, counts, financial figures)."""
    matches = QUANTITATIVE_PATTERN.findall(text)
    seen, results = set(), []
    for value, unit in matches:
        entry = f"{value} {unit}"
        if entry.lower() not in seen:
            seen.add(entry.lower())
            results.append(entry)
    return results[:20]


def _extract_evidence_references(text: str) -> List[str]:
    return sorted({m.upper() for m in EVIDENCE_REFERENCE_PATTERN.findall(text)})


def _find_unmatched_evidence_refs(
    ev_refs: List[str],
    evidence_documents: List[Tuple[str, str]],
) -> List[str]:
    """Return cited evidence reference IDs not matched by any uploaded evidence file."""
    return [
        ref for ref in ev_refs
        if not any(
            re.search(
                rf"(?<![A-Z0-9]){re.escape(ref)}(?![A-Z0-9])",
                f"{fn}\n{ft}", re.I,
            )
            for fn, ft in evidence_documents
        )
    ]


def _score_sub_criterion(
    body: str,
    keywords: List[str],
    evidence_documents: List[Tuple[str, str]],
) -> Tuple[int, List[str], List[str], List[str], List[str], List[str]]:
    """
    Score one sub-criterion body.

    Returns:
        (score, findings, recommendations, evidence_refs, quant_data, keywords_matched)
    """
    findings, recommendations, keywords_matched = [], [], []
    score = 0
    text_lower = body.lower()

    # 40 pts — content present
    if body.strip():
        score += 40
    else:
        findings.append("No content detected for this sub-criterion.")
        recommendations.append(
            "Add a dedicated narrative addressing this sub-criterion with specific evidence."
        )
        return score, findings, recommendations, [], [], []

    # Keyword matching (up to 10 pts bonus captured by presence check)
    for kw in keywords:
        if kw in text_lower:
            keywords_matched.append(kw)

    keyword_hit_ratio = len(keywords_matched) / max(len(keywords), 1)
    if keyword_hit_ratio < 0.2:
        findings.append(
            f"Key topics for this sub-criterion appear insufficiently addressed "
            f"(matched {len(keywords_matched)}/{len(keywords)} expected signals)."
        )
        recommendations.append(
            "Expand the response to explicitly address: "
            + ", ".join(keywords[:5]) + "."
        )

    # 25 pts — evidence/reference signals
    evidence_refs = _extract_evidence_references(body)
    if _contains_reference(body):
        score += 25
    else:
        findings.append(
            "No verifiable evidence reference, annexure, URL or page citation detected."
        )
        recommendations.append(
            "Add Annexure IDs, document links, or page references to support claims."
        )

    # 20 pts — adequate length
    if len(body) >= MIN_CHARS:
        score += 20
    else:
        findings.append(
            f"Response is brief ({len(body)} chars; threshold is {MIN_CHARS}). "
            "More detailed narrative is expected."
        )
        recommendations.append(
            "Expand this response with specific outcomes, processes, and supporting data."
        )

    # 15 pts — quantitative/tabular data
    quant_data = _extract_quantitative_data(body)
    if quant_data or "|" in body or re.search(
        r"\b(table|%|percentage|students|faculty|ratio|year.wise)\b", body, re.I
    ):
        score += 15
    else:
        findings.append(
            "No quantitative data, tables, or year-wise figures detected."
        )
        recommendations.append(
            "Include year-wise tables, percentages, or measurable outcomes."
        )

    return score, findings, recommendations, evidence_refs, quant_data, keywords_matched


def _score_section(section_text: str) -> Tuple[int, List[str], List[str]]:
    """Lightweight top-level section scorer (for sections without sub-criteria)."""
    findings, actions = [], []
    score = 0
    if not section_text.strip():
        findings.append("Section content not detected.")
        actions.append("Add the section narrative.")
        return 0, findings, actions
    score += 40
    if _contains_reference(section_text):
        score += 25
    else:
        findings.append("No evidence reference or citation detected.")
        actions.append("Add verifiable evidence IDs, annexure names or URLs.")
    if len(section_text) >= MIN_CHARS:
        score += 20
    else:
        findings.append(f"Content is brief ({len(section_text)} chars).")
        actions.append("Expand with specific details and outcomes.")
    if re.search(r"\d", section_text) or "|" in section_text:
        score += 15
    else:
        findings.append("No numeric or tabular data detected.")
        actions.append("Include year-wise figures or tables.")
    return score, findings, actions


def _derive_grade(score: int) -> str:
    """Map overall score to a NAAC-style grade label."""
    if score >= 90:
        return "A++ (Excellent)"
    if score >= 80:
        return "A+ (Very Good)"
    if score >= 70:
        return "A (Good)"
    if score >= 60:
        return "B++ (Above Average)"
    if score >= 55:
        return "B+ (Average)"
    if score >= 50:
        return "B (Below Average)"
    if score >= 45:
        return "C (Satisfactory)"
    return "D (Unsatisfactory)"


def _build_swoc(
    criteria: List[CriterionResult],
    missing: List[str],
) -> Tuple[List[str], List[str], List[str], List[str]]:
    strengths, weaknesses, opportunities, challenges = [], [], [], []

    for c in criteria:
        if c.score >= 75:
            strengths.append(
                f"{c.criterion} — {c.title}: Strong coverage with score {c.score}/100."
            )
        elif c.score < 50:
            weaknesses.append(
                f"{c.criterion} — {c.title}: Weak coverage (score {c.score}/100). "
                "Requires significant improvement."
            )

    if missing:
        weaknesses.append(
            f"Missing criterion sections: {', '.join(missing)}. "
            "These will be treated as critical gaps by the peer team."
        )

    # Generic opportunities and challenges based on analysis findings
    all_findings = [f for c in criteria for sc in c.sub_criteria for f in sc.findings]
    if any("evidence" in f.lower() for f in all_findings):
        opportunities.append(
            "Strengthening evidence documentation across criteria will significantly "
            "improve the readiness score."
        )
    if any("quantitative" in f.lower() or "numeric" in f.lower() for f in all_findings):
        opportunities.append(
            "Adding year-wise data tables and measurable outcomes will improve "
            "sub-criterion scores materially."
        )
    opportunities.append(
        "International academic collaborations and NEP 2020 implementation present "
        "opportunities for curriculum enhancement and global recognition."
    )
    opportunities.append(
        "Expanding research publications in Scopus/Web of Science indexed journals "
        "and increasing patent filings can strengthen Criterion 3 significantly."
    )
    challenges.append(
        "Maintaining consistency between self-reported data and supporting documentary "
        "evidence is a critical challenge during DVV verification."
    )
    challenges.append(
        "Benchmarking against premier institutions while managing operational costs "
        "and infrastructure upgradation requires careful resource planning."
    )

    return strengths, weaknesses, opportunities, challenges


def _build_dvv_deviations(criteria: List[CriterionResult]) -> List[DVVDeviation]:
    """
    Flag sub-criteria where the heuristic score diverges significantly from
    what is self-reported, as likely DVV verification risks.
    """
    deviations = []
    for c in criteria:
        for sc in c.sub_criteria:
            if sc.score < 40 and sc.detected:
                deviations.append(DVVDeviation(
                    metric_id=sc.code,
                    metric_title=sc.title,
                    self_reported="Addressed (section detected)",
                    heuristic_assessment=f"Score {sc.score}/100 — insufficient evidence/detail",
                    remark=(
                        "Risk of DVV downgrade. Ensure supporting documents, "
                        "data templates, and evidence files are complete."
                    ),
                ))
            elif not sc.detected:
                deviations.append(DVVDeviation(
                    metric_id=sc.code,
                    metric_title=sc.title,
                    self_reported="Not addressed",
                    heuristic_assessment="Score 0/100 — content not detected",
                    remark=(
                        "This metric will be marked as missing by the peer team. "
                        "Add a dedicated response."
                    ),
                ))
    return deviations[:30]  # cap to most critical


def analyze_text(
    text: str,
    filename: str,
    profile_text: Optional[str] = None,
    profile_filename: Optional[str] = None,
    evidence_documents: Optional[List[Tuple[str, str]]] = None,
) -> AnalysisResult:
    evidence_documents = evidence_documents or []
    normalized = text.lower()

    # ── Detect section positions ──────────────────────────────────────────────
    detected = [name for name, terms in SECTION_PATTERNS.items()
                if any(t in normalized for t in terms)]

    positions: List[Tuple[int, str, str]] = []
    for name, terms in SECTION_PATTERNS.items():
        found = [(normalized.find(t), t) for t in terms if normalized.find(t) >= 0]
        if found:
            start, term = min(found)
            positions.append((start, name, term))
    positions.sort()

    # ── Extract section bodies ────────────────────────────────────────────────
    section_bodies: Dict[str, str] = {}
    for idx, (start, name, term) in enumerate(positions):
        end = positions[idx + 1][0] if idx + 1 < len(positions) else len(text)
        section_bodies[name] = text[start + len(term): end].strip()

    # Merge profile document into Institutional Profile body
    if profile_text and profile_text.strip():
        existing = section_bodies.get("Institutional Profile", "")
        section_bodies["Institutional Profile"] = "\n".join(
            p for p in [existing, profile_text.strip()] if p
        )
        if "Institutional Profile" not in detected:
            detected.append("Institutional Profile")

    # ── Analyse each criterion ────────────────────────────────────────────────
    criteria: List[CriterionResult] = []
    section_readiness: List[SectionReadiness] = []
    all_evidence_warnings: List[str] = []
    all_priority_actions: List[str] = []

    for section_name in SECTION_PATTERNS:
        body = section_bodies.get(section_name, "")
        is_detected = section_name in detected

        if section_name == "Institutional Profile":
            sec_score, sec_findings, _ = _score_section(body)
            section_readiness.append(SectionReadiness(
                section=section_name,
                detected=is_detected,
                score=sec_score if is_detected else 0,
                status=(
                    "Strong" if sec_score >= 75 else
                    "Needs improvement" if sec_score >= 40 else
                    "Critical" if is_detected else "Missing"
                ),
                findings=sec_findings if is_detected else ["Section not detected."],
            ))
            continue

        # This is a criterion section
        sub_defs = SUB_CRITERIA.get(section_name, [])
        sub_results: List[SubCriterionResult] = []
        criterion_findings: List[str] = []
        criterion_recs: List[str] = []
        strengths_list: List[str] = []
        gaps_list: List[str] = []
        checked_ev_refs: set[str] = set()

        for code, title, keywords in sub_defs:
            # Find the sub-criterion body within the criterion body
            sub_body = ""
            if body:
                # Try to locate the sub-criterion number in the text
                pattern = re.compile(
                    r"\b" + re.escape(code) + r"\b(.{0,2000}?)(?=\b\d+\.\d+\b|$)",
                    re.S | re.I,
                )
                m = pattern.search(body)
                if m:
                    sub_body = m.group(1).strip()
                else:
                    # Fall back: look for keyword clusters in full criterion body
                    matching_kws = [kw for kw in keywords if kw in body.lower()]
                    if matching_kws:
                        # Extract surrounding context of first keyword hit
                        for kw in matching_kws[:3]:
                            pos = body.lower().find(kw)
                            if pos >= 0:
                                sub_body += body[max(0, pos - 50): pos + 500] + " "
                        sub_body = sub_body.strip()

            sub_detected = bool(sub_body.strip())
            if sub_detected:
                sc_score, sc_findings, sc_recs, ev_refs, quant, kw_matched = (
                    _score_sub_criterion(sub_body, keywords, evidence_documents)
                )
            else:
                sc_score, sc_findings, sc_recs, ev_refs, quant, kw_matched = (
                    0, [f"Sub-criterion {code} not detected."],
                    [f"Add a dedicated response for {code}: {title}."],
                    [], [], [],
                )
                gaps_list.append(f"{code} — {title}")

            status = (
                "Strong" if sc_score >= 75 else
                "Needs improvement" if sc_score >= 40 else
                "Critical" if sub_detected else "Missing"
            )

            if sc_score >= 75 and sub_detected:
                strengths_list.append(f"{code}: {title} — well addressed.")

            # Check for unmatched evidence references
            checked_ev_refs.update(ev_refs)
            unmatched = _find_unmatched_evidence_refs(ev_refs, evidence_documents)
            if unmatched:
                all_evidence_warnings.append(
                    f"{code}: References cited but no matching evidence file found — "
                    + ", ".join(unmatched)
                )

            criterion_findings.extend(sc_findings)
            criterion_recs.extend(sc_recs)
            all_priority_actions.extend(sc_recs)

            sub_results.append(SubCriterionResult(
                code=code,
                title=title,
                detected=sub_detected,
                score=sc_score,
                status=status,
                response_snippet=sub_body[:400] if sub_body else "",
                findings=sc_findings,
                recommendations=sc_recs,
                evidence_references=ev_refs,
                quantitative_data=quant,
                keywords_matched=kw_matched[:10],
            ))

        # Criterion aggregate score = mean of sub-criterion scores
        if sub_results:
            crit_score = round(sum(sc.score for sc in sub_results) / len(sub_results))
        else:
            crit_score = 0

        crit_status = (
            "Strong" if crit_score >= 75 else
            "Needs improvement" if crit_score >= 40 else
            "Critical" if is_detected else "Missing"
        )

        section_readiness.append(SectionReadiness(
            section=section_name,
            detected=is_detected,
            score=crit_score if is_detected else 0,
            status=crit_status if is_detected else "Missing",
            findings=criterion_findings[:5] if is_detected else ["Section not detected."],
        ))

        # Short name for display
        parts = section_name.split(": ", 1)
        crit_short = parts[0].replace("Criterion ", "Criterion ")
        crit_title = parts[1] if len(parts) > 1 else section_name

        # Check any criterion-level evidence refs not already covered by sub-criteria
        if body:
            extra_refs = [
                ref for ref in _extract_evidence_references(body)
                if ref not in checked_ev_refs
            ]
            unmatched_extra = _find_unmatched_evidence_refs(extra_refs, evidence_documents)
            if unmatched_extra:
                all_evidence_warnings.append(
                    f"{crit_short}: References cited but no matching evidence file found — "
                    + ", ".join(unmatched_extra)
                )

        criteria.append(CriterionResult(
            criterion=crit_short,
            title=crit_title,
            score=crit_score,
            status=crit_status,
            weight=CRITERION_WEIGHTS.get(section_name, 0.0),
            sub_criteria=sub_results,
            findings=list(dict.fromkeys(criterion_findings))[:8],
            recommendations=list(dict.fromkeys(criterion_recs))[:8],
            strengths=strengths_list,
            gaps=gaps_list,
        ))

    # ── Overall score (weighted) ──────────────────────────────────────────────
    # Build a lookup from the short criterion key (e.g. "Criterion 1") back to
    # the full CRITERION_WEIGHTS key (e.g. "Criterion 1: Curricular Aspects").
    weight_lookup: dict = {}
    for c in criteria:
        # Try to find the matching full key by criterion number
        crit_num = c.criterion.replace("Criterion ", "").strip()
        for full_key, w in CRITERION_WEIGHTS.items():
            if full_key.startswith(f"Criterion {crit_num}:"):
                weight_lookup[c.criterion] = w
                break
        if c.criterion not in weight_lookup:
            weight_lookup[c.criterion] = 0.0

    total_weight = sum(weight_lookup.values())
    weighted_sum = sum(c.score * weight_lookup.get(c.criterion, 0) for c in criteria)

    if total_weight > 0 and weighted_sum > 0:
        overall = round(weighted_sum / total_weight)
    elif criteria:
        overall = round(sum(c.score for c in criteria) / len(criteria))
    else:
        overall = 0

    # ── Criterion score table ─────────────────────────────────────────────────
    criterion_score_table = []
    for c in criteria:
        w = CRITERION_WEIGHTS.get(
            f"Criterion {c.criterion.split(' ')[1]}: {c.title}", 0.0
        )
        criterion_score_table.append({
            "criterion": c.criterion,
            "title": c.title,
            "score": c.score,
            "weight": w,
            "weighted_score": round(c.score * w / 100, 2),
            "status": c.status,
        })

    # ── SWOC analysis ─────────────────────────────────────────────────────────
    missing = [n for n in SECTION_PATTERNS
               if n != "Institutional Profile" and n not in detected]
    critical_gaps = [f"Missing section: {n}" for n in missing]
    weak_sections = [
        f"{c.criterion} — {c.title} ({c.score}/100)"
        for c in criteria if c.score < 60
    ]

    swoc_s, swoc_w, swoc_o, swoc_c = _build_swoc(criteria, missing)

    # ── DVV deviations ────────────────────────────────────────────────────────
    dvv_deviations = _build_dvv_deviations(criteria)

    # ── Summary texts ─────────────────────────────────────────────────────────
    grade = _derive_grade(overall)
    readiness_level = (
        "Ready for detailed review" if overall >= 80 else
        "Work required" if overall >= 50 else
        "Significant gaps"
    )

    summary = (
        f"Detected {len(criteria)} criterion section(s) across the SSR document. "
        f"The heuristic readiness score is {overall}/100 (indicative grade: {grade}). "
        f"{len(weak_sections)} criterion(s) scored below 60/100 and require attention. "
        f"{len(critical_gaps)} critical gap(s) identified. "
        "Review DVV deviation flags and strengthen evidence documentation before submission."
    )

    inst = "the institution"
    executive_summary = (
        f"The SSR document submitted by {inst} has been reviewed against the "
        f"NAAC 7th Cycle Quality Indicator Framework across all seven criteria. "
        f"The heuristic readiness score is {overall}/100, placing the institution "
        f"in the '{readiness_level}' category with an indicative NAAC grade of {grade}. "
        f"A total of {len(criteria)} criterion sections were detected, covering "
        f"{sum(len(c.sub_criteria) for c in criteria)} sub-criteria. "
        f"Key strengths include "
        f"{(swoc_s[0] if swoc_s else 'adequate section coverage')}. "
        f"Priority areas for improvement are "
        f"{(weak_sections[0] if weak_sections else 'evidence documentation')}. "
        f"This report is a heuristic readiness aid; scores are not official NAAC grades."
    )

    limitations = [
        "Scores are heuristic indicators only — not official NAAC accreditation scores.",
        "Scanned PDFs with no selectable text may produce incomplete extraction.",
        "Sub-criterion detection relies on keyword proximity; manually verify all findings.",
        "Evidence file contents are checked only for cited ID matching, not substantive verification.",
        "DVV deviations are indicative risks; actual DVV outcomes depend on documentary evidence.",
    ]
    if profile_filename and not (profile_text and profile_text.strip()):
        limitations.append(
            "The institution profile file contained no readable text and could not be assessed."
        )

    # Deduplicate and cap priority actions
    all_priority_actions = list(dict.fromkeys(all_priority_actions))[:15]
    if not all_priority_actions:
        all_priority_actions = [
            "Conduct a comprehensive evidence audit across all criteria before submission.",
            "Ensure all data templates are completed with year-wise figures.",
            "Map all annexures cited in text to actual uploaded evidence files.",
        ]

    return AnalysisResult(
        analysis_id=str(uuid.uuid4()),
        filename=filename,
        overall_score=overall,
        readiness_level=readiness_level,
        readiness_grade=grade,
        extracted_characters=len(text),
        detected_sections=detected,
        section_readiness=section_readiness,
        criteria=criteria,
        criterion_score_table=criterion_score_table,
        critical_gaps=critical_gaps,
        weak_sections=weak_sections,
        evidence_warnings=list(dict.fromkeys(all_evidence_warnings))[:15],
        consistency_warnings=(
            ["Many different year labels detected — verify reporting periods are consistent."]
            if len(set(re.findall(r"\b20[0-3]\d\b", text))) > 8 else []
        ),
        priority_actions=all_priority_actions,
        swoc_strengths=swoc_s,
        swoc_weaknesses=swoc_w,
        swoc_opportunities=swoc_o,
        swoc_challenges=swoc_c,
        summary=summary,
        executive_summary=executive_summary,
        limitations=limitations,
        analysis_method="deterministic",
        analysis_version="naac-v2-detailed",
        profile_file=profile_filename,
        supporting_files=[name for name, _ in evidence_documents],
        dvv_deviations=dvv_deviations,
        report_date=date.today().isoformat(),
    )
