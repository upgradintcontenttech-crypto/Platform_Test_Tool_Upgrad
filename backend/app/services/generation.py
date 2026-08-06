"""Generation pipeline: analysis -> hooks (+ optional research) -> content -> repair."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from ..config import settings
from ..errors import AppError, TinyFishError
from ..models import (
    ContentOptions,
    Credentials,
    HookCandidate,
    HookScores,
    PlatformText,
    ResearchSource,
    TranscriptAnalysis,
    ValidationReport,
    VideoSummary,
)
from .. import prompts
from .openrouter import OpenRouterClient
from .tinyfish import TinyFishClient
from .validation import repair_instructions, validate_content

logger = logging.getLogger(__name__)

# Searches proposed by the draft pass are capped so an interactive request stays
# responsive, and so does the volume of source text handed to the finalise pass.
MAX_SEARCHES = 3
MAX_RESEARCH_SOURCES = 6

# Section 10 weighting.
SCORE_WEIGHTS = {
    "relevance": 0.25,
    "curiosity": 0.20,
    "originality": 0.15,
    "connector_potential": 0.15,
    "clarity": 0.10,
    "accuracy": 0.10,
    "spoiler_control": 0.05,
}


class ResearchRecorder:
    """Bridges the model's `research_hook` tool calls to TinyFish.

    Research failures never abort generation — they are recorded as warnings and
    the model is told to fall back to transcript-based hooks (section 21).
    """

    def __init__(self, client: TinyFishClient | None) -> None:
        self.client = client
        self.warnings: list[str] = []
        self.sources: list[ResearchSource] = []
        self.calls = 0

    async def __call__(self, name: str, args: dict[str, Any]) -> str:
        if name != "research_hook":
            return json.dumps({"error": f"Unknown tool '{name}'."})

        self.calls += 1
        if self.client is None:
            self.warnings.append("Research was requested but TinyFish is not configured.")
            return json.dumps(
                {
                    "results": [],
                    "note": "Research unavailable. Build the hook from the transcript instead.",
                }
            )

        try:
            results = await self.client.research(
                topic=str(args.get("topic", "")).strip(),
                hook_type=str(args.get("hook_type", "fact")).strip() or "fact",
                search_context=str(args.get("search_context", "")).strip(),
                learner_level=str(args.get("learner_level", "General learner")).strip(),
                preferred_source_type=str(args.get("preferred_source_type", "")).strip(),
            )
        except AppError as exc:
            self.warnings.append(f"{exc.message}")
            logger.info("TinyFish research failed: %s", exc.code)
            return json.dumps(
                {
                    "results": [],
                    "error": exc.message,
                    "note": "Research failed. Build the hook from the transcript instead.",
                }
            )

        self.sources.extend(results)
        if not results:
            self.warnings.append(
                "TinyFish returned no usable sources for that query; transcript-based hooks were used."
            )
            return json.dumps(
                {
                    "results": [],
                    "note": (
                        "No source with a verifiable URL was found. Do not state the claim; "
                        "use a transcript-based hook instead."
                    ),
                }
            )

        return json.dumps(
            {
                "results": [r.model_dump() for r in results],
                "note": (
                    "Each `content` field is raw text taken from the source page, not a "
                    "pre-written claim. Read it and pull out the specific fact, figure or "
                    "quote you want. In the candidate's `source` field, copy the result's "
                    "source_url, source_title, publisher and publication_date verbatim, put "
                    "your extracted claim in `content`, and put any quoted wording in "
                    "`exact_quote` exactly as it appears in the page text. If the page text "
                    "does not actually support the claim you had in mind, drop it and use a "
                    "transcript-based hook instead."
                ),
            }
        )


def _weighted_score(scores: HookScores | None, fallback: float) -> float:
    if scores is None:
        return round(max(0.0, min(100.0, fallback)), 1)
    total = sum(getattr(scores, key) * weight for key, weight in SCORE_WEIGHTS.items())
    return round(max(0.0, min(100.0, total)), 1)


def _coerce_hooks(payload: dict[str, Any], offset: int = 0) -> list[HookCandidate]:
    raw = payload.get("hook_candidates")
    if not isinstance(raw, list):
        raw = payload.get("hooks") if isinstance(payload.get("hooks"), list) else []

    candidates: list[HookCandidate] = []
    for index, row in enumerate(raw):
        if not isinstance(row, dict):
            continue
        content = str(row.get("content") or row.get("hook") or "").strip()
        if not content:
            continue

        scores = None
        if isinstance(row.get("scores"), dict):
            scores = HookScores.model_validate(row["scores"])

        source = None
        if isinstance(row.get("source"), dict) and row["source"]:
            source = ResearchSource.model_validate(row["source"])
            # Section 8.6 / 15: a source without a real URL is not a source.
            if not source.has_valid_url:
                source = None

        try:
            declared = float(row.get("score") or 0.0)
        except (TypeError, ValueError):
            declared = 0.0

        candidates.append(
            HookCandidate(
                id=str(row.get("id") or "").strip() or f"hook_{offset + index + 1}",
                type=str(row.get("type") or "question").strip() or "question",
                content=content,
                source=source,
                score=_weighted_score(scores, declared),
                score_reason=str(row.get("score_reason") or "").strip(),
                scores=scores,
            )
        )
    return candidates


def _mark_recommended(
    candidates: list[HookCandidate], preferred_id: str | None
) -> str | None:
    if not candidates:
        return None
    chosen = next((c for c in candidates if c.id == preferred_id), None)
    if chosen is None:
        chosen = max(candidates, key=lambda c: c.score)
    for candidate in candidates:
        candidate.recommended = candidate.id == chosen.id
    return chosen.id


# ---------------------------------------------------------------------------
# Public steps
# ---------------------------------------------------------------------------


async def analyse_transcript(
    credentials: Credentials, transcript: str, options: ContentOptions
) -> TranscriptAnalysis:
    client = OpenRouterClient(credentials.openrouter_api_key)
    payload, _ = await client.complete_json(
        prompts.ANALYSIS_SYSTEM,
        prompts.analysis_prompt(transcript, options, settings.max_transcript_chars),
        temperature=0.3,
    )
    analysis = TranscriptAnalysis.model_validate(payload)
    if not analysis.learner_level:
        analysis.learner_level = options.learner_level
    return analysis


async def _run_searches(
    tinyfish: TinyFishClient | None,
    queries: list[dict[str, Any]],
    learner_level: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Run the drafted searches concurrently. Failures degrade to no research."""
    warnings: list[str] = []
    if tinyfish is None or not queries:
        return [], warnings

    async def one(spec: dict[str, Any]) -> list[ResearchSource]:
        return await tinyfish.research(
            topic=str(spec.get("query", "")).strip(),
            hook_type=str(spec.get("hook_type", "fact")).strip() or "fact",
            search_context=str(spec.get("why", "")).strip(),
            learner_level=learner_level,
        )

    batches = await asyncio.gather(
        *(one(spec) for spec in queries[:MAX_SEARCHES]), return_exceptions=True
    )

    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    failed = 0
    for batch in batches:
        if isinstance(batch, AppError):
            failed += 1
            continue
        if isinstance(batch, BaseException):
            failed += 1
            logger.info("Hook research failed: %s", type(batch).__name__)
            continue
        for source in batch:
            if source.source_url in seen:
                continue
            seen.add(source.source_url)
            results.append(source.model_dump())

    if failed:
        warnings.append(
            f"{failed} of {min(len(queries), MAX_SEARCHES)} hook searches failed. "
            "Transcript-based hooks were used where research was unavailable."
        )
    return results[:MAX_RESEARCH_SOURCES], warnings


async def generate_hooks(
    credentials: Credentials,
    transcript: str,
    options: ContentOptions,
    analysis: TranscriptAnalysis | None,
    count: int = 3,
    avoid: list[str] | None = None,
    require_research: bool = False,
) -> tuple[list[HookCandidate], str | None, list[str], bool]:
    """Two-pass hook generation.

    Pass 1 drafts hooks from the transcript and proposes searches that could
    beat them. Those searches always run. Pass 2 rebuilds the candidates,
    upgrading a draft only where the research genuinely improves it.

    Returns (candidates, recommended_id, warnings, research_used).
    """
    warnings: list[str] = []

    tinyfish: TinyFishClient | None = None
    try:
        tinyfish = TinyFishClient(
            credentials.tinyfish_api_key, credentials.tinyfish_project_id
        )
    except AppError as exc:
        warnings.append(exc.message)

    client = OpenRouterClient(credentials.openrouter_api_key)

    # --- Pass 1: draft + decide what to look for ---
    draft_payload, _ = await client.complete_json(
        prompts.DRAFT_SYSTEM,
        prompts.hook_draft_prompt(
            transcript, options, analysis, settings.max_transcript_chars,
            count=count, avoid=avoid,
        ),
        temperature=0.9,
    )

    subject = str(draft_payload.get("subject") or "").strip()
    all_drafts = [d for d in (draft_payload.get("draft_hooks") or []) if isinstance(d, dict)]
    # Drafts the model itself flagged as leaning on the transcript's own material
    # are dropped rather than passed forward as tempting options.
    drafts = [d for d in all_drafts if not d.get("borrowed_from_transcript")]
    if not drafts:
        drafts = all_drafts
    elif len(drafts) < len(all_drafts):
        logger.info(
            "Dropped %d draft hook(s) flagged as borrowed from the transcript.",
            len(all_drafts) - len(drafts),
        )

    queries = [q for q in (draft_payload.get("research_queries") or []) if isinstance(q, dict)]

    # --- Search: always runs, never blocks generation ---
    research, search_warnings = await _run_searches(tinyfish, queries, options.learner_level)
    warnings.extend(search_warnings)

    if queries and not research and tinyfish is not None and not search_warnings:
        warnings.append(
            "The hook searches returned no usable sources; these hooks are "
            "transcript-based."
        )

    # --- Pass 2: finalise, upgrading only where research earns its place ---
    payload, _ = await client.complete_json(
        prompts.FINALIZE_SYSTEM,
        prompts.hook_finalize_prompt(
            transcript, options, analysis, drafts, research,
            settings.max_transcript_chars, count=count, avoid=avoid, subject=subject,
        ),
        # The model may still run a follow-up search of its own.
        tools=[prompts.RESEARCH_TOOL_SCHEMA],
        tool_handler=ResearchRecorder(tinyfish),
        temperature=0.85,
    )

    candidates = _coerce_hooks(payload)
    if not candidates:
        warnings.append("The model returned no usable hook candidates. Try regenerating.")

    if require_research and not any(c.source for c in candidates):
        warnings.append(
            "No researched source was strong enough to beat the transcript-based hooks."
        )

    recommended = _mark_recommended(candidates, payload.get("recommended_hook_id"))
    return candidates, recommended, warnings, bool(research)


def _apply_content_payload(content: PlatformText, payload: dict[str, Any]) -> PlatformText:
    summary_raw = payload.get("video_summary")
    summary = (
        VideoSummary.model_validate(summary_raw)
        if isinstance(summary_raw, dict)
        else content.video_summary
    )
    summary.key_takeaways = [
        str(t).strip().lstrip("-•* ").strip()
        for t in summary.key_takeaways
        if str(t).strip()
    ]

    if "hook" in payload and str(payload.get("hook") or "").strip():
        content.hook = str(payload["hook"]).strip()
    content.connector = str(payload.get("connector") or content.connector).strip()
    content.topic_introduction = str(
        payload.get("topic_introduction") or content.topic_introduction
    ).strip()
    content.video_summary = summary
    content.next_topic_transition = str(
        payload.get("next_topic_transition") or content.next_topic_transition
    ).strip()
    return content


async def generate_content(
    credentials: Credentials,
    transcript: str,
    options: ContentOptions,
    analysis: TranscriptAnalysis,
    hook_candidates: list[HookCandidate],
    selected_hook_id: str,
    hook_text: str,
) -> tuple[PlatformText, ValidationReport, list[str]]:
    warnings: list[str] = []
    client = OpenRouterClient(credentials.openrouter_api_key)

    selected = next((c for c in hook_candidates if c.id == selected_hook_id), None)
    if selected is None and hook_candidates:
        selected = max(hook_candidates, key=lambda c: c.score)
    resolved_hook = (hook_text or (selected.content if selected else "")).strip()

    payload, _ = await client.complete_json(
        prompts.CONTENT_SYSTEM,
        prompts.content_prompt(
            transcript,
            options,
            analysis,
            resolved_hook,
            prompts.hook_source_note(selected),
            settings.max_transcript_chars,
        ),
    )

    content = PlatformText(
        transcript_analysis=analysis,
        hook_candidates=hook_candidates,
        selected_hook_id=selected.id if selected else "",
        hook=resolved_hook,
        image=options.image if options.image.enabled else None,
    )
    content = _apply_content_payload(content, payload)

    report = validate_content(content, options, transcript)

    # Section 16: exactly one automatic repair attempt.
    if not report.passed:
        issues = repair_instructions(report)
        logger.info("Validation failed with %d error(s); attempting repair.", len(issues))
        try:
            repaired_payload, _ = await client.complete_json(
                prompts.REPAIR_SYSTEM,
                prompts.repair_prompt(content, issues, options),
                temperature=0.3,
            )
            candidate_content = _apply_content_payload(content.model_copy(deep=True), repaired_payload)
            repaired_report = validate_content(candidate_content, options, transcript)
            if len(repaired_report.errors) < len(report.errors):
                content = candidate_content
                report = repaired_report
            report.repaired = True
        except AppError as exc:
            warnings.append(f"Automatic repair could not run: {exc.message}")
            report.repaired = False

        if not report.passed:
            warnings.append(
                "Some content rules could not be satisfied automatically. Review the "
                "flagged sections before exporting."
            )

    return content, report, warnings


async def regenerate_section(
    credentials: Credentials,
    transcript: str,
    options: ContentOptions,
    content: PlatformText,
    section: str,
    action: str,
    instructions: str,
) -> tuple[str | None, list[str] | None, VideoSummary | None, ValidationReport]:
    client = OpenRouterClient(credentials.openrouter_api_key)
    payload, _ = await client.complete_json(
        prompts.SECTION_SYSTEM,
        prompts.section_prompt(
            transcript, options, content, section, action, instructions,
            settings.max_transcript_chars,
        ),
        temperature=0.7 if action == "regenerate" else 0.4,
    )

    updated = content.model_copy(deep=True)
    text: str | None = None
    items: list[str] | None = None
    summary: VideoSummary | None = None

    if section == "video_summary":
        summary = VideoSummary.model_validate(payload)
        summary.key_takeaways = [
            str(t).strip().lstrip("-•* ").strip()
            for t in summary.key_takeaways
            if str(t).strip()
        ]
        if not summary.opening.strip() and not summary.key_takeaways:
            from ..errors import MalformedModelOutputError

            raise MalformedModelOutputError(
                "The model returned no usable video summary. Try again."
            )
        updated.video_summary = summary
    elif section == "key_takeaways":
        raw = payload.get("items") or payload.get("key_takeaways") or []
        items = [str(i).strip().lstrip("-•* ").strip() for i in raw if str(i).strip()]
        updated.video_summary.key_takeaways = items
    else:
        text = str(payload.get("text") or payload.get(section) or "").strip()
        if not text:
            from ..errors import MalformedModelOutputError

            raise MalformedModelOutputError(
                "The model returned no text for that section. Try again."
            )
        if section == "hook":
            updated.hook = text
        elif section == "connector":
            updated.connector = text
        elif section == "topic_introduction":
            updated.topic_introduction = text
        elif section == "video_summary_opening":
            updated.video_summary.opening = text
        elif section == "video_summary_closing":
            updated.video_summary.closing = text
        elif section == "next_topic_transition":
            updated.next_topic_transition = text

    report = validate_content(updated, options, transcript)

    # Only surface issues that concern the section just changed. The summary
    # parts are validated together, so any of them maps onto the others.
    summary_sections = {
        "video_summary",
        "video_summary_opening",
        "video_summary_closing",
        "key_takeaways",
    }
    if section in summary_sections:
        relevant = [i for i in report.issues if i.section in summary_sections]
    else:
        relevant = [i for i in report.issues if i.section == section]

    return text, items, summary, ValidationReport(
        passed=not any(i.severity == "error" for i in relevant), issues=relevant
    )


async def run_research(
    credentials: Credentials,
    topic: str,
    hook_type: str,
    search_context: str,
    learner_level: str,
    preferred_source_type: str,
) -> tuple[list[ResearchSource], list[str]]:
    client = TinyFishClient(credentials.tinyfish_api_key, credentials.tinyfish_project_id)
    warnings: list[str] = []
    try:
        results = await client.research(
            topic, hook_type, search_context, learner_level, preferred_source_type
        )
    except TinyFishError as exc:
        return [], [exc.message]
    if not results:
        warnings.append("No sources with verifiable URLs were found for that query.")
    return results, warnings
