"""Generate ADK 2 Workflow vs Delegation PowerPoint decks."""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

OUT_DIR = Path(__file__).resolve().parent

NAVY = RGBColor(0x0F, 0x17, 0x2A)
SLATE = RGBColor(0x33, 0x41, 0x55)
MUTED = RGBColor(0x64, 0x74, 0x8B)
TEAL = RGBColor(0x0E, 0x74, 0x90)
ACCENT = RGBColor(0x0F, 0x76, 0x6E)
LIGHT = RGBColor(0xF8, 0xFA, 0xFC)
CYAN_BG = RGBColor(0xEC, 0xFE, 0xFF)
SLATE_BG = RGBColor(0xF1, 0xF5, 0xF9)


def style_run(run, text, *, size=18, bold=False, color=NAVY):
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = "Calibri"


def textbox(slide, left, top, width, height, text, *, size=18, bold=False, color=NAVY, align=PP_ALIGN.LEFT):
    shape = slide.shapes.add_textbox(left, top, width, height)
    tf = shape.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    style_run(p.add_run(), text, size=size, bold=bold, color=color)
    return shape


def bullets(slide, left, top, width, height, lines, *, size=16, color=SLATE):
    shape = slide.shapes.add_textbox(left, top, width, height)
    tf = shape.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(8)
        style_run(p.add_run(), line, size=size, color=color)
    return shape


def card(slide, left, top, width, height, fill=LIGHT):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    return shape


def title(slide, heading, subtitle=None):
    textbox(slide, Inches(0.6), Inches(0.35), Inches(12), Inches(0.55), heading, size=28, bold=True)
    if subtitle:
        textbox(slide, Inches(0.6), Inches(0.95), Inches(12), Inches(0.4), subtitle, size=14, color=MUTED)


def footer(slide, page: int, total: int):
    textbox(
        slide,
        Inches(0.6),
        Inches(7.05),
        Inches(12),
        Inches(0.3),
        f"ADK 2.x · Workflow focus  ·  {page}/{total}",
        size=11,
        color=MUTED,
    )


def blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def accent_bar(slide):
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.18), Inches(7.5))
    bar.fill.solid()
    bar.fill.fore_color.rgb = TEAL
    bar.line.fill.background()


def build_main() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    slides = []

    s = blank(prs)
    accent_bar(s)
    textbox(s, Inches(0.8), Inches(2.2), Inches(11.5), Inches(0.9), "ADK 2.x Coordination Models", size=36, bold=True)
    textbox(
        s,
        Inches(0.8),
        Inches(3.2),
        Inches(11.5),
        Inches(1.2),
        "Workflow graphs vs Agent delegation\nWhy they are separate — and why we focus on Workflow now",
        size=18,
        color=MUTED,
    )
    textbox(s, Inches(0.8), Inches(5.3), Inches(11.5), Inches(0.4), "Atenxion Research  ·  google-adk-2.0", size=14, color=MUTED)
    slides.append(s)

    s = blank(prs)
    title(s, "Agenda")
    bullets(
        s,
        Inches(0.8),
        Inches(1.6),
        Inches(11.5),
        Inches(4.8),
        [
            "1. What changed from ADK 1 to ADK 2",
            "2. Two coordination models that still exist",
            "3. Why they are no longer mixable",
            "4. Workflow canvas: what we are building toward",
            "5. Mapping Atenxion canvas nodes → Workflow patterns",
            "6. Research artifacts and recommended messaging",
        ],
        size=18,
    )
    slides.append(s)

    s = blank(prs)
    title(s, "The shift from ADK 1 → ADK 2", "Nesting wrappers vs explicit graphs")
    card(s, Inches(0.6), Inches(1.55), Inches(5.8), Inches(4.7), LIGHT)
    card(s, Inches(6.9), Inches(1.55), Inches(5.8), Inches(4.7), LIGHT)
    textbox(s, Inches(0.9), Inches(1.8), Inches(5.2), Inches(0.4), "ADK 1 (Atenxion freeflow)", size=18, bold=True, color=TEAL)
    bullets(
        s,
        Inches(0.9),
        Inches(2.4),
        Inches(5.2),
        Inches(3.5),
        [
            "default → Sequential / Parallel wrap",
            "delegator → children in sub_agents",
            "LLM transfer into Sequential / Parallel / Loop",
            "One nested agent tree",
        ],
        size=15,
    )
    textbox(s, Inches(7.2), Inches(1.8), Inches(5.2), Inches(0.4), "ADK 2.x", size=18, bold=True, color=ACCENT)
    bullets(
        s,
        Inches(7.2),
        Inches(2.4),
        Inches(5.2),
        Inches(3.5),
        [
            "Workflow = graph of nodes + edges",
            "Routes via Event(route=…)",
            "HITL via RequestInput",
            "Delegation = separate chat-root model",
        ],
        size=15,
    )
    slides.append(s)

    s = blank(prs)
    title(s, "Two models still exist in ADK 2.x", "Same product surface — different runtime ownership")
    card(s, Inches(0.6), Inches(1.5), Inches(5.9), Inches(4.9), CYAN_BG)
    card(s, Inches(6.85), Inches(1.5), Inches(5.9), Inches(4.9), SLATE_BG)
    textbox(s, Inches(0.9), Inches(1.7), Inches(5.3), Inches(0.3), "CURRENT FOCUS", size=11, bold=True, color=ACCENT)
    textbox(s, Inches(0.9), Inches(2.05), Inches(5.3), Inches(0.45), "Workflow graph", size=22, bold=True)
    bullets(
        s,
        Inches(0.9),
        Inches(2.65),
        Inches(5.3),
        Inches(3.4),
        [
            "Root is a Workflow",
            "Agent = LLM step (usually single_turn)",
            "Control flow = edges / routers / loops",
            "Pause = RequestInput, then continue or route",
            "Nested pipelines = nested Workflow nodes",
        ],
        size=15,
    )
    textbox(s, Inches(7.15), Inches(1.7), Inches(5.3), Inches(0.3), "OUT OF SCOPE (for now)", size=11, bold=True, color=MUTED)
    textbox(s, Inches(7.15), Inches(2.05), Inches(5.3), Inches(0.45), "Agent delegation", size=22, bold=True)
    bullets(
        s,
        Inches(7.15),
        Inches(2.65),
        Inches(5.3),
        Inches(3.4),
        [
            "Root is an Agent (chat coordinator)",
            "Children live in sub_agents",
            "LLM decides transfer / request_task",
            "task/single_turn usually return to parent",
            "Not what the Workflow canvas edits",
        ],
        size=15,
    )
    slides.append(s)

    s = blank(prs)
    title(s, "They are not mixable like ADK 1", "Critical constraint for Atenxion migration")
    bullets(
        s,
        Inches(0.8),
        Inches(1.55),
        Inches(11.5),
        Inches(5.0),
        [
            "Workflow cannot sit in LlmAgent.sub_agents (ADK 2.6 rejects it).",
            "mode=chat mid-Workflow does not advance the graph (no finish_task).",
            "Workflow-as-tool (NodeTool) is call-and-return — not ADK 1 go-through transfer.",
            "Deprecated Sequential/Parallel can still be sub_agents temporarily — do not design on that.",
            "Therefore: canvas “delegator → specialists” becomes Workflow routing, not sub_agents nesting.",
        ],
        size=17,
    )
    slides.append(s)

    s = blank(prs)
    title(s, "Same word, different meaning: “Agent”", "Disambiguate early with every audience")
    card(s, Inches(0.6), Inches(1.65), Inches(5.9), Inches(4.5), LIGHT)
    card(s, Inches(6.85), Inches(1.65), Inches(5.9), Inches(4.5), LIGHT)
    textbox(s, Inches(0.9), Inches(1.95), Inches(5.3), Inches(0.45), "On a Workflow canvas", size=18, bold=True, color=TEAL)
    bullets(
        s,
        Inches(0.9),
        Inches(2.55),
        Inches(5.3),
        Inches(3.2),
        [
            "An LLM step in a graph",
            "Default mode as a node: single_turn",
            "Handoff = next edge or Event(route=…)",
        ],
        size=16,
    )
    textbox(s, Inches(7.15), Inches(1.95), Inches(5.3), Inches(0.45), "In a delegation tree", size=18, bold=True, color=MUTED)
    bullets(
        s,
        Inches(7.15),
        Inches(2.55),
        Inches(5.3),
        Inches(3.2),
        [
            "A coordinator or specialist",
            "Linked via sub_agents",
            "Handoff = LLM transfer / task tool",
        ],
        size=16,
    )
    slides.append(s)

    s = blank(prs)
    title(s, "Atenxion canvas → Workflow patterns", "Focus of the translator / custom_web_app direction")
    rows = [
        ("default agent", "Agent node; successors = linear edges or fan-out + Join"),
        ("delegator", "Classifier / RequestInput → Event(route=…) → downstream"),
        ("ifelse", "Condition or structured field → route dict"),
        ("humanapproval", "RequestInput → approve / reject / revise routes"),
        ("agent-as-tool", "Separate call-return path (NodeTool) — not default delegator"),
    ]
    y = 1.5
    for left_t, right_t in rows:
        card(s, Inches(0.6), Inches(y), Inches(3.5), Inches(0.85), CYAN_BG)
        textbox(s, Inches(0.8), Inches(y + 0.25), Inches(3.1), Inches(0.45), left_t, size=14, bold=True, color=TEAL)
        textbox(s, Inches(4.35), Inches(y + 0.25), Inches(8.3), Inches(0.5), right_t, size=14, color=SLATE)
        y += 0.95
    slides.append(s)

    s = blank(prs)
    title(s, "Core Workflow pattern: pause → decide → route", "human_review family (also used for conversational “delegators”)")
    bullets(
        s,
        Inches(0.8),
        Inches(1.5),
        Inches(11.5),
        Inches(2.3),
        [
            "@node(rerun_on_resume=True) yields RequestInput when input is missing",
            "On resume: inspect answer → yield Event(route=…)",
            "Workflow edge map sends control to the chosen downstream node",
            "Optional: LLM classifier instead of / after human input (delegator lowering)",
        ],
        size=16,
    )
    card(s, Inches(0.8), Inches(4.1), Inches(11.7), Inches(2.2), LIGHT)
    textbox(
        s,
        Inches(1.1),
        Inches(4.35),
        Inches(11.1),
        Inches(1.7),
        "START → store_input → intent_router\n"
        "intent_router → { billing | technical | general }\n"
        "specialist chat loop: agent reply → RequestInput → continue / done",
        size=15,
        color=SLATE,
    )
    slides.append(s)

    s = blank(prs)
    title(s, "Research artifacts in google-adk-2.0", "What we can show today")
    bullets(
        s,
        Inches(0.8),
        Inches(1.55),
        Inches(11.5),
        Inches(4.8),
        [
            "translator/ — canvas / nested IR → Workflow compile (supply chain fixture)",
            "translator_spike_delegator/ — RequestInput + classifier + specialist chat loops",
            "supply_chain_from_canvas/ — compiled from freeflow JSON",
            "custom_web_app/ — Workflow canvas explorer (builder UI)",
            "Example freeflow JSONs: supply chain, travel, customer service (fixtures)",
        ],
        size=17,
    )
    slides.append(s)

    s = blank(prs)
    title(s, "Recommended messaging", "One sentence each audience should leave with")
    bullets(
        s,
        Inches(0.8),
        Inches(1.55),
        Inches(11.5),
        Inches(4.8),
        [
            "Product: “We’re redesigning freeflow around Workflow graphs, not LLM sub-agent trees.”",
            "Engineering: “Delegator nodes become routers + RequestInput, not sub_agents.”",
            "Design/UX: “The canvas is a Workflow editor; delegation trees are a different mode later.”",
            "Risk: “Trying to keep ADK 1 nesting semantics will fight the ADK 2 runtime.”",
        ],
        size=17,
    )
    slides.append(s)

    s = blank(prs)
    title(s, "Suggested next steps")
    bullets(
        s,
        Inches(0.8),
        Inches(1.55),
        Inches(11.5),
        Inches(4.8),
        [
            "Align stakeholders on Workflow-only scope for the freeflow rebuild",
            "Expand translator coverage: travel Intent Router, then customer service HITL",
            "Decide later whether delegation gets a separate product surface",
            "Keep demos on translator_spike_delegator + supply_chain_from_canvas",
        ],
        size=18,
    )
    slides.append(s)

    s = blank(prs)
    accent_bar(s)
    textbox(s, Inches(0.8), Inches(2.5), Inches(11.5), Inches(0.8), "Focus: Workflow.", size=36, bold=True)
    textbox(
        s,
        Inches(0.8),
        Inches(3.5),
        Inches(11.5),
        Inches(1.4),
        "Agent delegation still exists in ADK 2.x —\nbut it is a separate model, and not what we are building on the canvas right now.",
        size=18,
        color=MUTED,
    )
    slides.append(s)

    total = len(slides)
    for i, slide in enumerate(slides, start=1):
        if i not in (1, total):
            footer(slide, i, total)

    out = OUT_DIR / "ADK2_Workflow_vs_Delegation.pptx"
    prs.save(out)
    return out


def build_talk_track() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    s = blank(prs)
    accent_bar(s)
    textbox(s, Inches(0.8), Inches(2.5), Inches(11.5), Inches(0.8), "ADK 2 Workflow Focus", size=36, bold=True)
    textbox(s, Inches(0.8), Inches(3.5), Inches(11.5), Inches(0.5), "Quick talk track (6 slides)", size=18, color=MUTED)

    s = blank(prs)
    title(s, "The decision")
    bullets(
        s,
        Inches(0.8),
        Inches(1.7),
        Inches(11.5),
        Inches(4.5),
        [
            "Rebuild Atenxion freeflow on ADK 2 Workflow graphs.",
            "Do not rebuild ADK 1 delegator → Sequential/Parallel nesting.",
            "Agent delegation (root Agent + sub_agents) remains a separate track.",
        ],
        size=20,
    )

    s = blank(prs)
    title(s, "Why")
    bullets(
        s,
        Inches(0.8),
        Inches(1.7),
        Inches(11.5),
        Inches(4.5),
        [
            "Workflow and sub_agents are not mixable the ADK 1 way.",
            "Workflow-as-tool returns to the parent; graph routes go through.",
            "Chat mid-graph cannot advance Workflow edges cleanly.",
        ],
        size=20,
    )

    s = blank(prs)
    title(s, "What “delegator” becomes")
    bullets(
        s,
        Inches(0.8),
        Inches(1.7),
        Inches(11.5),
        Inches(4.5),
        [
            "RequestInput and/or classifier node",
            "Event(route=…)",
            "Downstream Workflow edge targets (agents or nested Workflows)",
        ],
        size=20,
    )

    s = blank(prs)
    title(s, "What to show")
    bullets(
        s,
        Inches(0.8),
        Inches(1.7),
        Inches(11.5),
        Inches(4.5),
        [
            "translator_spike_delegator — routing + HITL chat loops",
            "supply_chain_from_canvas — freeflow JSON → Workflow",
            "custom_web_app — Workflow canvas explorer",
        ],
        size=20,
    )

    s = blank(prs)
    title(s, "Ask of the room")
    bullets(
        s,
        Inches(0.8),
        Inches(1.7),
        Inches(11.5),
        Inches(4.5),
        [
            "Confirm Workflow-only scope for freeflow migration.",
            "Park delegation UX as a later, separate surface.",
            "Prioritize translator fixtures: travel → customer service.",
        ],
        size=20,
    )

    out = OUT_DIR / "ADK2_Workflow_Focus_TalkTrack.pptx"
    prs.save(out)
    return out


if __name__ == "__main__":
    main = build_main()
    short = build_talk_track()
    print(main)
    print(short)
