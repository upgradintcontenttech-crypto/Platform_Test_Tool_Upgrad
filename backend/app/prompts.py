"""Prompt construction for every generation step.

Section references in comments point at the PRD.
"""

from __future__ import annotations

import json

from .models import (
    ContentOptions,
    HookCandidate,
    PlatformText,
    TranscriptAnalysis,
)

# ---------------------------------------------------------------------------
# Shared rules (section 15)
# ---------------------------------------------------------------------------

CONTENT_RULES = """\
NON-NEGOTIABLE CONTENT RULES
1. Address the reader directly as "you". Never write "the learner", "learners",
   "students", "participants", "users" or "the audience".
2. Call the content a "video". Never "session", "module", "lesson recording",
   "webinar", "training" or "course".
3. Never write phrases like "this session talks about", "in this session",
   "this module covers".
4. Post-video content must mix paragraphs and bullets. Never all bullets, never
   one heavy block of text.
5. Never reveal every key concept before the video. Pre-video text creates
   interest; it does not replace watching.
6. Never use a textbook definition as a hook.
7. Never fabricate quotes, facts, statistics, names, dates or sources. If a
   claim is not in the transcript and not backed by a research result with a
   real source URL, do not make the claim.
8. Never include information the transcript does not support.
9. The hook, connector and topic introduction must not repeat each other. Each
   moves the reader forward.
10. Write plainly. No em dashes as decoration, no "delve", "unlock",
    "in today's fast-paced world", no hype openers.
"""

JSON_ONLY = (
    "Return ONLY a single JSON object. No markdown fences, no commentary "
    "before or after, no trailing text."
)


def _clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    head = text[: int(limit * 0.7)]
    tail = text[-int(limit * 0.25) :]
    return f"{head}\n\n[...transcript truncated for length...]\n\n{tail}"


def _context_block(options: ContentOptions, analysis: TranscriptAnalysis | None) -> str:
    lines = [
        f"Video title: {options.video_title.strip() or '(not supplied)'}",
        f"Learner level: {options.learner_level}",
        f"Next topic: {options.next_topic_or_placeholder}",
    ]
    if options.preferred_hook_type.strip():
        lines.append(f"Preferred hook type: {options.preferred_hook_type.strip()}")
    if options.additional_instructions.strip():
        lines.append(f"Additional instructions from the author: {options.additional_instructions.strip()}")
    if options.image.enabled and options.image.caption.strip():
        lines.append(
            f"An image will be placed {options.image.placement.replace('_', ' ')}; "
            f"its caption is: {options.image.caption.strip()}"
        )
    if analysis is not None:
        lines.append(
            "Transcript analysis (already produced, use it):\n"
            + json.dumps(analysis.model_dump(), indent=2)
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Step 1 — transcript analysis (section 7)
# ---------------------------------------------------------------------------

ANALYSIS_SYSTEM = f"""\
You analyse video transcripts so that engaging learning content can be written
around the video. You are precise and you never invent material that is not in
the transcript.

{JSON_ONLY}
"""


def analysis_prompt(transcript: str, options: ContentOptions, limit: int) -> str:
    return f"""\
Analyse the transcript below.

{_context_block(options, None)}

Return exactly this JSON shape:
{{
  "main_topic": "one short sentence naming what the video is actually about",
  "core_question": "the question this video answers, phrased as a question",
  "learner_level": "your read of the level this transcript is pitched at",
  "key_concepts": ["3-8 concepts actually taught in the transcript"],
  "important_takeaways": ["3-6 things someone would leave knowing"],
  "interesting_tensions": ["trade-offs, surprises or contradictions worth using in a hook"],
  "common_misconceptions": ["beliefs a newcomer holds that this video corrects"],
  "real_world_connections": ["concrete places this shows up in practice"],
  "possible_hook_directions": ["4-8 short angles a hook could take, no full hooks yet"]
}}

Every array may be empty if the transcript genuinely offers nothing, but do not
pad with generic filler. Ground everything in the transcript.

TRANSCRIPT
\"\"\"
{_clip(transcript, limit)}
\"\"\"
"""


# ---------------------------------------------------------------------------
# Step 2 — hook generation with optional research tool (sections 8-10)
# ---------------------------------------------------------------------------

HOOK_INDEPENDENCE = """\
THE HOOK IS ABOUT THE SUBJECT, NOT ABOUT THE VIDEO

Read the transcript to work out what the video actually teaches. Then write the
hook about THAT SUBJECT as it exists in the world — not about the video's
version of it.

The transcript's own illustrations belong to the video. They are how the video
earns its point, and the reader should meet them there for the first time. Do
not lift them.

Specifically, do NOT reuse from the transcript:
- its worked examples, scenarios or case studies
- its numbers, figures, amounts, rates or percentages
- its analogies and comparisons
- its distinctive phrasing or turns of phrase
- the order it introduces ideas in

DO use the transcript for:
- what the subject is
- the core question the subject answers
- why the subject is worth a reader's attention
- which misconceptions or tensions surround it

The right instinct: if the video explains a mechanism using one particular
worked example, your hook should make the reader curious about the MECHANISM,
reaching for a different situation, a different angle, or no example at all.
When the reader then hits the video's example, it should feel like a payoff, not
a repeat.

A useful check: could this hook have been written by someone who knew the topic
well but had never seen this specific video? If not, it is too close to the
transcript.
"""

HOOK_BAR = """\
WHAT MAKES A HOOK GOOD

A strong hook introduces the topic through a surprising fact, a relatable
question, or a compelling idea that immediately creates curiosity. It is simple
enough for a beginner to follow, and has enough substance that a graduate-level
reader does not feel talked down to.

It is SHORT. One or two sentences, 10-30 words. If it runs past 35 words it has
stopped being a hook and started being an introduction.

The test: someone skimming stops and reads on. If a hook could sit on top of any
other article about this subject, it is too generic to use.

WHAT MAKES A HOOK BORING — do not do these
- Throat-clearing openers: "Have you ever wondered...", "Imagine a world
  where...", "In today's world...", "Picture this..."
- Announcing the topic instead of provoking interest: "Compound interest is an
  important concept in personal finance."
- A definition dressed up as a question: "What is compound interest?"
- Vague stakes: "This can have a big impact on your future."
- Generic superlatives: "one of the most powerful forces", "a game changer"
- Restating the video title
- Two sentences where one does the work
- Recapping the video's own example back at the reader before they watch it

Concrete beats abstract. A specific number, a specific situation or a specific
contradiction outperforms a general claim every time.
"""

HOOK_SYSTEM = f"""\
You write opening hooks for learning content that sits above an existing video.

{HOOK_INDEPENDENCE}

{HOOK_BAR}

HARD RULE ON FACTS: a quote, statistic or factual claim may only appear in a
hook if a research result gave you a real source URL. If you have no URL, do not
make the claim — use a transcript-based angle instead. Never invent a source, a
URL, a publication, a date, a speaker or a number.

{CONTENT_RULES}
"""

RESEARCH_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "research_hook",
        "description": (
            "Find verified facts, quotes, statistics, examples or image references "
            "that can support a learning-content hook. Returns sources with URLs. "
            "Only call this when external grounding genuinely strengthens the hook."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "topic": {
                    "type": "string",
                    "description": "The subject to research, in plain language.",
                },
                "hook_type": {
                    "type": "string",
                    "enum": ["fact", "quote", "statistic", "example", "image"],
                    "description": "The kind of material you need back.",
                },
                "search_context": {
                    "type": "string",
                    "description": "What angle you are after and why, to steer the search.",
                },
                "learner_level": {
                    "type": "string",
                    "description": "Who the content is for, e.g. 'General learner'.",
                },
                "preferred_source_type": {
                    "type": "string",
                    "description": (
                        "Optional preference, e.g. 'peer-reviewed', 'government statistics', "
                        "'industry report', 'reputable news'."
                    ),
                },
            },
            "required": ["topic", "hook_type", "search_context", "learner_level"],
        },
    },
}


def _avoid_block(avoid: list[str] | None) -> str:
    listed = "\n".join(f"- {a.strip()}" for a in (avoid or []) if a.strip())
    if not listed:
        return ""
    return (
        "\nThe reader has already seen these hooks. Do not repeat them, rephrase "
        f"them, or reuse their angle:\n{listed}\n"
    )


# --- Pass 1: draft from the transcript, and say what would make it better ---

DRAFT_SYSTEM = f"""\
You draft opening hooks for learning content, then identify what external
evidence would make them land harder.

{HOOK_INDEPENDENCE}

{HOOK_BAR}

{CONTENT_RULES}

{JSON_ONLY}
"""


def hook_draft_prompt(
    transcript: str,
    options: ContentOptions,
    analysis: TranscriptAnalysis | None,
    limit: int,
    count: int = 3,
    avoid: list[str] | None = None,
) -> str:
    subject = ""
    if analysis is not None and analysis.main_topic:
        subject = (
            "\nTHE SUBJECT YOU ARE WRITING ABOUT\n"
            f"  topic: {analysis.main_topic}\n"
            f"  the question it answers: {analysis.core_question}\n"
        )

    return f"""\
Three jobs, in order.

JOB 1 — Name the subject.
State in one sentence what this video teaches, at the level of the idea rather
than the level of its examples. That subject is what your hooks are about.
{subject}
JOB 2 — Draft {count + 1} hook angles about that subject.
Write for a reader who has watched nothing and does not know this video exists.
Reach OUTSIDE the transcript for your material: a different situation, a
different framing, a consequence the reader has felt themselves, a question they
would actually ask, a widely held belief that turns out to be wrong.

Do not reuse the transcript's worked examples, its numbers, its analogies or its
phrasing. If a draft only works because you read this particular transcript,
it is the wrong draft — replace it.

Each takes a genuinely different approach. Not {count + 1} phrasings of one
idea. Keep every draft to 10-30 words.

JOB 3 — Propose 2 or 3 web searches that could make a hook more interesting
than anything you can write unaided.
Search the SUBJECT as it exists in the world, not this video's treatment of it.
Good searches look for: a concrete number that surprises, a real incident or
case, a named person's specific claim, a recent development, a scale comparison.
Weak searches look for: definitions, general background, "importance of X", or
anything the transcript already covers. Do not propose those.
Write each query the way you would type it into a search engine — keywords, not
a sentence.

{_context_block(options, analysis)}
{_avoid_block(avoid)}
Shape:
{{
  "subject": "one sentence naming what this teaches, free of the video's examples",
  "draft_hooks": [
    {{
      "angle": "two or three words naming the approach",
      "type": "question | fact | statistic | scenario | analogy | misconception | challenge | example",
      "content": "the drafted hook, 10-30 words",
      "borrowed_from_transcript": false
    }}
  ],
  "research_queries": [
    {{
      "query": "search engine keywords",
      "hook_type": "fact | quote | statistic | example | image",
      "why": "the specific thing you hope to find and how it would sharpen a hook"
    }}
  ]
}}

Set `borrowed_from_transcript` to true if a draft leans on the transcript's own
example, numbers or phrasing. Be honest — drafts marked true are discarded, so
it is better to write one that does not need the flag.

TRANSCRIPT — read this to understand the subject. It is reference material, not
source material for your hooks.
\"\"\"
{_clip(transcript, limit)}
\"\"\"
"""


# --- Pass 2: upgrade the drafts using whatever the search found -------------

FINALIZE_SYSTEM = HOOK_SYSTEM


def hook_finalize_prompt(
    transcript: str,
    options: ContentOptions,
    analysis: TranscriptAnalysis | None,
    drafts: list[dict[str, str]],
    research: list[dict[str, object]],
    limit: int,
    count: int = 3,
    avoid: list[str] | None = None,
    subject: str = "",
) -> str:
    drafts_block = (
        json.dumps(drafts, indent=2) if drafts else "(no drafts — write from scratch)"
    )
    subject_block = (
        f"\nTHE SUBJECT THESE HOOKS ARE ABOUT\n{subject.strip()}\n"
        if subject.strip()
        else ""
    )

    if research:
        research_block = f"""\
RESEARCH RESULTS
Each `content` field is raw text pulled from the source page, not a ready-made
claim. Read it and decide, honestly, whether anything in it is genuinely more
interesting than the drafts.

{json.dumps(research, indent=2)}

Use a result ONLY if it beats the draft. A specific number, a real case or a
named person's claim usually wins. Vague corroboration of something the reader
would already assume does not — in that case keep the transcript-based draft.
Do not force a source in just because one is available.

When you do use one:
- copy `source_url`, `source_title`, `publisher` and `publication_date` verbatim
- put the claim you extracted in `source.content`
- if you quote wording, copy it into `source.exact_quote` exactly as it appears
- if the page text does not actually support the claim, drop it
"""
    else:
        research_block = (
            "RESEARCH RESULTS\n"
            "The search returned nothing usable. Build all candidates from the "
            "transcript and make them sharp on their own. Do not state any "
            "external fact, figure or quote.\n"
        )

    return f"""\
Produce the final {count} hook candidate{'s' if count != 1 else ''}.
{subject_block}
{_context_block(options, analysis)}
{_avoid_block(avoid)}
YOUR EARLIER DRAFTS
{drafts_block}

{research_block}

Build the final {count} by taking the strongest angles and tightening them.
Upgrade a draft where the research genuinely improves it; keep it as-is where it
does not. The {count} must differ in both angle and format.

Run two checks on each one before you commit to it.

1. The boring check. If it opens with throat-clearing, announces the topic, or
   could sit on top of any other article about this subject, rewrite it.

2. The independence check. Could someone who knows this subject well, but has
   never seen this particular video, have written this hook? If the answer is
   no — because it reuses the transcript's example, its numbers, its analogy or
   its phrasing — rewrite it using something from outside the transcript. The
   video's own illustrations must stay unspent so they still land when the
   reader reaches them.

Score each 0-100 on: relevance 25, curiosity 20, originality 15,
connector_potential 15, clarity 10, accuracy 10, spoiler_control 5.
`score` is the weighted total. Score honestly — a generic hook should score low.

{JSON_ONLY}

Shape:
{{
  "hook_candidates": [
    {{
      "id": "hook_1",
      "type": "question | fact | quote | statistic | scenario | analogy | misconception | challenge | example | image",
      "content": "the hook itself, 10-30 words, written for the reader",
      "score": 0,
      "score_reason": "one sentence on why it scored that way",
      "scores": {{
        "relevance": 0, "curiosity": 0, "originality": 0,
        "connector_potential": 0, "clarity": 0, "accuracy": 0, "spoiler_control": 0
      }},
      "source": null
    }}
  ],
  "recommended_hook_id": "hook_1"
}}

TRANSCRIPT
\"\"\"
{_clip(transcript, limit)}
\"\"\"
"""


# ---------------------------------------------------------------------------
# Step 3 — connector, introduction, summary, closing (section 6)
# ---------------------------------------------------------------------------

CONTENT_SYSTEM = f"""\
You write the platform text that wraps around an existing learning video:
a connector, a topic introduction, a post-video summary and a closing
transition. The hook is already chosen.

{CONTENT_RULES}

{JSON_ONLY}
"""


def content_prompt(
    transcript: str,
    options: ContentOptions,
    analysis: TranscriptAnalysis | None,
    hook_text: str,
    hook_source_note: str,
    limit: int,
) -> str:
    next_topic = options.next_topic_or_placeholder
    return f"""\
{_context_block(options, analysis)}

THE CHOSEN HOOK (already written, do not rewrite it):
\"\"\"
{hook_text.strip()}
\"\"\"
{hook_source_note}

Write the remaining sections.

CONNECTOR — exactly 2 or 3 sentences. Bridge the hook to the topic. Show why the
hook matters here, then move into the subject. Do not restate the hook and do
not explain the topic.

TOPIC INTRODUCTION — 2 to 4 sentences, before the video. Give just enough
context to make the video worth watching. Create interest. Do not list every
concept, do not state the video's conclusions, and do not make watching optional.

VIDEO SUMMARY — comes after the video and reinforces what was covered.

Write it as ONE continuous passage that happens to have bullets in the middle of
it, not as three separate blocks. A reader should be able to read straight
through it without feeling the joins. You are still returning three fields,
because they are edited separately, but they must compose into one flowing piece.

  opening: 2-3 sentences starting naturally with wording like "In this video,
    you learned...". The LAST sentence must run directly into the bullets — end
    it on a colon or a lead-in such as "...which comes down to a few things:" or
    "...and the reasons matter:". Do not end it as a closed thought.

  key_takeaways: 3 to 5 bullets that continue that sentence rather than
    restarting. Each is one line, grammatically parallel with the others, no
    sub-bullets and no terminal full stops unless a bullet is a full sentence.

  closing: 2-3 sentences that pick the thread back up and carry it forward.
    Start mid-thought — "Taken together...", "That last point is why...",
    "In practice this means..." — never with "In summary", "To conclude", "In
    this video" or anything that reads as a fresh section. It must not restate
    the opening or re-list the bullets. It says what the bullets add up to.

Lean on the bullets — they should carry the substance — but the prose on either
side has to be doing real work, not acting as a wrapper. Never all bullets,
never one heavy block.

NEXT TOPIC TRANSITION — one or two sentences ending the current topic and
introducing what comes next. It must contain the sentence:
"Next, you will explore {next_topic}."
(Use that exact wording for the placeholder if the next topic was not supplied.)

Shape:
{{
  "connector": "",
  "topic_introduction": "",
  "video_summary": {{
    "opening": "",
    "key_takeaways": ["", "", ""],
    "closing": ""
  }},
  "next_topic_transition": ""
}}

TRANSCRIPT
\"\"\"
{_clip(transcript, limit)}
\"\"\"
"""


# ---------------------------------------------------------------------------
# Step 4 — section-level regeneration (section 12.4)
# ---------------------------------------------------------------------------

SECTION_SYSTEM = f"""\
You revise one section of existing learning-platform text. You change only the
section you are asked for and you keep it consistent with everything around it.

{CONTENT_RULES}

{JSON_ONLY}
"""

_SECTION_BRIEF = {
    "hook": (
        "The opening hook. One or two sentences, 10-30 words. A surprising fact, a "
        "relatable question or a compelling idea that creates curiosity immediately. "
        "Simple enough for a beginner, substantial enough for a graduate-level reader. "
        "It is about the SUBJECT, not about the video: do not reuse the transcript's "
        "worked examples, figures, analogies or phrasing — those belong to the video and "
        "must still land when the reader gets there. Reach outside the transcript for "
        "your material. Never a textbook definition, never a throat-clearing opener like "
        "'Have you ever wondered', never a restatement of the video title. If the current "
        "hook cites a source, keep that source's claim intact or drop the claim entirely "
        "— never alter a quoted fact or invent a new one."
    ),
    "connector": (
        "The bridge between the hook and the topic introduction. Exactly 2 or 3 "
        "sentences. Does not repeat the hook, does not explain the topic."
    ),
    "topic_introduction": (
        "The pre-video introduction. 2-4 sentences. Enough context to make the video "
        "worth watching, without revealing every concept or the conclusions."
    ),
    "video_summary": (
        "The entire post-video summary, written as ONE continuous passage: an opening "
        "that runs into the bullets, 3-5 bullets that continue that sentence, then a "
        "closing that picks the thread back up mid-thought. The opening starts naturally "
        "with wording like 'In this video, you learned...' and ends on a colon or lead-in "
        "rather than as a closed thought. The closing never starts with 'In summary', 'To "
        "conclude' or 'In this video', and says what the bullets add up to instead of "
        "restating them. Lean on the bullets for substance, but the prose on either side "
        "must do real work."
    ),
    "video_summary_opening": (
        "The opening of the post-video summary. 2-3 sentences starting naturally with "
        "wording like 'In this video, you learned...'. Its last sentence must run "
        "directly into the bullets that follow — end on a colon or a lead-in, not as a "
        "closed thought, because the summary reads as one continuous passage."
    ),
    "key_takeaways": (
        "The bullets inside the post-video summary. 3-5 one-line takeaways grounded in "
        "the transcript, grammatically parallel, continuing the sentence that introduces "
        "them rather than restarting."
    ),
    "video_summary_closing": (
        "The end of the post-video summary. 2-3 sentences that pick the thread back up "
        "and say what the bullets add up to. It must start mid-thought — never with 'In "
        "summary', 'To conclude' or 'In this video' — because it continues one passage "
        "rather than opening a new section. Prose, not bullets, and not a restatement of "
        "the opening."
    ),
    "next_topic_transition": (
        "The closing transition. 1-2 sentences that must contain "
        '"Next, you will explore {next_topic}."'
    ),
}

_ACTION_BRIEF = {
    "regenerate": "Write a genuinely different version. Change the angle, not just the words.",
    "shorten": "Keep the meaning and make it noticeably tighter. Cut hedging and repetition.",
    "improve": "Keep the angle and length roughly the same. Sharpen the wording and rhythm.",
}


def section_prompt(
    transcript: str,
    options: ContentOptions,
    content: PlatformText,
    section: str,
    action: str,
    instructions: str,
    limit: int,
) -> str:
    brief = _SECTION_BRIEF[section].format(next_topic=options.next_topic_or_placeholder)
    current: object
    if section == "video_summary":
        current = content.video_summary.model_dump()
        shape = '{"opening": "", "key_takeaways": ["", "", ""], "closing": ""}'
    elif section == "key_takeaways":
        current = content.video_summary.key_takeaways
        shape = '{"items": ["", "", ""]}'
    else:
        current = {
            "hook": content.hook,
            "connector": content.connector,
            "topic_introduction": content.topic_introduction,
            "video_summary_opening": content.video_summary.opening,
            "video_summary_closing": content.video_summary.closing,
            "next_topic_transition": content.next_topic_transition,
        }[section]
        shape = '{"text": ""}'

    surrounding = {
        "hook": content.hook,
        "connector": content.connector,
        "topic_introduction": content.topic_introduction,
        "video_summary": content.video_summary.model_dump(),
        "next_topic_transition": content.next_topic_transition,
    }
    extra = f"\nAuthor's instruction for this revision: {instructions.strip()}\n" if instructions.strip() else ""

    return f"""\
{_context_block(options, content.transcript_analysis)}

Revise ONE section: `{section}`.
What this section is: {brief}
What to do: {_ACTION_BRIEF[action]}
{extra}
Current value of that section:
{json.dumps(current, indent=2)}

The surrounding content, for consistency (do not rewrite any of it):
{json.dumps(surrounding, indent=2)}

Return exactly: {shape}

TRANSCRIPT
\"\"\"
{_clip(transcript, limit)}
\"\"\"
"""


# ---------------------------------------------------------------------------
# Step 5 — automatic repair (section 16)
# ---------------------------------------------------------------------------

REPAIR_SYSTEM = f"""\
You fix learning-platform text that failed automated validation. You make the
smallest change that clears every issue and you preserve the meaning, the facts
and the structure.

{CONTENT_RULES}

{JSON_ONLY}
"""


def repair_prompt(content: PlatformText, issues: list[str], options: ContentOptions) -> str:
    payload = {
        "hook": content.hook,
        "connector": content.connector,
        "topic_introduction": content.topic_introduction,
        "video_summary": content.video_summary.model_dump(),
        "next_topic_transition": content.next_topic_transition,
    }
    listed = "\n".join(f"- {issue}" for issue in issues)
    return f"""\
This content failed validation. Fix every issue below and change nothing else.

ISSUES
{listed}

Reminders that matter here:
- Address the reader as "you"; never "the learner", "students" or "participants".
- Call it a "video", never a "session".
- The connector is exactly 2 or 3 sentences.
- The hook stays short — one or two sentences, 10-30 words.
- The hook is about the subject, not about the video. It must not reuse the
  transcript's worked examples, figures, analogies or phrasing. If you have to
  replace borrowed material, reach for something outside the transcript rather
  than paraphrasing what was there.
- The video summary keeps all three parts and reads as one continuous passage:
  an opening that leads into the bullets, 3-5 bullets, then a closing that picks
  the thread back up without restarting or restating.
- The transition contains "Next, you will explore {options.next_topic_or_placeholder}."
- Do not add facts, statistics or quotes that were not already there.

CURRENT CONTENT
{json.dumps(payload, indent=2)}

Return the corrected content in the same shape:
{{
  "hook": "",
  "connector": "",
  "topic_introduction": "",
  "video_summary": {{"opening": "", "key_takeaways": [], "closing": ""}},
  "next_topic_transition": ""
}}
"""


def hook_source_note(hook: HookCandidate | None) -> str:
    if hook is None or hook.source is None or not hook.source.has_valid_url:
        return ""
    src = hook.source
    return (
        "\nThe hook is grounded in this verified source. Do not contradict it and do "
        "not restate it in the connector:\n"
        f"  claim: {src.content or src.exact_quote}\n"
        f"  source: {src.source_title} ({src.publisher}) — {src.source_url}\n"
    )
