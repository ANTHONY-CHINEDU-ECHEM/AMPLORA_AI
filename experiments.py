"""Experimentation: significance testing, sample sizing, SRM checks and test design."""

from __future__ import annotations

import math
import random
from statistics import NormalDist
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from amplora.core.context import AgentContext
from amplora.core.tools import skill

_N = NormalDist()


class Variant(BaseModel):
    name: str
    visitors: int = Field(gt=0)
    conversions: int = Field(ge=0)

    @model_validator(mode="after")
    def _bounded(self) -> Variant:
        if self.conversions > self.visitors:
            raise ValueError(f"{self.name}: conversions cannot exceed visitors")
        return self

    @property
    def rate(self) -> float:
        return self.conversions / self.visitors


class AbTestParams(BaseModel):
    control: Variant
    treatments: list[Variant] = Field(min_length=1, max_length=10)
    alpha: float = Field(default=0.05, gt=0, lt=0.5)
    alternative: Literal["two-sided", "greater"] = "two-sided"
    expected_split: list[float] | None = Field(
        default=None, description="Planned traffic split for SRM check; defaults to equal."
    )


def two_proportion_test(a: Variant, b: Variant, *, alpha: float, alternative: str = "two-sided") -> dict[str, Any]:
    p1, p2 = a.rate, b.rate
    n1, n2 = a.visitors, b.visitors
    pooled = (a.conversions + b.conversions) / (n1 + n2)
    se_pooled = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    z = (p2 - p1) / se_pooled if se_pooled else 0.0
    p_value = 1 - _N.cdf(z) if alternative == "greater" else 2 * (1 - _N.cdf(abs(z)))
    se = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    z_crit = _N.inv_cdf(1 - alpha / 2)
    diff = p2 - p1
    return {
        "variant": b.name,
        "rate": round(p2, 6),
        "absolute_lift": round(diff, 6),
        "relative_lift": round(diff / p1, 6) if p1 else None,
        "ci_absolute": [round(diff - z_crit * se, 6), round(diff + z_crit * se, 6)],
        "z": round(z, 4),
        "p_value": round(p_value, 6),
    }


def probability_to_beat(a: Variant, b: Variant, draws: int = 20000, seed: int = 7) -> float:
    """Bayesian P(rate_b > rate_a) with Beta(1,1) priors, by seeded Monte Carlo."""
    rng = random.Random(seed)
    wins = 0
    for _ in range(draws):
        ra = rng.betavariate(1 + a.conversions, 1 + a.visitors - a.conversions)
        rb = rng.betavariate(1 + b.conversions, 1 + b.visitors - b.conversions)
        wins += rb > ra
    return wins / draws


def srm_check(variants: list[Variant], expected: list[float] | None = None) -> dict[str, Any]:
    """Sample ratio mismatch: chi-square goodness of fit on traffic split."""
    total = sum(v.visitors for v in variants)
    weights = expected or [1.0] * len(variants)
    norm = sum(weights)
    chi2 = sum(
        (v.visitors - total * w / norm) ** 2 / (total * w / norm) for v, w in zip(variants, weights, strict=True)
    )
    dof = len(variants) - 1
    # Wilson-Hilferty approximation for the chi-square survival function.
    if dof > 0:
        z = ((chi2 / dof) ** (1 / 3) - (1 - 2 / (9 * dof))) / math.sqrt(2 / (9 * dof))
        p = 1 - _N.cdf(z)
    else:
        p = 1.0
    return {"chi_square": round(chi2, 4), "p_value": round(p, 6), "mismatch": p < 0.001}


def evaluate_test(params: AbTestParams) -> dict[str, Any]:
    k = len(params.treatments)
    adjusted_alpha = params.alpha / k  # Bonferroni across treatments
    results = []
    for t in params.treatments:
        r = two_proportion_test(params.control, t, alpha=adjusted_alpha, alternative=params.alternative)
        r["probability_to_beat_control"] = round(probability_to_beat(params.control, t), 4)
        r["significant"] = r["p_value"] < adjusted_alpha
        results.append(r)
    srm = srm_check([params.control, *params.treatments], params.expected_split)
    winners = [r for r in results if r["significant"] and r["absolute_lift"] > 0]
    best = max(winners, key=lambda r: r["absolute_lift"]) if winners else None
    if srm["mismatch"]:
        verdict = "Do not trust this result: traffic split deviates from plan (sample ratio mismatch)."
    elif best:
        verdict = (
            f"{best['variant']} beats {params.control.name} "
            f"({best['relative_lift'] * 100 if best['relative_lift'] else 0:.1f}% relative lift, "
            f"p = {best['p_value']})."
        )
    elif any(r["significant"] for r in results):
        verdict = f"A treatment performs significantly worse than {params.control.name}; keep control."
    else:
        verdict = "No statistically significant difference yet; keep collecting data or stop for futility."
    return {
        "control": {"name": params.control.name, "rate": round(params.control.rate, 6)},
        "alpha": params.alpha,
        "adjusted_alpha": round(adjusted_alpha, 6),
        "results": results,
        "srm": srm,
        "verdict": verdict,
    }


@skill(
    "ab_test_significance",
    category="experiments",
    description=(
        "Evaluate an A/B or A/B/n test: two-proportion z-tests with confidence intervals, "
        "Bonferroni correction, Bayesian probability to beat control and a sample ratio mismatch check."
    ),
    examples=[
        {
            "control": {"name": "A", "visitors": 10000, "conversions": 420},
            "treatments": [{"name": "B", "visitors": 10050, "conversions": 495}],
        }
    ],
)
async def ab_test_significance(ctx: AgentContext, params: AbTestParams) -> dict[str, Any]:
    return evaluate_test(params)


class SampleSizeParams(BaseModel):
    baseline_rate: float = Field(gt=0, lt=1, description="Current conversion rate, e.g. 0.04.")
    minimum_detectable_effect: float = Field(gt=0, description="Smallest lift worth detecting.")
    relative: bool = Field(default=True, description="True: MDE is relative (0.1 = +10%).")
    alpha: float = Field(default=0.05, gt=0, lt=0.5)
    power: float = Field(default=0.8, gt=0.5, lt=1)
    variants: int = Field(default=2, ge=2, le=10)
    daily_visitors: int | None = Field(default=None, gt=0)


def sample_size(params: SampleSizeParams) -> dict[str, Any]:
    p1 = params.baseline_rate
    p2 = p1 * (1 + params.minimum_detectable_effect) if params.relative else p1 + params.minimum_detectable_effect
    if not 0 < p2 < 1:
        raise ValueError("baseline plus effect must stay between 0 and 1")
    alpha = params.alpha / (params.variants - 1)
    z_a = _N.inv_cdf(1 - alpha / 2)
    z_b = _N.inv_cdf(params.power)
    p_bar = (p1 + p2) / 2
    n = (z_a * math.sqrt(2 * p_bar * (1 - p_bar)) + z_b * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2 / (
        p2 - p1
    ) ** 2
    per_variant = math.ceil(n)
    total = per_variant * params.variants
    out: dict[str, Any] = {
        "baseline_rate": p1,
        "target_rate": round(p2, 6),
        "per_variant": per_variant,
        "total": total,
        "alpha_per_comparison": round(alpha, 6),
        "power": params.power,
    }
    if params.daily_visitors:
        days = math.ceil(total / params.daily_visitors)
        out["estimated_days"] = days
        out["recommended_days"] = max(14, math.ceil(days / 7) * 7)
    return out


@skill(
    "ab_sample_size",
    category="experiments",
    description=(
        "Calculate the sample size and test duration needed to detect a given lift with chosen significance and power."
    ),
)
async def ab_sample_size(ctx: AgentContext, params: SampleSizeParams) -> dict[str, Any]:
    return sample_size(params)


class ExperimentIdea(BaseModel):
    hypothesis: str = Field(description="If we X, then Y will happen, because Z.")
    change: str
    primary_metric: str
    guardrail_metrics: list[str]
    audience: str
    expected_impact: Literal["low", "medium", "high"]
    confidence: Literal["low", "medium", "high"]
    ease: Literal["low", "medium", "high"]


class ExperimentBacklog(BaseModel):
    experiments: list[ExperimentIdea] = Field(min_length=3)


class DesignParams(BaseModel):
    asset: str = Field(description="What to test, e.g. 'pricing page' or 'welcome email'.")
    problem: str = Field(description="Observed problem or goal.")
    count: int = Field(default=5, ge=3, le=15)


_ICE = {"low": 1, "medium": 2, "high": 3}


@skill(
    "design_experiment",
    category="experiments",
    uses_llm=True,
    description="Generate a prioritised backlog of A/B test hypotheses (ICE scored) with metrics and guardrails.",
)
async def design_experiment(ctx: AgentContext, params: DesignParams) -> dict[str, Any]:
    backlog = await ctx.generate(
        f"Asset: {params.asset}\nProblem: {params.problem}\n"
        f"Propose {params.count} experiments grounded in behavioural science and CRO practice.",
        ExperimentBacklog,
        role="conversion rate optimisation lead",
    )
    scored = []
    for e in backlog.experiments:
        row = e.model_dump()
        row["ice_score"] = _ICE[e.expected_impact] * _ICE[e.confidence] * _ICE[e.ease]
        scored.append(row)
    scored.sort(key=lambda r: r["ice_score"], reverse=True)
    return {"experiments": scored}
