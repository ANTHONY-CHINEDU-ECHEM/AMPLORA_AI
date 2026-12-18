"""Audience intelligence: personas and RFM customer segmentation."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from amplora.core.context import AgentContext
from amplora.core.tools import skill
from amplora.skills._common import TabularInput, to_float

# ============================================================================ personas


class Persona(BaseModel):
    name: str = Field(description="Memorable archetype name, e.g. 'Overstretched Operations Lead'.")
    role: str
    goals: list[str]
    pains: list[str]
    objections: list[str]
    triggers: list[str] = Field(description="Events that start the buying journey.")
    channels: list[str] = Field(description="Where they discover and evaluate solutions.")
    messages_that_resonate: list[str]
    content_preferences: list[str]


class PersonaSet(BaseModel):
    personas: list[Persona] = Field(min_length=1, max_length=6)


class PersonaParams(BaseModel):
    product: str
    market: str = "United Kingdom"
    count: int = Field(default=3, ge=1, le=6)
    known_customer_facts: list[str] = Field(
        default_factory=list, description="Real facts from research, CRM or interviews."
    )


@skill(
    "build_personas",
    category="audience",
    uses_llm=True,
    description=(
        "Build evidence-led buyer personas with goals, pains, objections, triggers, channels and resonant messages."
    ),
)
async def build_personas(ctx: AgentContext, params: PersonaParams) -> dict[str, Any]:
    result = await ctx.generate(
        f"Product: {params.product}\nMarket: {params.market}\n"
        f"Known facts: {'; '.join(params.known_customer_facts) or 'none; flag assumptions'}\n"
        f"Create {params.count} distinct personas. Mark anything not grounded in the facts as "
        "a hypothesis to validate.",
        PersonaSet,
        role="audience researcher",
    )
    data = result.model_dump()
    data["_artifact_id"] = ctx.save("personas", f"Personas: {params.product}", data)
    return data


# ============================================================================ RFM


class RfmParams(TabularInput):
    customer_field: str = "customer_id"
    date_field: str = "order_date"
    value_field: str = "amount"
    as_of: date | None = Field(default=None, description="Reference date; defaults to today.")


_SEGMENTS = (
    # (name, recency score range, frequency+monetary score range, action)
    ("Champions", (4, 5), (4, 5), "Reward, ask for reviews and referrals, early access."),
    ("Loyal", (3, 5), (3, 5), "Upsell, loyalty programme, cross-sell complementary products."),
    ("New customers", (4, 5), (1, 2), "Onboarding sequence; drive the second purchase."),
    ("Promising", (3, 4), (1, 2), "Nurture with value content and a targeted offer."),
    ("Needs attention", (2, 3), (2, 3), "Personalised reactivation with a limited-time incentive."),
    ("At risk", (1, 2), (3, 5), "Win-back campaign now; survey reasons for lapse."),
    ("Hibernating", (1, 2), (1, 2), "Low-cost reactivation or suppress to protect deliverability."),
)


def _quintile_scores(values: list[float], reverse: bool = False) -> list[int]:
    """Score 1 to 5 by rank quintile (5 is best). Ties share the lower score."""
    n = len(values)
    order = sorted(range(n), key=lambda i: values[i], reverse=reverse)
    scores = [0] * n
    for rank, i in enumerate(order):
        scores[i] = min(5, 1 + (rank * 5) // n)
    return scores


def _parse_date(value: Any) -> date | None:
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def rfm_segment(
    records: list[dict[str, Any]],
    *,
    customer: str,
    date_field: str,
    value_field: str,
    as_of: date | None = None,
) -> dict[str, Any]:
    ref = as_of or date.today()
    agg: dict[str, dict[str, Any]] = {}
    skipped = 0
    for row in records:
        cid = str(row.get(customer, "")).strip()
        d = _parse_date(row.get(date_field))
        if not cid or d is None:
            skipped += 1
            continue
        c = agg.setdefault(cid, {"last": d, "orders": 0, "value": 0.0})
        c["last"] = max(c["last"], d)
        c["orders"] += 1
        c["value"] += to_float(row.get(value_field))
    ids = list(agg)
    if not ids:
        return {"customers": 0, "segments": [], "skipped_rows": skipped}
    recency = [(ref - agg[i]["last"]).days for i in ids]
    freq = [float(agg[i]["orders"]) for i in ids]
    money = [agg[i]["value"] for i in ids]
    r_s = _quintile_scores([float(x) for x in recency], reverse=True)  # recent = high score
    f_s = _quintile_scores(freq)
    m_s = _quintile_scores(money)
    customers = []
    for idx, cid in enumerate(ids):
        r, f, m = r_s[idx], f_s[idx], m_s[idx]
        fm = round((f + m) / 2)
        segment = next(
            (name for name, rr, fr, _ in _SEGMENTS if rr[0] <= r <= rr[1] and fr[0] <= fm <= fr[1]),
            "Others",
        )
        customers.append(
            {
                "customer_id": cid,
                "recency_days": recency[idx],
                "frequency": int(freq[idx]),
                "monetary": round(money[idx], 2),
                "r": r,
                "f": f,
                "m": m,
                "rfm": f"{r}{f}{m}",
                "segment": segment,
            }
        )
    counts = Counter(c["segment"] for c in customers)
    actions = {name: action for name, _, _, action in _SEGMENTS}
    segments = []
    for name, count in counts.most_common():
        members = [c for c in customers if c["segment"] == name]
        segments.append(
            {
                "segment": name,
                "customers": count,
                "share": round(count / len(customers), 4),
                "revenue": round(sum(c["monetary"] for c in members), 2),
                "avg_recency_days": round(sum(c["recency_days"] for c in members) / count, 1),
                "recommended_action": actions.get(name, "Review manually."),
            }
        )
    return {
        "customers": len(customers),
        "as_of": ref.isoformat(),
        "skipped_rows": skipped,
        "segments": segments,
        "sample": sorted(customers, key=lambda c: c["monetary"], reverse=True)[:25],
    }


@skill(
    "segment_customers_rfm",
    category="audience",
    description=(
        "Segment customers from order data with RFM (recency, frequency, monetary) quintile "
        "scoring into Champions, Loyal, At risk, Hibernating and more, with an action per segment."
    ),
)
async def segment_customers_rfm(ctx: AgentContext, params: RfmParams) -> dict[str, Any]:
    return rfm_segment(
        params.records(),
        customer=params.customer_field,
        date_field=params.date_field,
        value_field=params.value_field,
        as_of=params.as_of,
    )
