"""Request/response schemas.

Credential fields are typed as plain strings but are excluded from every
`repr` so they cannot leak into tracebacks or structured logs.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

HookType = str
ImagePlacement = Literal["after_hook", "after_connector", "before_video", "after_video_summary"]
ImageSourceType = Literal["upload", "url", "research"]

DEFAULT_LEARNER_LEVEL = "General learner"
DEFAULT_NEXT_TOPIC = "[NEXT TOPIC]"


# ---------------------------------------------------------------------------
# Credentials
# ---------------------------------------------------------------------------


class Credentials(BaseModel):
    """Bring-your-own credentials. Never persisted, never logged."""

    model_config = ConfigDict(extra="ignore")

    openrouter_api_key: str = Field(repr=False, min_length=1)
    tinyfish_api_key: str = Field(repr=False, min_length=1)
    tinyfish_project_id: str | None = Field(default=None, repr=False)

    def __str__(self) -> str:  # pragma: no cover - defensive
        return "Credentials(<redacted>)"


class CredentialValidationRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    openrouter_api_key: str = Field(default="", repr=False)
    tinyfish_api_key: str = Field(default="", repr=False)
    tinyfish_project_id: str | None = Field(default=None, repr=False)


class ProviderStatus(BaseModel):
    provider: str
    valid: bool
    message: str
    detail: str | None = None


class CredentialValidationResponse(BaseModel):
    valid: bool
    openrouter: ProviderStatus
    tinyfish: ProviderStatus
    model: str | None = None


# ---------------------------------------------------------------------------
# Content inputs
# ---------------------------------------------------------------------------


class ImageSpec(BaseModel):
    model_config = ConfigDict(extra="ignore")

    enabled: bool = False
    source_type: ImageSourceType = "url"
    # For `upload` this is a data URL; for `url`/`research` an http(s) URL.
    source: str = ""
    caption: str = ""
    placement: ImagePlacement = "after_hook"

    @field_validator("source")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class ContentOptions(BaseModel):
    """Everything the user can supply alongside the transcript."""

    model_config = ConfigDict(extra="ignore")

    video_title: str = ""
    learner_level: str = DEFAULT_LEARNER_LEVEL
    next_topic: str = ""
    preferred_hook_type: str = ""
    additional_instructions: str = ""
    image: ImageSpec = Field(default_factory=ImageSpec)

    @field_validator("learner_level")
    @classmethod
    def _default_level(cls, value: str) -> str:
        return value.strip() or DEFAULT_LEARNER_LEVEL

    @property
    def next_topic_or_placeholder(self) -> str:
        return self.next_topic.strip() or DEFAULT_NEXT_TOPIC


# ---------------------------------------------------------------------------
# Transcript analysis (section 7)
# ---------------------------------------------------------------------------


class TranscriptAnalysis(BaseModel):
    model_config = ConfigDict(extra="ignore")

    main_topic: str = ""
    core_question: str = ""
    learner_level: str = ""
    key_concepts: list[str] = Field(default_factory=list)
    important_takeaways: list[str] = Field(default_factory=list)
    interesting_tensions: list[str] = Field(default_factory=list)
    common_misconceptions: list[str] = Field(default_factory=list)
    real_world_connections: list[str] = Field(default_factory=list)
    possible_hook_directions: list[str] = Field(default_factory=list)


class AnalyseRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    credentials: Credentials
    transcript: str
    options: ContentOptions = Field(default_factory=ContentOptions)


class AnalyseResponse(BaseModel):
    transcript_analysis: TranscriptAnalysis
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Hooks (sections 8-10)
# ---------------------------------------------------------------------------


class ResearchSource(BaseModel):
    """Section 8.6 research tool output."""

    model_config = ConfigDict(extra="ignore")

    content_type: str = "fact"
    content: str = ""
    exact_quote: str = ""
    speaker: str = ""
    source_title: str = ""
    publisher: str = ""
    source_url: str = ""
    publication_date: str = ""
    retrieved_date: str = ""
    confidence: float = 0.0

    @property
    def has_valid_url(self) -> bool:
        return self.source_url.strip().lower().startswith(("http://", "https://"))


class HookScores(BaseModel):
    model_config = ConfigDict(extra="ignore")

    relevance: float = 0.0
    curiosity: float = 0.0
    originality: float = 0.0
    connector_potential: float = 0.0
    clarity: float = 0.0
    accuracy: float = 0.0
    spoiler_control: float = 0.0


class HookCandidate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    type: HookType = "question"
    content: str = ""
    source: ResearchSource | None = None
    score: float = 0.0
    score_reason: str = ""
    scores: HookScores | None = None
    recommended: bool = False


class HookGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    credentials: Credentials
    transcript: str
    options: ContentOptions = Field(default_factory=ContentOptions)
    transcript_analysis: TranscriptAnalysis | None = None
    # When set, only produce a replacement for this many hooks (regenerate flow).
    count: int = 3
    # Hooks the user has already seen; the model is told to avoid repeating them.
    avoid: list[str] = Field(default_factory=list)
    # Force at least one externally researched candidate ("Research more hooks").
    require_research: bool = False


class HookGenerateResponse(BaseModel):
    hook_candidates: list[HookCandidate]
    recommended_hook_id: str | None = None
    transcript_analysis: TranscriptAnalysis | None = None
    research_used: bool = False
    warnings: list[str] = Field(default_factory=list)


class ResearchRequest(BaseModel):
    """Direct invocation of the research tool (section 20)."""

    model_config = ConfigDict(extra="ignore")

    credentials: Credentials
    topic: str
    hook_type: Literal["fact", "quote", "statistic", "example", "image"] = "fact"
    search_context: str = ""
    learner_level: str = DEFAULT_LEARNER_LEVEL
    preferred_source_type: str = ""


class ResearchResponse(BaseModel):
    results: list[ResearchSource] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Generated content (section 14)
# ---------------------------------------------------------------------------


class VideoSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    opening: str = ""
    key_takeaways: list[str] = Field(default_factory=list)
    closing: str = ""


class PlatformText(BaseModel):
    """The full AI output schema the backend validates before display."""

    model_config = ConfigDict(extra="ignore")

    transcript_analysis: TranscriptAnalysis = Field(default_factory=TranscriptAnalysis)
    hook_candidates: list[HookCandidate] = Field(default_factory=list)
    selected_hook_id: str = ""
    hook: str = ""
    connector: str = ""
    topic_introduction: str = ""
    video_summary: VideoSummary = Field(default_factory=VideoSummary)
    next_topic_transition: str = ""
    image: ImageSpec | None = None

    @property
    def selected_hook(self) -> HookCandidate | None:
        for candidate in self.hook_candidates:
            if candidate.id == self.selected_hook_id:
                return candidate
        return self.hook_candidates[0] if self.hook_candidates else None


class ValidationIssue(BaseModel):
    check: str
    severity: Literal["error", "warning"] = "warning"
    section: str = ""
    message: str


class ValidationReport(BaseModel):
    passed: bool = True
    repaired: bool = False
    issues: list[ValidationIssue] = Field(default_factory=list)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "error"]


class ContentGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    credentials: Credentials
    transcript: str
    options: ContentOptions = Field(default_factory=ContentOptions)
    transcript_analysis: TranscriptAnalysis | None = None
    hook_candidates: list[HookCandidate] = Field(default_factory=list)
    selected_hook_id: str = ""
    # The (possibly user-edited) hook text to build the rest of the content on.
    hook_text: str = ""


class ContentGenerateResponse(BaseModel):
    content: PlatformText
    validation: ValidationReport
    warnings: list[str] = Field(default_factory=list)


SectionName = Literal[
    "hook",
    "connector",
    "topic_introduction",
    # The whole post-video summary, regenerated as one passage.
    "video_summary",
    # The individual parts, still addressable for finer-grained edits.
    "video_summary_opening",
    "key_takeaways",
    "video_summary_closing",
    "next_topic_transition",
]

SectionAction = Literal["regenerate", "shorten", "improve"]


class RegenerateSectionRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    credentials: Credentials
    transcript: str
    options: ContentOptions = Field(default_factory=ContentOptions)
    content: PlatformText
    section: SectionName
    action: SectionAction = "regenerate"
    instructions: str = ""


class RegenerateSectionResponse(BaseModel):
    section: SectionName
    text: str | None = None
    items: list[str] | None = None
    # Populated when the whole video summary was regenerated at once.
    summary: VideoSummary | None = None
    validation: ValidationReport
    warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    content: PlatformText
    options: ContentOptions = Field(default_factory=ContentOptions)
    include_source_line: bool = True
    filename: str = ""


class ErrorResponse(BaseModel):
    error: str
    code: str = "error"
    detail: str | None = None
    recoverable: bool = True
    extra: dict[str, Any] = Field(default_factory=dict)
