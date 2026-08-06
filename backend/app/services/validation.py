"""Validation layer (section 16).

Every check returns ValidationIssues rather than raising, so the caller can
attempt one automatic repair and, failing that, still show the content with a
warning.
"""

from __future__ import annotations

import re

from ..models import ContentOptions, PlatformText, ValidationIssue, ValidationReport

# --- lexical rules ---------------------------------------------------------

_THIRD_PERSON = re.compile(
    r"\b(the learner|learners|the student|students|participants?|the audience|"
    r"the user will|users will|trainees?)\b",
    re.IGNORECASE,
)
_SESSION_TERMS = re.compile(
    r"\b(this session|the session|in this session|sessions?|module|webinar|"
    r"this course covers)\b",
    re.IGNORECASE,
)
_SECOND_PERSON = re.compile(r"\b(you|your|you'll|you're|you've|yourself)\b", re.IGNORECASE)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(])")
# Stock openers that delay the point. Matched only at the very start of a hook.
_BORING_OPENER = re.compile(
    r"^\s*(have you ever|did you know|imagine (a|that|you|what)|picture this|"
    r"in today'?s (world|fast-paced|digital)|let'?s face it|we all know|"
    r"it'?s no secret|in this (video|article|piece))\b",
    re.IGNORECASE,
)
# A summary closing must continue the passage, not open a new section.
_RESTART_OPENER = re.compile(
    r"^\s*(in summary|to summari[sz]e|in conclusion|to conclude|to sum up|"
    r"overall,|in short,|in this video|finally,)\b",
    re.IGNORECASE,
)
_FABRICATION_MARKERS = re.compile(
    r"\b(\d{1,3}(?:\.\d+)?\s?%|\d{4}\s+study|according to (?:a|the)\s+\w+|"
    r"research (?:shows|found)|studies show|a survey (?:of|found))",
    re.IGNORECASE,
)
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "you", "your", "are", "was", "were",
    "have", "has", "had", "will", "can", "not", "but", "from", "they", "them", "its",
    "it's", "what", "when", "which", "into", "than", "then", "there", "their", "about",
    "video", "learn", "learned", "these", "those", "more", "most", "some", "also",
}


def _sentences(text: str) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []
    return [s.strip() for s in _SENTENCE_SPLIT.split(text) if s.strip()]


def _words(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z']+", (text or "").lower())


def _content_words(text: str) -> set[str]:
    return {w for w in _words(text) if len(w) > 3 and w not in _STOPWORDS}


# A hook that shares this many consecutive words with the transcript is not
# coincidence — it is reusing the video's own wording or example.
_BORROW_NGRAM = 6
_NUMERIC = re.compile(r"\d[\d,.]*")
# Transcripts routinely spell figures out ("five percent") while a hook writes
# them as digits, so both sides are normalised before comparison.
_NUMBER_WORDS = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "fifteen": "15", "twenty": "20",
    "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60",
    "seventy": "70", "eighty": "80", "ninety": "90", "hundred": "100",
    "thousand": "1000", "million": "1000000",
}
# Too common to be evidence of borrowing on their own.
_UNREMARKABLE_NUMBERS = {"0", "1", "2", "3"}


def _numbers(text: str) -> set[str]:
    found = {n.strip(".,").lstrip("0") or "0" for n in _NUMERIC.findall(text or "")}
    for word in _tokens(text):
        if word in _NUMBER_WORDS:
            found.add(_NUMBER_WORDS[word])
    return found


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", (text or "").lower())


def _shared_phrase(hook: str, transcript: str, size: int = _BORROW_NGRAM) -> str | None:
    """The first run of `size` consecutive words the hook shares with the transcript."""
    hook_words = _tokens(hook)
    if len(hook_words) < size:
        return None

    source_words = _tokens(transcript)
    if len(source_words) < size:
        return None

    source_grams = {
        tuple(source_words[i : i + size]) for i in range(len(source_words) - size + 1)
    }
    for i in range(len(hook_words) - size + 1):
        gram = tuple(hook_words[i : i + size])
        if gram in source_grams:
            return " ".join(gram)
    return None


def _check_hook_independence(content: PlatformText, transcript: str) -> list[ValidationIssue]:
    """The hook must sell the subject, not replay the video's own material.

    The transcript's examples are how the video earns its point; spending them in
    the hook both spoils them and makes the hook read as a recap.
    """
    issues: list[ValidationIssue] = []
    hook = (content.hook or "").strip()
    if not hook or not transcript.strip():
        return issues

    phrase = _shared_phrase(hook, transcript)
    if phrase:
        issues.append(
            _issue(
                "hook_independence",
                "hook",
                f'The hook reuses the transcript\'s own wording ("{phrase}"). Write it '
                "about the subject instead, using material from outside the video.",
            )
        )

    # A figure the hook shares with the transcript is the video's example being
    # spent early — unless research supplied it, and even then a match means the
    # transcript already covers it.
    shared = sorted(
        (_numbers(hook) & _numbers(transcript)) - _UNREMARKABLE_NUMBERS,
        key=len,
        reverse=True,
    )
    if shared:
        issues.append(
            _issue(
                "hook_independence",
                "hook",
                f"The hook uses the figure \"{shared[0]}\", which comes from the video's "
                "own example. Let the reader meet it in the video.",
                "warning",
            )
        )

    return issues


def _issue(check: str, section: str, message: str, severity: str = "error") -> ValidationIssue:
    return ValidationIssue(check=check, section=section, message=message, severity=severity)  # type: ignore[arg-type]


# --- individual checks -----------------------------------------------------


def _check_language(content: PlatformText) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    sections = {
        "hook": content.hook,
        "connector": content.connector,
        "topic_introduction": content.topic_introduction,
        "video_summary_opening": content.video_summary.opening,
        "video_summary_closing": content.video_summary.closing,
        "next_topic_transition": content.next_topic_transition,
    }
    for name, text in sections.items():
        if not text:
            continue
        found = _THIRD_PERSON.search(text)
        if found:
            issues.append(
                _issue(
                    "second_person",
                    name,
                    f"Refers to the reader in the third person ('{found.group(0)}'). "
                    "Address them as 'you'.",
                )
            )
        session = _SESSION_TERMS.search(text)
        if session:
            issues.append(
                _issue(
                    "session_terminology",
                    name,
                    f"Uses '{session.group(0)}'. The content must be called a 'video'.",
                )
            )

    body = " ".join(
        [content.connector, content.topic_introduction, content.video_summary.opening]
    )
    if body.strip() and not _SECOND_PERSON.search(body):
        issues.append(
            _issue(
                "second_person",
                "overall",
                "The content never addresses the reader as 'you'.",
            )
        )
    return issues


def _check_hook(content: PlatformText) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    hook = (content.hook or "").strip()
    if not hook:
        return [_issue("required_fields", "hook", "The hook is missing.")]

    words = len(_words(hook))
    if words < 6:
        issues.append(_issue("hook_length", "hook", f"The hook is only {words} words — too short to land."))
    elif words > 45:
        issues.append(
            _issue(
                "hook_length",
                "hook",
                f"The hook is {words} words. At that length it reads as an introduction, "
                "not a hook — cut it to under 30.",
            )
        )
    elif words > 35:
        issues.append(
            _issue(
                "hook_length",
                "hook",
                f"The hook is {words} words. Aim for 10-30.",
                "warning",
            )
        )

    opener = _BORING_OPENER.match(hook)
    if opener:
        issues.append(
            _issue(
                "hook_originality",
                "hook",
                f"The hook opens with \"{opener.group(0).strip()}\" — throat-clearing that "
                "delays the interesting part. Start with the substance.",
                "warning",
            )
        )

    selected = content.selected_hook
    if selected and selected.source is not None:
        if not selected.source.has_valid_url:
            issues.append(
                _issue(
                    "source_availability",
                    "hook",
                    "The hook is marked as researched but has no valid source URL. "
                    "Remove the claim or supply the source.",
                )
            )
        elif selected.source.exact_quote.strip():
            quote = selected.source.exact_quote.strip().strip('"“”')
            # A quoted hook must actually contain the quote it claims.
            if quote and quote.lower()[:60] not in hook.lower():
                issues.append(
                    _issue(
                        "quote_accuracy",
                        "hook",
                        "The hook cites a quote that does not match the source's exact wording.",
                        "warning",
                    )
                )
    elif _FABRICATION_MARKERS.search(hook):
        issues.append(
            _issue(
                "source_availability",
                "hook",
                "The hook states a statistic or study finding but has no source attached. "
                "Either attach a researched source or drop the claim.",
            )
        )
    return issues


def _check_connector(content: PlatformText) -> list[ValidationIssue]:
    connector = (content.connector or "").strip()
    if not connector:
        return [_issue("required_fields", "connector", "The connector is missing.")]

    count = len(_sentences(connector))
    if count < 2 or count > 3:
        return [
            _issue(
                "connector_length",
                "connector",
                f"The connector has {count} sentence{'s' if count != 1 else ''}. It must have 2 or 3.",
            )
        ]
    return []


def _check_introduction(content: PlatformText) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    intro = (content.topic_introduction or "").strip()
    if not intro:
        return [_issue("required_fields", "topic_introduction", "The topic introduction is missing.")]

    words = len(_words(intro))
    if words > 130:
        issues.append(
            _issue(
                "introduction_spoiler_risk",
                "topic_introduction",
                f"The introduction is {words} words — long enough to replace the video. Tighten it.",
                "warning",
            )
        )

    # Spoiler risk: the intro naming most of the key concepts before the video.
    concepts = [c for c in content.transcript_analysis.key_concepts if c.strip()]
    if len(concepts) >= 3:
        lowered = intro.lower()
        named = sum(1 for c in concepts if c.strip().lower() in lowered)
        if named >= max(3, int(len(concepts) * 0.6)):
            issues.append(
                _issue(
                    "introduction_spoiler_risk",
                    "topic_introduction",
                    f"The introduction already names {named} of {len(concepts)} key concepts. "
                    "Leave more for the video.",
                )
            )

    # Overlap: hook, connector and intro repeating each other.
    hook_words = _content_words(content.hook)
    intro_words = _content_words(intro)
    if hook_words and intro_words:
        overlap = len(hook_words & intro_words) / max(len(intro_words), 1)
        if overlap > 0.65:
            issues.append(
                _issue(
                    "repetition",
                    "topic_introduction",
                    "The introduction largely repeats the hook. Move it forward instead.",
                    "warning",
                )
            )
    return issues


def _check_summary(content: PlatformText, transcript: str) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    summary = content.video_summary

    if not summary.opening.strip():
        issues.append(_issue("required_fields", "video_summary_opening", "The summary opening is missing."))
    elif not re.search(r"in this video", summary.opening, re.IGNORECASE):
        issues.append(
            _issue(
                "summary_accuracy",
                "video_summary_opening",
                "The summary should open naturally with wording like "
                "'In this video, you learned...'.",
                "warning",
            )
        )

    takeaways = [t for t in summary.key_takeaways if t.strip()]
    if len(takeaways) < 3 or len(takeaways) > 5:
        issues.append(
            _issue(
                "paragraph_bullet_balance",
                "key_takeaways",
                f"There are {len(takeaways)} takeaways. There must be 3 to 5.",
            )
        )

    # The summary must read as one continuous passage, so the opening has to run
    # into the bullets rather than closing itself off.
    opening = summary.opening.strip()
    if opening and takeaways and not opening.endswith((":", "—", "-")):
        issues.append(
            _issue(
                "summary_cohesion",
                "video_summary_opening",
                "The summary opening ends as a closed thought. It should lead straight "
                "into the bullets — end it on a colon or a lead-in so the summary reads "
                "as one passage.",
                "warning",
            )
        )

    closing = summary.closing.strip()
    if not closing:
        issues.append(
            _issue(
                "paragraph_bullet_balance",
                "video_summary_closing",
                "The summary closing paragraph is missing — without it the post-video "
                "content is all bullets.",
            )
        )
    elif closing.startswith(("-", "*", "•")):
        issues.append(
            _issue(
                "paragraph_bullet_balance",
                "video_summary_closing",
                "The summary closing is formatted as bullets. It must be prose.",
            )
        )
    else:
        restart = _RESTART_OPENER.match(closing)
        if restart:
            issues.append(
                _issue(
                    "summary_cohesion",
                    "video_summary_closing",
                    f"The closing starts with \"{restart.group(0).strip()}\", which reads "
                    "as a new section. It should pick the thread back up mid-thought.",
                )
            )
        # It should say what the bullets add up to, not repeat the opening.
        open_words, close_words = _content_words(opening), _content_words(closing)
        if open_words and close_words:
            overlap = len(open_words & close_words) / len(close_words)
            if overlap > 0.7:
                issues.append(
                    _issue(
                        "summary_cohesion",
                        "video_summary_closing",
                        "The closing largely repeats the summary opening. It should say "
                        "what the takeaways add up to instead.",
                        "warning",
                    )
                )

    # Transcript grounding: the summary's substantive vocabulary should mostly
    # appear in the transcript.
    transcript_words = _content_words(transcript)
    if transcript_words:
        summary_text = " ".join([summary.opening, *takeaways, summary.closing])
        summary_words = _content_words(summary_text)
        if summary_words:
            grounded = len(summary_words & transcript_words) / len(summary_words)
            # A good summary paraphrases, so overlap sits well below 100%. These
            # thresholds are tuned to catch a summary about the wrong subject,
            # not to penalise ordinary rewording.
            if grounded < 0.25:
                issues.append(
                    _issue(
                        "transcript_grounding",
                        "video_summary",
                        f"Only {grounded:.0%} of the summary's key terms appear in the "
                        "transcript. It may be describing content the video does not cover.",
                    )
                )
            elif grounded < 0.40:
                issues.append(
                    _issue(
                        "transcript_grounding",
                        "video_summary",
                        f"Only {grounded:.0%} of the summary's key terms appear in the "
                        "transcript. Check it against the video.",
                        "warning",
                    )
                )

    if _FABRICATION_MARKERS.search(" ".join([summary.opening, *takeaways, summary.closing])):
        stat_text = " ".join([summary.opening, *takeaways, summary.closing])
        for match in _FABRICATION_MARKERS.finditer(stat_text):
            token = match.group(0).strip()
            if token.lower() not in transcript.lower():
                issues.append(
                    _issue(
                        "transcript_grounding",
                        "video_summary",
                        f"The summary contains '{token}', which does not appear in the "
                        "transcript. Remove unsupported claims.",
                    )
                )
                break
    return issues


def _check_closing(content: PlatformText, options: ContentOptions) -> list[ValidationIssue]:
    text = (content.next_topic_transition or "").strip()
    if not text:
        return [
            _issue("closing_availability", "next_topic_transition", "The closing transition is missing.")
        ]

    expected = f"Next, you will explore {options.next_topic_or_placeholder}"
    if expected.lower().rstrip(".") not in text.lower():
        return [
            _issue(
                "closing_availability",
                "next_topic_transition",
                f'The closing must contain "{expected}."',
            )
        ]
    return []


def _check_required_fields(content: PlatformText) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    if not content.hook_candidates:
        issues.append(
            _issue("required_fields", "hook_candidates", "No hook candidates were produced.", "warning")
        )
    if content.image is not None and content.image.enabled and not content.image.source:
        issues.append(
            _issue("required_fields", "image", "The image is enabled but has no source.", "warning")
        )
    return issues


# --- entry point -----------------------------------------------------------


def validate_content(
    content: PlatformText, options: ContentOptions, transcript: str
) -> ValidationReport:
    issues: list[ValidationIssue] = []
    issues += _check_required_fields(content)
    issues += _check_language(content)
    issues += _check_hook(content)
    issues += _check_hook_independence(content, transcript)
    issues += _check_connector(content)
    issues += _check_introduction(content)
    issues += _check_summary(content, transcript)
    issues += _check_closing(content, options)

    return ValidationReport(
        passed=not any(i.severity == "error" for i in issues),
        issues=issues,
    )


def repair_instructions(report: ValidationReport) -> list[str]:
    """The error-level issues, phrased for the repair prompt."""
    return [f"[{i.section or 'content'}] {i.message}" for i in report.errors]
