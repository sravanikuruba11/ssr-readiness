from app.services.analyzer import analyze_text

def test_empty_document_has_zero_score():
    result = analyze_text("Some unrelated text.", "sample.docx")
    assert result.overall_score == 0
    assert len(result.criteria) == 7
    assert all(c.score == 0 and c.status == "Missing" for c in result.criteria)

def test_detects_criterion_and_scores():
    text = (
        "Criterion 1 Curricular Aspects 1.1.1 Programme outcome and course outcome alignment. "
        + ("Evidence annexure A1 2022 2023 table students " * 30)
        + " Criterion 2 Teaching-Learning and Evaluation 2.1.1 Enrolment percentage against sanctioned strength. "
        + ("Evidence link https://example.org 2023 " * 30)
    )
    result = analyze_text(text, "sample.docx")
    assert result.overall_score > 0
    assert len(result.criteria) == 7
    assert result.criteria[0].score > 0
    assert any("A1" in warning for warning in result.evidence_warnings)
    assert result.analysis_method == "deterministic"
    assert result.section_readiness[1].detected
    assert result.section_readiness[2].detected

def test_missing_sections_and_consistency_are_reported():
    text = "Criterion 1 Curricular Aspects " + ("2020 2021 2022 2023 2024 2025 2026 2027 2028 " * 2)
    result = analyze_text(text, "sample.pdf")

    assert result.section_readiness[0].status == "Missing"
    assert result.section_readiness[1].detected
    assert result.section_readiness[2].status == "Missing"
    assert any("Criterion 2" in gap for gap in result.critical_gaps)
    assert result.consistency_warnings

def test_optional_profile_and_evidence_uploads_are_used():
    text = "Criterion 1 Curricular Aspects Annexure A1 " + ("2022 students " * 30)
    result = analyze_text(
        text,
        "ssr.pdf",
        profile_text="Institutional profile evidence page 1 " + ("institution " * 50),
        profile_filename="profile.pdf",
        evidence_documents=[("Annexure A1.pdf", "supporting records")],
    )

    profile = result.section_readiness[0]
    assert profile.detected
    assert profile.score > 0
    assert result.profile_file == "profile.pdf"
    assert result.supporting_files == ["Annexure A1.pdf"]
    assert not result.evidence_warnings

def test_unmatched_evidence_reference_is_flagged():
    result = analyze_text(
        "Criterion 1 Curricular Aspects Annexure A1 " + ("2022 students " * 30),
        "ssr.pdf",
        evidence_documents=[("other-evidence.pdf", "supporting records")],
    )

    assert any("A1" in warning for warning in result.evidence_warnings)
