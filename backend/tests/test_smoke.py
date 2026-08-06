"""Offline smoke tests — no network, no credentials.

Run from the backend/ directory:
    python -m tests.test_smoke
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models import (  # noqa: E402
    ContentOptions,
    HookCandidate,
    ImageSpec,
    PlatformText,
    ResearchSource,
    TranscriptAnalysis,
    VideoSummary,
)
from app.services.docx_export import build_docx, safe_filename  # noqa: E402
from app.services.openrouter import extract_json  # noqa: E402
from app.services.transcript import clean_transcript, extract_from_upload  # noqa: E402
from app.services.validation import validate_content  # noqa: E402

TRANSCRIPT = """\
Compound interest is interest calculated on the initial principal and also on the
accumulated interest from previous periods. If you invest one thousand pounds at
five percent annual interest, after one year you have one thousand and fifty
pounds. In year two you earn interest on one thousand and fifty, not on one
thousand. That difference is small at first and enormous over decades. The three
things that drive the outcome are the rate, the frequency of compounding, and
above all the length of time your money stays invested. Starting early beats
contributing more later, which is why time in the market matters more than the
size of the contribution. Debt compounds the same way, which is why credit card
balances grow so quickly when you only pay the minimum.
"""


def good_content() -> PlatformText:
    return PlatformText(
        transcript_analysis=TranscriptAnalysis(
            main_topic="How compound interest grows money over time",
            core_question="Why does starting early matter more than investing more?",
            key_concepts=["compound interest", "principal", "compounding frequency", "time"],
        ),
        hook_candidates=[HookCandidate(id="hook_1", type="question", content="x", score=80)],
        selected_hook_id="hook_1",
        hook=(
            "Two people saved the same amount. One ended up with twice as much, "
            "for starting ten years earlier."
        ),
        connector=(
            "That gap does not come from picking better investments or earning more. "
            "It comes from a mechanism that quietly works in the background of every "
            "account you hold. Understanding it changes how you think about money you "
            "will not touch for years."
        ),
        topic_introduction=(
            "In the video ahead you will see how interest starts earning interest of its "
            "own, and why that shifts the outcome so sharply over long periods. You will "
            "also see the same mechanism working against you when it applies to debt."
        ),
        video_summary=VideoSummary(
            opening=(
                "In this video, you learned how compound interest builds on itself rather "
                "than on the principal alone. What decides the outcome comes down to a "
                "few things:"
            ),
            key_takeaways=[
                "Compound interest is calculated on the principal plus accumulated interest.",
                "Rate, compounding frequency and time all change the outcome.",
                "Time invested matters more than the size of each contribution.",
                "Debt compounds the same way, which is why balances grow quickly.",
            ],
            closing=(
                "Taken together, those points explain why the earlier money starts "
                "working, the less you have to contribute to reach the same place. The "
                "same logic explains why paying only the minimum on a card costs so much."
            ),
        ),
        next_topic_transition=(
            "You now have a working picture of how compounding shapes long-term outcomes. "
            "Next, you will explore inflation and real returns."
        ),
    )


def check(label: str, condition: bool, note: str = "") -> bool:
    mark = "PASS" if condition else "FAIL"
    print(f"  [{mark}] {label}{f' — {note}' if note and not condition else ''}")
    return condition


def main() -> int:
    failures = 0
    options = ContentOptions(
        video_title="Compound Interest",
        next_topic="inflation and real returns",
    )

    print("\nJSON extraction")
    failures += not check("plain object", extract_json('{"a": 1}')["a"] == 1)
    failures += not check("fenced object", extract_json('```json\n{"a": 2}\n```')["a"] == 2)
    failures += not check(
        "object with prose", extract_json('Sure!\n{"a": 3}\nHope that helps.')["a"] == 3
    )

    print("\nTranscript cleaning")
    vtt = "WEBVTT\n\n1\n00:00:01.000 --> 00:00:04.000\nHello there.\n\n2\n00:00:04.000 --> 00:00:06.000\nSecond line."
    cleaned = clean_transcript(vtt)
    failures += not check("strips VTT cues", cleaned == "Hello there.\nSecond line.", repr(cleaned))
    failures += not check(
        "reads .txt upload",
        len(extract_from_upload("t.txt", TRANSCRIPT.encode("utf-8"))) > 100,
    )
    try:
        extract_from_upload("t.pdf", b"x" * 200)
        failures += not check("rejects unsupported extension", False)
    except Exception as exc:  # noqa: BLE001
        failures += not check(
            "rejects unsupported extension", type(exc).__name__ == "UnsupportedFileError"
        )

    print("\nValidation — clean content")
    report = validate_content(good_content(), options, TRANSCRIPT)
    failures += not check("passes", report.passed, str([i.message for i in report.errors]))

    print("\nValidation — catches rule breaks")
    cases: list[tuple[str, PlatformText, str]] = []

    c = good_content()
    c.connector = "The learner will now see why this matters."
    cases.append(("third-person 'the learner'", c, "second_person"))

    c = good_content()
    c.topic_introduction = "This session covers the three drivers of growth."
    cases.append(("'session' terminology", c, "session_terminology"))

    c = good_content()
    c.connector = "One sentence only."
    cases.append(("connector sentence count", c, "connector_length"))

    c = good_content()
    c.video_summary.key_takeaways = ["only one"]
    cases.append(("takeaway count", c, "paragraph_bullet_balance"))

    c = good_content()
    c.video_summary.closing = ""
    cases.append(("missing closing paragraph", c, "paragraph_bullet_balance"))

    c = good_content()
    c.next_topic_transition = "That is all for now."
    cases.append(("missing next-topic sentence", c, "closing_availability"))

    c = good_content()
    c.hook = "A 2019 study found that 87% of savers underestimate compounding."
    cases.append(("unsourced statistic in hook", c, "source_availability"))

    c = good_content()
    c.hook = "Have you ever wondered how your savings actually grow over the years?"
    cases.append(("boring throat-clearing opener", c, "hook_originality"))

    # The transcript's own sentence, lifted into the hook.
    c = good_content()
    c.hook = (
        "In year two you earn interest on one thousand and fifty, not on one thousand."
    )
    cases.append(("hook lifts the transcript's wording", c, "hook_independence"))

    c = good_content()
    c.hook = "Most people think a 5 percent return is what decides where they end up."
    cases.append(("hook reuses the video's figure", c, "hook_independence"))

    c = good_content()
    c.hook = (
        "Compound interest is the process by which interest is calculated on the "
        "initial principal and also on the accumulated interest of previous periods, "
        "which means that over long horizons the total grows far faster than it would "
        "under simple interest alone."
    )
    cases.append(("hook too long to be a hook", c, "hook_length"))

    c = good_content()
    c.video_summary.closing = (
        "In summary, the earlier money starts working, the less you need to contribute."
    )
    cases.append(("closing restarts as a new section", c, "summary_cohesion"))

    c = good_content()
    c.video_summary.opening = (
        "In this video, you learned how compound interest builds on itself rather than "
        "on the principal alone. It is a powerful idea."
    )
    cases.append(("opening does not lead into bullets", c, "summary_cohesion"))

    c = good_content()
    c.hook_candidates = [
        HookCandidate(
            id="hook_1",
            content="x",
            source=ResearchSource(content="claim", source_url="not-a-url"),
        )
    ]
    cases.append(("researched hook without valid URL", c, "source_availability"))

    c = good_content()
    c.video_summary = VideoSummary(
        opening=(
            "In this video, you learned about photosynthesis, chloroplasts and the "
            "thylakoid membranes where light reactions occur."
        ),
        key_takeaways=[
            "Chlorophyll absorbs photons across specific wavelengths.",
            "The Calvin cycle fixes carbon dioxide into glucose.",
            "Stomata regulate gas exchange in vascular plants.",
        ],
        closing=(
            "Understanding chloroplast structure explains why leaf anatomy varies so "
            "widely between shade-tolerant and sun-loving species."
        ),
    )
    cases.append(("summary ungrounded in transcript", c, "transcript_grounding"))

    for label, content, expected in cases:
        report = validate_content(content, options, TRANSCRIPT)
        codes = {i.check for i in report.issues}
        failures += not check(label, expected in codes, f"got {sorted(codes)}")

    print("\nDefaults")
    failures += not check(
        "next-topic placeholder",
        ContentOptions().next_topic_or_placeholder == "[NEXT TOPIC]",
    )
    failures += not check(
        "learner-level default", ContentOptions(learner_level="  ").learner_level == "General learner"
    )

    print("\nWord export")
    content = good_content()
    content.image = ImageSpec(enabled=True, source_type="url", source="", placement="after_hook")
    data = build_docx(content, options)
    failures += not check("produces a .docx", data[:2] == b"PK" and len(data) > 5000)
    failures += not check("filename slug", safe_filename("Compound Interest!") == "compound-interest.docx")

    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    banned = ["Hook", "Connector", "Topic Introduction", "Video Summary", "Key Takeaways", "Closing"]
    present = [b for b in banned if f">{b}<" in xml]
    failures += not check("no internal headings in export", not present, str(present))
    failures += not check("contains the hook text", "starting ten years earlier" in xml)
    failures += not check("contains the video placeholder", "VIDEO" in xml)

    print("\nCredential hygiene")
    from app.errors import redact
    from app.models import Credentials

    creds = Credentials(openrouter_api_key="sk-or-v1-abcdef1234567890abcdef", tinyfish_api_key="tf_secret_key")
    failures += not check("credentials not in repr", "sk-or" not in repr(creds))
    failures += not check(
        "redact strips keys",
        "sk-or-v1-abcdef1234567890abcdef" not in redact("failed with key sk-or-v1-abcdef1234567890abcdef"),
    )

    print(f"\n{'ALL CHECKS PASSED' if failures == 0 else f'{failures} CHECK(S) FAILED'}\n")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
