"""Deterministic single-offer scenarios. All cash amounts are integer USD cents."""

from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from math import ceil, floor

from .vintages import as_of, evaluate

WEEKS = 13
BPS = 10_000


class InputError(ValueError):
    """Safe to display. Use only static messages and schema field names."""


def integer(row, key, *, minimum=0):
    value = row.get(key)
    if type(value) is not int or (minimum is not None and value < minimum):
        raise InputError(f"invalid or missing integer for {key}")
    return value


def label(row, key):
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"missing text for {key}")
    return value.strip()


def _opening(plan, cash, cutoff):
    if cash is None:
        return integer(plan, "opening_cash_cents", minimum=None), "assumption", None
    if plan["kind"] != "planning" or "opening_cash_cents" in plan:
        raise InputError("cash export requires a planning file without opening_cash_cents")
    end = datetime.fromisoformat(label(cash, "period_end_utc"))
    if end.tzinfo is None or end.astimezone(timezone.utc) != datetime.combine(
        cutoff, datetime.max.time(), timezone.utc
    ):
        raise InputError("cash export must close at the end of the UTC cutoff day")
    opening, change, closing = (
        integer(cash, key, minimum=None) for key in
        ("cash_at_beginning_cents", "net_change_in_cash_cents", "cash_at_end_cents")
    )
    inflows = integer(cash, "cash_inflows_cents")
    outflows = integer(cash, "cash_outflows_cents")
    if (cash.get("cash_history_observed") is not True
            or cash.get("reconciled") is not True or opening + change != closing
            or inflows - outflows != change
            or integer(cash, "imbalanced_cash_journal_count") != 0
            or integer(cash, "reconciliation_difference_cents") != 0):
        raise InputError("cash export failed reconciliation")
    return closing, "ledger", integer(cash, "unclassified_count")


def _index(plan, name):
    rows, cutoff = plan["observations"], plan["cutoff"]
    history = as_of(rows, cutoff, series=name)
    if not history or any(r["unit"] != "index" or r["value"] <= 0 for r in history):
        raise InputError(f"{name} requires a positive index as of cutoff")
    latest = history[-1]
    base = integer(plan, name + "_anchor", minimum=1)
    ratio = Fraction(str(latest["value"])) / base
    return ratio, {"latest": latest, "anchor": base, "score": evaluate(rows, name, cutoff)}


def _scenario(plan, case, opening, start, demand_index, cost_index, commitments):
    name = label(case, "name")
    price = integer(case, "price_cents")
    demand = floor(integer(plan, "weekly_demand") * demand_index
                   * integer(case, "demand_bps") / BPS)
    direct = ceil(integer(plan, "direct_unit_cents") * cost_index
                  * integer(case, "cost_bps") / BPS)
    metered = integer(case, "metered_unit_cents")
    budget = integer(case, "weekly_metered_cap_cents")
    capacity = integer(case, "machine_units")
    minutes = integer(case, "review_minutes", minimum=1)
    review = integer(plan, "weekly_review_minutes") // minutes
    lag = integer(case, "collection_weeks")
    fixed = integer(plan, "weekly_fixed_cents")
    owner = integer(plan, "weekly_owner_pay_cents")
    reserve = integer(plan, "reserve_cents")
    setup = integer(case, "setup_cents")
    variable = direct + metered
    margin = price - variable
    base_limits = {"demand": demand, "machine": capacity, "review": review}
    base_limits["authorized work"] = integer(plan, "weekly_authorized_units")
    if metered:
        base_limits["metered cap"] = budget // metered

    balance = low = opening
    breach = 0 if opening < reserve else None
    weeks = []
    for number in range(1, WEEKS + 1):
        due_in, due_out = commitments.get(number, (0, 0))
        collected = weeks[number - lag - 1]["billed_cents"] if 0 < lag < number else 0
        required = fixed + owner + due_out + (setup if number == 1 else 0)
        before = balance + due_in + collected - required
        limits = dict(base_limits)
        if variable:
            limits["cash"] = max(0, before - reserve) // variable
        units = min(limits.values())
        possible = min(v for k, v in limits.items() if k != "metered cap")
        # Pay for delivery before collecting even when settlement is same-week.
        trough = before - units * variable
        if breach is None and trough < reserve:
            breach = number
        low = min(low, trough)
        billed = units * price
        if lag == 0:
            collected = billed
        closing = trough + (collected if lag == 0 else 0)
        weeks.append({
            "week": number, "ends": (start + timedelta(weeks=number)).isoformat(),
            "opening_cents": balance, "prior_receipts_cents": due_in,
            "required_cents": required, "units": units, "unfilled": demand - units,
            "binding": [key for key, value in limits.items() if value == units],
            "extra_units_if_cap_removed": possible - units,
            "saturation_cap_cents": metered * possible,
            "review_minutes": units * minutes, "direct_cents": direct * units,
            "metered_cents": metered * units, "billed_cents": billed,
            "collected_cents": collected, "low_cents": min(balance, trough),
            "closing_cents": closing,
        })
        balance = closing

    totals = {k: sum(w[k] for w in weeks) for k in (
        "units", "unfilled", "billed_cents", "collected_cents", "review_minutes",
        "metered_cents", "direct_cents", "required_cents", "prior_receipts_cents"
    )}
    return {
        "name": name, "assumption": label(case, "assumption"),
        "weekly_demand": demand, "review_capacity": review, "machine_capacity": capacity,
        "weekly_metered_cap_cents": budget, "price_cents": price,
        "collection_weeks": lag, "setup_cents": setup, "metered_unit_cents": metered,
        "direct_unit_cents": direct, "unit_contribution_cents": margin,
        "recurring_break_even_units": (fixed + owner + margin - 1) // margin if margin > 0 else None,
        "first_breach_week": breach, "low_cents": low,
        "reserve_gap_cents": max(0, reserve - low), "closing_cents": balance,
        "uncollected_cents": totals["billed_cents"] - totals["collected_cents"],
        "totals": totals, "weeks": weeks,
    }


def project(plan, cash=None):
    """Compare alternatives from the same opening balance and release snapshot."""
    if plan.get("kind") not in ("synthetic", "planning"):
        raise InputError("kind must be synthetic or planning")
    cutoff = date.fromisoformat(label(plan, "cutoff"))
    if cutoff > date.max - timedelta(weeks=WEEKS):
        raise InputError("cutoff leaves no room for 13 weeks")
    for key in ("commitments", "scenarios", "observations"):
        if not isinstance(plan.get(key), list) or any(not isinstance(r, dict) for r in plan[key]):
            raise InputError(f"{key} must be an array of objects")
    opening, source, unclassified = _opening(plan, cash, cutoff)
    demand, demand_meta = _index(plan, "demand")
    cost, cost_meta = _index(plan, "inputs")
    commitments = {}
    for row in plan["commitments"]:
        week = integer(row, "week", minimum=1)
        if week > WEEKS or week in commitments:
            raise InputError("use one commitment row per week within the horizon")
        commitments[week] = (integer(row, "receipts_cents"), integer(row, "payments_cents"))
    cases = [_scenario(plan, case, opening, cutoff, demand, cost, commitments)
             for case in plan["scenarios"]]
    if not cases or len({case["name"] for case in cases}) != len(cases):
        raise InputError("provide at least one scenario with distinct names")
    return {
        "version": 1, "kind": plan["kind"], "cutoff": cutoff.isoformat(),
        "offer": label(plan, "offer"), "beneficiary": label(plan, "beneficiary"),
        "opening_cash_cents": opening, "opening_source": source,
        "unclassified_count": unclassified, "reserve_cents": plan["reserve_cents"],
        "weekly_fixed_cents": plan["weekly_fixed_cents"],
        "weekly_owner_pay_cents": plan["weekly_owner_pay_cents"],
        "weekly_authorized_units": plan["weekly_authorized_units"],
        "indexes": {"demand": demand_meta, "inputs": cost_meta}, "scenarios": cases,
    }


def observed(summary):
    """Validate coverage and retain aggregate metrics only, without identifiers."""
    if integer(summary, "version") != 1:
        raise InputError("unsupported benefit summary")
    total = integer(summary, "completed_effects")
    used = integer(summary, "used_effects")
    measured = integer(summary, "measured_effects")
    costed = integer(summary, "known_cost_effects")
    for n, key in ((used, "unknown_use_effects"), (measured, "unknown_time_effects"),
                   (costed, "unknown_cost_effects")):
        if n + integer(summary, key) != total:
            raise InputError("inconsistent coverage")
    aliases = summary["beneficiaries"]
    if (not isinstance(aliases, list) or any(not isinstance(x, str) or not x for x in aliases)
            or len(set(aliases)) != len(aliases) or len(aliases) > used
            or bool(aliases) != bool(used) or measured > used):
        raise InputError("inconsistent attribution")
    for n, key in ((measured, "net_minutes_saved"), (costed, "known_cost_usd_micros")):
        if not n and summary[key] is not None:
            raise InputError("missing observations must have null subtotals")
        if n:
            integer(summary, key, minimum=None if key == "net_minutes_saved" else 0)
    return {
        "version": 1, "kind": "observed", "completed_effects": total,
        "used_effects": used, "measured_effects": measured, "known_cost_effects": costed,
        "cited_beneficiaries": len(aliases), "net_minutes_saved": summary["net_minutes_saved"],
        "known_cost_usd_micros": summary["known_cost_usd_micros"],
    }
