"""Marketing analytics: KPIs, anomaly detection, attribution, funnels and forecasting.

Everything here is deterministic Python so results are reproducible and auditable. The LLM
is used only to narrate findings when explicitly requested.
"""

from __future__ import annotations

import itertools
import math
import statistics
from collections import defaultdict
from typing import Any

from pydantic import BaseModel, Field

from amplora.core.context import AgentContext
from amplora.core.tools import skill
from amplora.skills._common import TabularInput, rnd, safe_div, to_float

COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "date": ("date", "day", "week", "period"),
    "channel": ("channel", "source", "platform", "network", "medium"),
    "campaign": ("campaign", "campaign_name", "campaign name"),
    "impressions": ("impressions", "impr", "impr.", "views"),
    "clicks": ("clicks", "link_clicks", "link clicks"),
    "spend": ("spend", "cost", "amount_spent", "amount spent", "cost (gbp)", "cost (usd)"),
    "conversions": ("conversions", "conv", "conv.", "leads", "purchases", "results"),
    "revenue": ("revenue", "conversion_value", "conv. value", "value", "sales"),
}

METRICS = ("impressions", "clicks", "spend", "conversions", "revenue")


def normalise_row(row: dict[str, Any]) -> dict[str, Any]:
    lowered = {str(k).strip().lower(): v for k, v in row.items()}
    out: dict[str, Any] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in lowered:
                out[canonical] = lowered[alias]
                break
    for metric in METRICS:
        out[metric] = to_float(out.get(metric))
    out["channel"] = str(out.get("channel") or "unknown").strip() or "unknown"
    out["campaign"] = str(out.get("campaign") or "all").strip() or "all"
    out["date"] = str(out.get("date") or "")
    return out


def kpis(totals: dict[str, float]) -> dict[str, Any]:
    return {
        "impressions": round(totals["impressions"]),
        "clicks": round(totals["clicks"]),
        "spend": round(totals["spend"], 2),
        "conversions": round(totals["conversions"], 2),
        "revenue": round(totals["revenue"], 2),
        "ctr": rnd(safe_div(totals["clicks"], totals["impressions"])),
        "cpc": rnd(safe_div(totals["spend"], totals["clicks"]), 2),
        "cpm": rnd(safe_div(totals["spend"] * 1000, totals["impressions"]), 2),
        "cvr": rnd(safe_div(totals["conversions"], totals["clicks"])),
        "cpa": rnd(safe_div(totals["spend"], totals["conversions"]), 2),
        "roas": rnd(safe_div(totals["revenue"], totals["spend"]), 2),
        "aov": rnd(safe_div(totals["revenue"], totals["conversions"]), 2),
    }


def _sum(rows: list[dict[str, Any]]) -> dict[str, float]:
    totals = dict.fromkeys(METRICS, 0.0)
    for r in rows:
        for m in METRICS:
            totals[m] += r[m]
    return totals


def detect_anomalies(rows: list[dict[str, Any]], metric: str, threshold: float = 3.5) -> list[dict[str, Any]]:
    """Robust outliers per channel using the modified z-score (median and MAD)."""
    by_channel: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for r in rows:
        if r["date"]:
            by_channel[r["channel"]].append((r["date"], r[metric]))
    anomalies = []
    for channel, series in by_channel.items():
        daily: dict[str, float] = defaultdict(float)
        for d, v in series:
            daily[d] += v
        values = list(daily.values())
        if len(values) < 7:
            continue
        median = statistics.median(values)
        mad = statistics.median(abs(v - median) for v in values)
        if mad == 0:
            continue
        for d, v in sorted(daily.items()):
            z = 0.6745 * (v - median) / mad
            if abs(z) >= threshold:
                anomalies.append(
                    {
                        "channel": channel,
                        "date": d,
                        "metric": metric,
                        "value": round(v, 2),
                        "median": round(median, 2),
                        "robust_z": round(z, 2),
                        "direction": "spike" if z > 0 else "drop",
                    }
                )
    return sorted(anomalies, key=lambda a: abs(a["robust_z"]), reverse=True)


def performance_report(records: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [normalise_row(r) for r in records]
    overall = kpis(_sum(rows))
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    campaigns: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        groups[r["channel"]].append(r)
        campaigns[(r["channel"], r["campaign"])].append(r)
    total_spend = overall["spend"] or 0
    by_channel = []
    for channel, items in groups.items():
        k = kpis(_sum(items))
        k["channel"] = channel
        k["spend_share"] = rnd(safe_div(k["spend"] or 0, total_spend))
        by_channel.append(k)
    by_channel.sort(key=lambda k: k["spend"] or 0, reverse=True)
    by_campaign = []
    for (channel, campaign), items in campaigns.items():
        k = kpis(_sum(items))
        k |= {"channel": channel, "campaign": campaign}
        by_campaign.append(k)
    by_campaign.sort(key=lambda k: k["spend"] or 0, reverse=True)

    insights: list[str] = []
    with_cpa = [c for c in by_channel if c["cpa"]]
    if overall["cpa"] and with_cpa:
        best = min(with_cpa, key=lambda c: c["cpa"])
        worst = max(with_cpa, key=lambda c: c["cpa"])
        insights.append(
            f"Among paid channels, {best['channel']} has the lowest CPA ({best['cpa']}); "
            f"blended CPA across all channels is {overall['cpa']}."
        )
        if worst["channel"] != best["channel"] and worst["cpa"] > 1.5 * overall["cpa"]:
            insights.append(
                f"{worst['channel']} CPA ({worst['cpa']}) is over 50% above blended; review "
                "targeting, bids and landing page fit before adding budget."
            )
    with_roas = [c for c in by_channel if c["roas"]]
    if with_roas:
        top = max(with_roas, key=lambda c: c["roas"])
        insights.append(f"{top['channel']} returns the highest paid ROAS ({top['roas']}x).")
    unpaid = [c["channel"] for c in by_channel if not c["spend"] and c["conversions"]]
    if unpaid:
        insights.append(
            "Owned channels converting without media spend: "
            + ", ".join(unpaid)
            + ". Protect and grow these lists and audiences."
        )
    zero_conv = [c["channel"] for c in by_channel if (c["spend"] or 0) > 0 and not c["conversions"]]
    if zero_conv:
        insights.append("Spend with zero conversions: " + ", ".join(zero_conv) + ".")
    anomalies = detect_anomalies(rows, "conversions") + detect_anomalies(rows, "spend")
    dates = sorted({r["date"] for r in rows if r["date"]})
    return {
        "rows": len(rows),
        "period": {"start": dates[0], "end": dates[-1]} if dates else None,
        "overall": overall,
        "by_channel": by_channel,
        "by_campaign": by_campaign[:50],
        "anomalies": anomalies[:20],
        "insights": insights,
    }


class PerformanceParams(TabularInput):
    narrative: bool = Field(default=False, description="Add an LLM-written executive narrative.")


@skill(
    "analyse_campaign_performance",
    category="analytics",
    description=(
        "Analyse campaign data (CSV or rows with date, channel, campaign, impressions, clicks, "
        "spend, conversions, revenue): KPIs by channel and campaign (CTR, CPC, CPM, CVR, CPA, "
        "ROAS, AOV), robust anomaly detection and prioritised insights."
    ),
)
async def analyse_campaign_performance(ctx: AgentContext, params: PerformanceParams) -> dict[str, Any]:
    report = performance_report(params.records())
    if params.narrative:
        report["narrative"] = await ctx.write(
            "Write a five-sentence executive summary of this marketing performance data for a "
            "CMO. Lead with the headline result, then the biggest opportunity and the biggest "
            f"risk. Use only these numbers:\n{report['overall']}\n{report['by_channel'][:6]}\n"
            f"Insights: {report['insights']}",
            role="marketing analyst",
        )
    report["_artifact_id"] = ctx.save("performance_analysis", "Campaign performance analysis", report)
    return report


# ============================================================================ attribution


class Journey(BaseModel):
    path: list[str] = Field(min_length=1, description="Ordered touchpoints, e.g. ['Search','Email'].")
    converted: bool = True
    value: float = Field(default=1.0, ge=0)


class AttributionParams(BaseModel):
    journeys: list[Journey] = Field(min_length=1)
    include_markov: bool = True


def rule_based_attribution(journeys: list[Journey]) -> dict[str, dict[str, float]]:
    models: dict[str, dict[str, float]] = {
        m: defaultdict(float) for m in ("first_touch", "last_touch", "linear", "time_decay", "position_based")
    }
    for j in journeys:
        if not j.converted:
            continue
        p, v, n = j.path, j.value, len(j.path)
        models["first_touch"][p[0]] += v
        models["last_touch"][p[-1]] += v
        for ch in p:
            models["linear"][ch] += v / n
        weights = [2 ** (i - n + 1) for i in range(n)]  # halves each step back
        total = sum(weights)
        for ch, w in zip(p, weights, strict=True):
            models["time_decay"][ch] += v * w / total
        if n == 1:
            models["position_based"][p[0]] += v
        elif n == 2:
            models["position_based"][p[0]] += v * 0.5
            models["position_based"][p[1]] += v * 0.5
        else:
            models["position_based"][p[0]] += v * 0.4
            models["position_based"][p[-1]] += v * 0.4
            for ch in p[1:-1]:
                models["position_based"][ch] += v * 0.2 / (n - 2)
    return {m: {k: round(val, 4) for k, val in sorted(d.items())} for m, d in models.items()}


def _conversion_probability(transitions: dict[str, dict[str, float]], removed: str | None = None) -> float:
    """P(reach 'conv' from 'start') in an absorbing Markov chain, by value iteration."""
    states = set(transitions) | {t for row in transitions.values() for t in row}
    prob = dict.fromkeys(states, 0.0)
    prob["conv"] = 1.0
    for _ in range(500):
        delta = 0.0
        for s, row in transitions.items():
            if s in {"conv", "null"} or s == removed:
                continue
            new = sum(p * (0.0 if t == removed else prob.get(t, 0.0)) for t, p in row.items())
            delta = max(delta, abs(new - prob[s]))
            prob[s] = new
        if delta < 1e-10:
            break
    return prob.get("start", 0.0)


def markov_attribution(journeys: list[Journey]) -> dict[str, Any]:
    """First-order Markov removal-effect attribution."""
    counts: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    total_value = 0.0
    for j in journeys:
        seq = ["start", *j.path, "conv" if j.converted else "null"]
        for a, b in itertools.pairwise(seq):
            counts[a][b] += 1
        if j.converted:
            total_value += j.value
    transitions = {s: {t: c / sum(row.values()) for t, c in row.items()} for s, row in counts.items()}
    base = _conversion_probability(transitions)
    channels = sorted({c for j in journeys for c in j.path})
    if base == 0:
        return {"base_conversion_probability": 0.0, "removal_effects": {}, "credit": {}}
    effects = {c: max(0.0, 1 - _conversion_probability(transitions, removed=c) / base) for c in channels}
    total_effect = sum(effects.values()) or 1.0
    return {
        "base_conversion_probability": round(base, 4),
        "removal_effects": {c: round(e, 4) for c, e in effects.items()},
        "credit": {c: round(total_value * e / total_effect, 4) for c, e in effects.items()},
    }


@skill(
    "attribution_model",
    category="analytics",
    description=(
        "Attribute conversion value across channels with first-touch, last-touch, linear, "
        "time-decay, position-based (40/20/40) and data-driven Markov removal-effect models."
    ),
)
async def attribution_model(ctx: AgentContext, params: AttributionParams) -> dict[str, Any]:
    result: dict[str, Any] = {"models": rule_based_attribution(params.journeys)}
    if params.include_markov:
        result["markov"] = markov_attribution(params.journeys)
    conv = [j for j in params.journeys if j.converted]
    result["summary"] = {
        "journeys": len(params.journeys),
        "conversions": len(conv),
        "conversion_rate": rnd(safe_div(len(conv), len(params.journeys))),
        "avg_touchpoints": rnd(statistics.mean(len(j.path) for j in conv), 2) if conv else None,
    }
    return result


# ============================================================================ funnel


class FunnelStage(BaseModel):
    name: str
    count: float = Field(ge=0)


class FunnelParams(BaseModel):
    stages: list[FunnelStage] = Field(min_length=2)
    value_per_final_conversion: float | None = Field(default=None, ge=0)


def analyse_funnel(stages: list[FunnelStage], value: float | None = None) -> dict[str, Any]:
    first = stages[0].count
    steps = []
    for prev, cur in itertools.pairwise(stages):
        rate = safe_div(cur.count, prev.count)
        steps.append(
            {
                "from": prev.name,
                "to": cur.name,
                "conversion_rate": rnd(rate),
                "drop_off": round(prev.count - cur.count),
                "drop_off_rate": rnd(1 - rate) if rate is not None else None,
            }
        )
    leak = min(steps, key=lambda s: s["conversion_rate"] if s["conversion_rate"] is not None else 1)
    result: dict[str, Any] = {
        "overall_conversion": rnd(safe_div(stages[-1].count, first)),
        "steps": steps,
        "biggest_leak": leak,
    }
    if value is not None and leak["conversion_rate"] is not None:
        # Value of lifting the weakest step by 10% relative, holding other rates constant.
        uplift = stages[-1].count * 0.10
        result["value_of_10pct_lift_at_leak"] = round(uplift * value, 2)
    return result


@skill(
    "funnel_analysis",
    category="analytics",
    description=(
        "Analyse a conversion funnel: step and overall conversion, drop-off, the biggest leak and the "
        "value of fixing it."
    ),
)
async def funnel_analysis(ctx: AgentContext, params: FunnelParams) -> dict[str, Any]:
    return analyse_funnel(params.stages, params.value_per_final_conversion)


# ============================================================================ forecast


class ForecastParams(BaseModel):
    values: list[float] = Field(min_length=4, description="Historical values, oldest first.")
    horizon: int = Field(default=7, ge=1, le=90)
    season_length: int | None = Field(
        default=None, ge=2, le=52, description="e.g. 7 for daily data with weekly seasonality."
    )


def forecast(values: list[float], horizon: int, season_length: int | None = None) -> dict[str, Any]:
    """Linear trend with optional additive seasonality and an approximate 95% interval."""
    n = len(values)
    use_season = bool(season_length and n >= 2 * season_length)
    xs = list(range(n))
    x_mean, y_mean = statistics.mean(xs), statistics.mean(values)
    sxx = sum((x - x_mean) ** 2 for x in xs)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, values, strict=True)) / sxx
    intercept = y_mean - slope * x_mean
    trend = [intercept + slope * x for x in xs]
    seasonal = [0.0] * (season_length or 1)
    if use_season and season_length:
        buckets: dict[int, list[float]] = defaultdict(list)
        for i, (y, t) in enumerate(zip(values, trend, strict=True)):
            buckets[i % season_length].append(y - t)
        seasonal = [statistics.mean(buckets[i]) for i in range(season_length)]
        offset = statistics.mean(seasonal)
        seasonal = [s - offset for s in seasonal]
    fitted = [t + (seasonal[i % len(seasonal)] if use_season else 0.0) for i, t in enumerate(trend)]
    residuals = [y - f for y, f in zip(values, fitted, strict=True)]
    dof = max(1, n - (2 + (season_length or 0 if use_season else 0)))
    sigma = math.sqrt(sum(r * r for r in residuals) / dof)
    points = []
    for h in range(1, horizon + 1):
        i = n - 1 + h
        point = intercept + slope * i + (seasonal[i % len(seasonal)] if use_season else 0.0)
        width = 1.96 * sigma * math.sqrt(1 + 1 / n + ((i - x_mean) ** 2) / sxx)
        points.append(
            {
                "step": h,
                "forecast": round(point, 2),
                "lower": round(point - width, 2),
                "upper": round(point + width, 2),
            }
        )
    ss_tot = sum((y - y_mean) ** 2 for y in values)
    r2 = 1 - sum(r * r for r in residuals) / ss_tot if ss_tot else 1.0
    return {
        "method": "linear trend" + (f" + additive seasonality ({season_length})" if use_season else ""),
        "slope_per_period": round(slope, 4),
        "r_squared": round(r2, 4),
        "residual_sd": round(sigma, 4),
        "forecast": points,
        "total_forecast": round(sum(p["forecast"] for p in points), 2),
    }


@skill(
    "forecast_metric",
    category="analytics",
    description="Forecast a marketing metric (traffic, leads, revenue) with trend and seasonality plus 95% intervals.",
)
async def forecast_metric(ctx: AgentContext, params: ForecastParams) -> dict[str, Any]:
    return forecast(params.values, params.horizon, params.season_length)
