"""A scripted provider with hand-written fixture content, for demos and README screenshots.

It recognises which structured output is being requested from the schema's property names
and returns realistic copy for the fictional Kestrel Data School brand. Anything without a
fixture falls through to the regular offline :class:`MockProvider`. It is not used by the
application itself.
"""

from __future__ import annotations

import json
from typing import Any, ClassVar

from amplora.llm.base import LLMResponse, Message, Role, ToolSpec, Usage
from amplora.llm.mock import MockProvider

STRATEGY = {
    "campaign_name": "Spring Cohort Launch",
    "big_idea": "Your first data project starts before your first lesson: every applicant builds a mini dashboard in a free taster evening.",
    "key_message": "Become job-ready in data in twelve weeks, with live mentors and a portfolio hiring managers actually read.",
    "proof_points": [
        "Live, mentor-led evening classes",
        "Portfolio of five reviewed projects",
        "Career coaching until you land a role",
        "Flexible payment plans",
    ],
    "audience_summary": "UK career changers aged 25 to 40 in admin, retail and finance roles who already use spreadsheets and want a structured, supported route into data.",
    "smart_objectives": [
        "Secure 120 completed applications for the spring cohort by the end of week six.",
        "Fill 300 taster evening seats with at least 45% attendance.",
        "Keep blended cost per application under £65 across paid channels.",
    ],
    "channels": [
        {
            "channel": "Google Search",
            "paid": True,
            "role": "Capture high-intent bootcamp and career change searches",
            "funnel_stage": "conversion",
            "estimated_cpa": 38,
        },
        {
            "channel": "Meta",
            "paid": True,
            "role": "Reach lookalikes of past learners with project-led creative",
            "funnel_stage": "consideration",
            "estimated_cpa": 52,
        },
        {
            "channel": "LinkedIn",
            "paid": True,
            "role": "Target analysts' managers and L&D for sponsored places",
            "funnel_stage": "consideration",
            "estimated_cpa": 110,
        },
        {
            "channel": "Instagram",
            "paid": False,
            "role": "Learner stories and project reels",
            "funnel_stage": "awareness",
            "estimated_cpa": None,
        },
        {
            "channel": "Email",
            "paid": False,
            "role": "Nurture taster sign-ups to application",
            "funnel_stage": "conversion",
            "estimated_cpa": None,
        },
    ],
    "phases": [
        {
            "name": "Tease and taster sign-ups",
            "start_week": 1,
            "end_week": 2,
            "focus": "Promote the free taster evening and collect leads.",
        },
        {
            "name": "Proof and consideration",
            "start_week": 3,
            "end_week": 4,
            "focus": "Alumni projects, mentor sessions and FAQ content.",
        },
        {
            "name": "Application push",
            "start_week": 5,
            "end_week": 6,
            "focus": "Deadline reminders, payment plan clarity and retargeting.",
        },
    ],
    "kpis": [
        {
            "metric": "Completed applications",
            "target": "120",
            "rationale": "Fills two cohorts of 24 at a 40% offer acceptance rate.",
        },
        {
            "metric": "Cost per application",
            "target": "Under £65",
            "rationale": "Keeps acquisition cost below 3% of course fee.",
        },
        {
            "metric": "Taster attendance rate",
            "target": "45%+",
            "rationale": "Attendees convert to applications at roughly three times the rate of non-attendees.",
        },
    ],
    "risks": [
        "Competitor January discounting",
        "Tracking gaps on LinkedIn conversions",
        "Creative fatigue on Meta after week three",
    ],
}

POSTS = {
    "posts": [
        {
            "platform": "linkedin",
            "format": "document carousel",
            "hook": "Most career changers learn data backwards.",
            "text": "Most career changers learn data backwards.\n\nThey collect certificates, then wonder why recruiters ask for a portfolio.\n\nOur spring cohort flips it: you build five real projects, reviewed by hiring managers, while mentors teach you SQL, Python and Power BI live in the evenings.\n\nCome to a free taster evening and build your first dashboard in 90 minutes.",
            "hashtags": ["DataAnalytics", "CareerChange", "KestrelData"],
            "visual_brief": "Carousel showing a learner's first dashboard evolving across five projects.",
        },
        {
            "platform": "instagram",
            "format": "reel",
            "hook": "From spreadsheets to SQL in twelve weeks.",
            "text": "From spreadsheets to SQL in twelve weeks. Priya was a retail planner. Now she builds the dashboards her old team relies on. Spring cohort applications are open; the taster evening is free.",
            "hashtags": ["DataAnalytics", "CareerChange", "LearnSQL", "WomenInData", "KestrelData"],
            "visual_brief": "Fast cut reel: spreadsheet, query editor, finished Power BI dashboard, mentor high five.",
        },
        {
            "platform": "x",
            "format": "text",
            "hook": "Five portfolio projects hiring managers actually open.",
            "text": "Five portfolio projects hiring managers actually open: a sales funnel, a churn model, a pricing test, a KPI dashboard and a data cleaning case study. Build all five with us this spring.",
            "hashtags": ["DataAnalytics"],
            "visual_brief": "Simple list graphic of the five projects.",
        },
    ]
}

EMAIL = {
    "subject_lines": [
        "Your first dashboard, built in one evening",
        "Spring cohort: 5 projects, 12 weeks, live mentors",
        "Thinking about a move into data?",
        "FREE TASTER!!! Book now",
    ],
    "preheader": "Join a free taster evening and see how the bootcamp really works.",
    "headline": "Build your first dashboard this Thursday",
    "body_markdown": "Thinking about a move into data but not sure where to start?\n\nOur free taster evening gives you a real answer. In 90 minutes a mentor walks you through cleaning a dataset and building a simple dashboard, the same way the bootcamp works.\n\n**You will leave with:** a finished dashboard, a clear picture of the twelve-week plan and honest answers about payment options.",
    "cta_text": "Save my taster seat",
    "cta_url": "https://kestrel.example/taster",
    "ps_line": "Seats are capped at 40 so every learner gets mentor time.",
}

SEARCH_ADS = {
    "headlines": [
        "Data Analytics Bootcamp",
        "Live Mentor-Led Classes",
        "Learn SQL, Python, Power BI",
        "Build 5 Portfolio Projects",
        "Evening and Weekend Classes",
        "Free Taster Evening",
        "Career Coaching Included",
        "Flexible Payment Plans",
        "Start Your Data Career",
        "Spring Cohort Now Open",
        "Reviewed by Hiring Managers",
        "UK Online Bootcamp",
    ],
    "descriptions": [
        "Twelve weeks of live, mentor-led teaching with a portfolio employers can open and read.",
        "Join a free taster evening, build your first dashboard and meet the mentors.",
        "Evening classes designed for career changers. Flexible payment plans available.",
    ],
    "path1": "analytics",
    "path2": "bootcamp",
    "keywords_exact": ["data analytics bootcamp", "data analyst course uk"],
    "keywords_phrase": ["learn data analytics online", "career change into data"],
    "negative_keywords": ["free course", "jobs", "salary"],
    "sitelinks": ["Free taster evening", "Syllabus", "Payment plans", "Alumni projects"],
    "callouts": ["Live mentors", "Evening classes", "Career coaching"],
}

BLOG = {
    "title": "How career changers build a data portfolio that gets interviews",
    "slug": "career-changer-data-portfolio",
    "meta_title": "Build a data portfolio that gets interviews",
    "meta_description": "Five portfolio projects hiring managers actually open, and how to present them when you are changing careers into data.",
    "excerpt": "Hiring managers skim portfolios in minutes. Here is how to make yours count.",
    "body_markdown": "# How career changers build a data portfolio that gets interviews\n\nHiring managers rarely read certificates. They open projects.\n\n## Start with a business question\n\nPick a question a real team would ask, such as why customers churn.\n\n## Show the whole workflow\n\nClean the data, analyse it and finish with a dashboard a manager could use.\n\n## Write it up in plain English\n\nExplain what you found and what you would do next.",
    "key_takeaways": [
        "Lead with a business question",
        "Show cleaning, analysis and presentation",
        "Write for a busy manager",
    ],
    "call_to_action": "Book a free taster evening and start your first project.",
    "suggested_images": ["A learner presenting a dashboard; alt: learner presenting a sales dashboard"],
}

FINALS = {
    "plan_campaign": (
        "## Spring Cohort Launch is planned\n\n"
        "I built a six week, five channel plan around one idea: **every applicant builds a mini dashboard at a free taster evening.**\n\n"
        "* **Budget:** £8,000 split across Google Search, Meta and LinkedIn by expected marginal cost per application.\n"
        "* **Targets:** 120 applications at under £65 each, with 45% taster attendance.\n"
        "* **Calendar:** 42 posts across LinkedIn and Instagram, rotating Educate, Proof, Promote and Community pillars.\n"
        "* **Drafts ready:** social posts, a taster invitation email and 12 search ad headlines, all compliance checked.\n\n"
        "**Next steps:** approve the budget split, set up conversion tracking with the UTM links, then queue the first posts for approval."
    ),
}


def _fixture_for(schema: dict[str, Any]) -> dict[str, Any] | None:
    keys = set((schema.get("properties") or {}).keys())
    if "big_idea" in keys:
        return STRATEGY
    if keys == {"posts"}:
        return POSTS
    if "subject_lines" in keys and "body_markdown" in keys:
        return EMAIL
    if "body_markdown" in keys and "slug" in keys:
        return BLOG
    if "headlines" in keys and "descriptions" in keys:
        return SEARCH_ADS
    return None


class DemoProvider(MockProvider):
    name: ClassVar[str] = "demo"

    async def chat(
        self,
        messages: list[Message],
        *,
        tools: list[ToolSpec] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
        response_schema: dict[str, Any] | None = None,
    ) -> LLMResponse:
        if response_schema is not None:
            fixture = _fixture_for(response_schema)
            if fixture is not None:
                text = json.dumps(fixture)
                return LLMResponse(
                    content=text,
                    usage=Usage(input_tokens=1800, output_tokens=len(text) // 4),
                    model="demo",
                    provider="demo",
                    finish_reason="stop",
                )
        tool_msgs = [m for m in messages if m.role is Role.TOOL]
        if tool_msgs and tool_msgs[-1].name in FINALS:
            text = FINALS[tool_msgs[-1].name or ""]
            return LLMResponse(
                content=text,
                usage=Usage(input_tokens=6200, output_tokens=310),
                model="demo",
                provider="demo",
                finish_reason="stop",
            )
        return await super().chat(
            messages,
            tools=tools,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
            response_schema=response_schema,
        )
