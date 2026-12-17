from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from typing import List, Optional, Dict


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=150)
    institution_name: str = Field(min_length=1, max_length=300)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("full_name", "institution_name")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank.")
        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class AuthenticatedUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: str
    full_name: str
    institution_name: str
    email: EmailStr


class UpdateProfileRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=150)
    institution_name: str = Field(min_length=1, max_length=300)

    @field_validator("full_name", "institution_name")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank.")
        return value


# ── Sub-criterion level detail ────────────────────────────────────────────────

class SubCriterionResult(BaseModel):
    """Detailed result for one NAAC sub-criterion (e.g. 1.1.1, 2.3.2)."""
    code: str                        # e.g. "1.1.1"
    title: str                       # e.g. "Curricula developed and implemented..."
    detected: bool
    score: int                       # 0-100
    status: str                      # Strong / Needs improvement / Critical / Missing
    response_snippet: str            # first 400 chars of extracted content for this sub-criterion
    findings: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    evidence_references: List[str] = Field(default_factory=list)
    quantitative_data: List[str] = Field(default_factory=list)   # numbers, tables, %s found
    keywords_matched: List[str] = Field(default_factory=list)


class CriterionResult(BaseModel):
    """Aggregate result for one NAAC criterion (e.g. Criterion 1)."""
    criterion: str           # e.g. "Criterion 1"
    title: str               # e.g. "Curricular Aspects"
    score: int               # 0-100 mean of sub-criteria
    status: str
    weight: float            # NAAC weight for this criterion (informational)
    sub_criteria: List[SubCriterionResult] = Field(default_factory=list)
    findings: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    strengths: List[str] = Field(default_factory=list)
    gaps: List[str] = Field(default_factory=list)


class SectionReadiness(BaseModel):
    section: str
    detected: bool
    score: int
    status: str
    findings: List[str] = Field(default_factory=list)


class DVVDeviation(BaseModel):
    """Tracks metric-level deviations (like NAAC Annexure section)."""
    metric_id: str
    metric_title: str
    self_reported: str
    heuristic_assessment: str
    remark: str


class AnalysisResult(BaseModel):
    analysis_id: str
    institution_name: Optional[str] = None
    filename: str
    overall_score: int
    readiness_level: str
    readiness_grade: str             # A++, A+, A, B++, B+, B, C, D equivalent
    extracted_characters: int
    detected_sections: List[str]
    section_readiness: List[SectionReadiness]
    criteria: List[CriterionResult]
    criterion_score_table: List[Dict]        # [{criterion, score, weight, weighted_score}]
    critical_gaps: List[str]
    weak_sections: List[str]
    evidence_warnings: List[str]
    consistency_warnings: List[str]
    priority_actions: List[str]
    swoc_strengths: List[str]
    swoc_weaknesses: List[str]
    swoc_opportunities: List[str]
    swoc_challenges: List[str]
    summary: str
    executive_summary: str           # 150-word narrative paragraph
    limitations: List[str]
    analysis_method: str
    analysis_version: str
    profile_file: Optional[str] = None
    supporting_files: List[str] = Field(default_factory=list)
    dvv_deviations: List[DVVDeviation] = Field(default_factory=list)
    report_date: str = ""


# ── Analysis history ──────────────────────────────────────────────────────────

class AnalysisSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    analysis_id: str
    institution_name: str
    filename: str
    overall_score: int
    readiness_level: str
    created_at: str


class AnalysisPage(BaseModel):
    items: List[AnalysisSummary]
    total: int
    limit: int
    offset: int


# ── Lead capture ──────────────────────────────────────────────────────────────

class LeadRequest(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    official_email: EmailStr
    institution: str = Field(min_length=1, max_length=300)
    designation: str = Field(min_length=1, max_length=200)
    consent: bool

    @field_validator("name", "institution", "designation")
    @classmethod
    def strip_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank.")
        return value

    @field_validator("official_email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()
