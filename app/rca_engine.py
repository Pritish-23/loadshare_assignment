"""Deterministic root-cause analysis functions for OR2A problem hours."""

from typing import Any

import pandas as pd

from app.config import (
    BOOKING_GAP_MIN,
    DEMAND_SPIKE_FACTOR,
    OR2A_THRESHOLD_MIN,
    SUSTAINED_PILEUP_HOURS,
    UTILIZATION_MIN,
)


def weighted_rollup(dataframe: pd.DataFrame) -> dict[str, float | int | None]:
    """Calculate order-weighted breach rate and average OR2A.

    Rows with null avg_or2a are excluded from both the weighted-OR2A numerator
    and denominator. This follows assumption A6 in the project plan.
    """
    total_orders = int(dataframe["total_orders"].sum())
    breached_count = int(dataframe["breached_count"].sum())

    weighted_breach_rate = (
        breached_count / total_orders if total_orders else None
    )

    rows_with_or2a = dataframe.dropna(subset=["avg_or2a"])
    or2a_orders = int(rows_with_or2a["total_orders"].sum())

    weighted_or2a = None
    if or2a_orders:
        weighted_or2a = float(
            (rows_with_or2a["avg_or2a"] * rows_with_or2a["total_orders"]).sum()
            / or2a_orders
        )

    return {
        "total_orders": total_orders,
        "breached_count": breached_count,
        "weighted_breach_rate": weighted_breach_rate,
        "weighted_avg_or2a": weighted_or2a,
    }


def check_demand(row: pd.Series) -> dict[str, Any]:
    """Apply the playbook demand-spike check to one store-hour row.

    A demand spike occurs only when actual orders are strictly greater than
    110% of projection. At exactly 110%, it is not a spike.
    """
    total_orders = int(row["total_orders"])
    order_projection = float(row["order_projection"])

    is_demand_spike = total_orders > (
        order_projection * DEMAND_SPIKE_FACTOR
    )

    # Percent variance is undefined when the forecast is zero. The spike flag
    # still follows the written threshold rule: actual orders > 1.10 * forecast.
    percent_difference = None
    if order_projection != 0:
        percent_difference = (
            (total_orders / order_projection) - 1
        ) * 100

    return {
        "triggered": is_demand_spike,
        "total_orders": total_orders,
        "order_projection": order_projection,
        "percent_difference": percent_difference,
    }

def check_pileup(
    row: pd.Series,
    store_dataframe: pd.DataFrame,
) -> dict[str, Any]:
    """Apply pileup and sustained-pileup checks to one store-hour row.

    store_dataframe may be unsorted. A missing clock hour breaks a sustained
    run even if both surrounding rows have pileup_flag = 1.
    """
    pileup_flag = int(row["pileup_flag"]) == 1
    pileup_count = int(row["pileup_count"])
    requested_hour = int(row["hour"])
    requested_date = row["charge_date"]

    # Consecutive-hour logic must not carry across dates. The provided data has
    # one date, but retaining this guard makes the function safe for future data.
    day_rows = store_dataframe[
        store_dataframe["charge_date"] == requested_date
    ].sort_values("hour")

    sustained_hours: set[int] = set()
    current_run: list[int] = []

    for _, candidate in day_rows.iterrows():
        hour = int(candidate["hour"])
        has_pileup = int(candidate["pileup_flag"]) == 1

        if not has_pileup:
            if len(current_run) >= SUSTAINED_PILEUP_HOURS:
                sustained_hours.update(current_run)

            current_run = []
            continue

        if current_run and hour != current_run[-1] + 1:
            # A missing hour breaks the current run.
            if len(current_run) >= SUSTAINED_PILEUP_HOURS:
                sustained_hours.update(current_run)

            current_run = [hour]
        else:
            current_run.append(hour)

    # A run may end with the final dataframe row, so evaluate it after the loop.
    if len(current_run) >= SUSTAINED_PILEUP_HOURS:
        sustained_hours.update(current_run)

    return {
        "triggered": pileup_flag,
        "pileup_count": pileup_count,
        "sustained": pileup_flag and requested_hour in sustained_hours,
    }

def check_booking(row: pd.Series) -> dict[str, Any]:
    """Apply the booking-gap check to one store-hour row."""
    booked_size = int(row["booked_size"])
    current_size = int(row["current_size"])

    # A zero slot count has no meaningful booking ratio. It must not trigger
    # a booking-gap flag because we cannot divide by zero.
    booking_ratio = None
    if current_size > 0:
        booking_ratio = booked_size / current_size

    triggered = (
        booking_ratio is not None
        and booking_ratio < BOOKING_GAP_MIN
    )

    return {
        "triggered": triggered,
        "booked_size": booked_size,
        "current_size": current_size,
        "booking_ratio": booking_ratio,
    }


def check_utilization(row: pd.Series) -> dict[str, Any]:
    """Apply the utilization-gap check to one store-hour row."""
    man_hour = row["man_hour"]
    noshow_count = int(row["noshow_count"])

    # Null man_hour means there were no booked riders. The playbook says
    # to report N/A and not label this as a utilization gap.
    if pd.isna(man_hour):
        return {
            "triggered": False,
            "man_hour": None,
            "noshow_count": noshow_count,
            "display_value": "N/A (no booked riders)",
        }

    man_hour = float(man_hour)
    return {
        "triggered": man_hour < UTILIZATION_MIN,
        "man_hour": man_hour,
        "noshow_count": noshow_count,
        "display_value": f"{man_hour:.2f}",
    }

def rca_for_hour(
    row: pd.Series,
    store_dataframe: pd.DataFrame,
) -> dict[str, Any]:
    """Run every deterministic playbook check for one problem hour."""
    demand = check_demand(row)
    pileup = check_pileup(row, store_dataframe)
    booking = check_booking(row)
    utilization = check_utilization(row)

    triggered_flags: list[str] = []

    if demand["triggered"]:
        triggered_flags.append("demand spike")

    if pileup["triggered"]:
        if pileup["sustained"]:
            triggered_flags.append("sustained pileup")
        else:
            triggered_flags.append("pileup")

    if booking["triggered"]:
        triggered_flags.append("booking gap")

    if utilization["triggered"]:
        triggered_flags.append("utilization gap")

    return {
        "hour": int(row["hour"]),
        "avg_or2a": float(row["avg_or2a"]),
        "minutes_over_threshold": float(
            row["avg_or2a"] - OR2A_THRESHOLD_MIN
        ),
        "demand": demand,
        "pileup": pileup,
        "booking": booking,
        "utilization": utilization,
        "triggered_flags": triggered_flags,
    }

def format_number(value: float | int) -> str:
    """Format numbers cleanly without unnecessary trailing zeroes."""
    return f"{value:g}"

def format_minutes(value: float | int) -> str:
    """Format minute-based metrics to one decimal place for readable output."""
    return f"{value:.1f}"

def format_percentage(value: float | None) -> str:
    """Format a ratio as a percentage, or show N/A when undefined."""
    if value is None:
        return "N/A"

    return f"{value * 100:.1f}%"


def format_difference(value: float | None) -> str:
    """Format an order-volume difference from projection."""
    if value is None:
        return "N/A"

    return f"{value:+.1f}%"


def render_hour_block(
    result: dict[str, Any],
    store_label: str,
) -> str:
    """Render one RCA result using the required playbook output template."""
    demand = result["demand"]
    pileup = result["pileup"]
    booking = result["booking"]
    utilization = result["utilization"]

    demand_status = "YES" if demand["triggered"] else "NO"
    pileup_status = "YES" if pileup["triggered"] else "NO"

    pileup_detail = (
        f"{pileup['pileup_count']} orders carried from previous hour"
    )
    if pileup["sustained"]:
        pileup_detail += " + SUSTAINED"

    booking_detail = (
        f"{booking['booked_size']} of {booking['current_size']} slots booked "
        f"({format_percentage(booking['booking_ratio'])})"
    )

    utilization_detail = (
        f"man_hour ratio {utilization['display_value']} "
        f"({utilization['noshow_count']} no-shows)"
    )

    if result["triggered_flags"]:
        causes = ", ".join(result["triggered_flags"])
        summary = (
            f"OR2A was {format_minutes(result['minutes_over_threshold'])} "
            f"min over threshold due to {causes}."
        )
    else:
        summary = (
            f"OR2A was {format_minutes(result['minutes_over_threshold'])} "
            "min over threshold, but no playbook factor explains it; "
            "deeper investigation may be needed."
        )

    return (
        f"### {store_label} — Hour {result['hour']} — "
        f"avg OR2A: {format_minutes(result['avg_or2a'])} min "
        f"(threshold: {format_minutes(OR2A_THRESHOLD_MIN)} min)\n\n"
        f"1. Demand Spike: {demand_status} — "
        f"{demand['total_orders']} orders vs "
        f"{format_number(demand['order_projection'])} projected "
        f"({format_difference(demand['percent_difference'])})\n"
        f"2. Pileup: {pileup_status} — {pileup_detail}\n"
        "3. Supply:\n"
        f"   a. Booking: {booking_detail}\n"
        f"   b. Utilization: {utilization_detail}\n\n"
        f"**Summary**: {summary}"
    )

def get_problem_hours(
    dataframe: pd.DataFrame,
    store_id: str,
    analysis_date: str,
    hour_start: int | None = None,
    hour_end: int | None = None,
) -> pd.DataFrame:
    """Return sorted problem hours for one store, date, and optional window.

    A problem hour must meet both criteria in the agreed project definition:
    is_problem_hour = 1 and avg_or2a > OR2A_THRESHOLD_MIN.
    """
    store_rows = dataframe[
        (dataframe["store"] == store_id)
        & (dataframe["charge_date"].astype(str) == str(analysis_date))
    ]

    problem_hours = store_rows[
        (store_rows["is_problem_hour"] == 1)
        & (store_rows["avg_or2a"] > OR2A_THRESHOLD_MIN)
    ]

    if hour_start is not None:
        problem_hours = problem_hours[
            problem_hours["hour"] >= hour_start
        ]

    if hour_end is not None:
        problem_hours = problem_hours[
            problem_hours["hour"] <= hour_end
        ]

    return problem_hours.sort_values("hour").reset_index(drop=True)

def get_store_window(
    dataframe: pd.DataFrame,
    store_id: str,
    analysis_date: str,
    hour_start: int | None = None,
    hour_end: int | None = None,
) -> pd.DataFrame:
    """Return all store-hour rows in the requested date and hour window."""
    store_rows = dataframe[
        (dataframe["store"] == store_id)
        & (dataframe["charge_date"].astype(str) == str(analysis_date))
    ]

    if hour_start is not None:
        store_rows = store_rows[store_rows["hour"] >= hour_start]

    if hour_end is not None:
        store_rows = store_rows[store_rows["hour"] <= hour_end]

    return store_rows.sort_values("hour").reset_index(drop=True)


def store_rca(
    dataframe: pd.DataFrame,
    store_id: str,
    store_label: str,
    analysis_date: str,
    hour_start: int | None = None,
    hour_end: int | None = None,
) -> dict[str, Any]:
    """Build a deterministic store RCA response for a date or hour window."""
    store_window = get_store_window(
        dataframe,
        store_id,
        analysis_date,
        hour_start,
        hour_end,
    )

    if store_window.empty:
        return {
            "markdown": (
                f"No data is available for {store_label} on {analysis_date}."
            ),
            "rollup": None,
            "problem_hour_count": 0,
            "hour_results": [],
        }

    rollup = weighted_rollup(store_window)
    problem_hours = get_problem_hours(
        dataframe,
        store_id,
        analysis_date,
        hour_start,
        hour_end,
    )

    window_label = "all hours"
    if hour_start is not None or hour_end is not None:
        window_label = f"hours {hour_start}-{hour_end}"

    summary = (
        f"## {store_label} — {analysis_date} ({window_label})\n\n"
        f"- Total orders: {rollup['total_orders']}\n"
        f"- Weighted breach rate: "
        f"{format_percentage(rollup['weighted_breach_rate'])}\n"
        f"- Weighted avg OR2A: "
        f"{format_minutes(rollup['weighted_avg_or2a']) if rollup['weighted_avg_or2a'] is not None else 'N/A'} min\n"
        f"- Problem hours: {len(problem_hours)} "
        f"(threshold: {format_number(OR2A_THRESHOLD_MIN)} min; "
        "assumption)\n"
    )

    if problem_hours.empty:
        markdown = (
            f"{summary}\n"
            "No hours in this window meet the problem-hour definition: "
            "`is_problem_hour = 1` and `avg_or2a` above the threshold."
        )
        return {
            "markdown": markdown,
            "rollup": rollup,
            "problem_hour_count": 0,
            "hour_results": [],
        }

    store_day_rows = get_store_window(
        dataframe,
        store_id,
        analysis_date,
    )

    hour_results = [
        rca_for_hour(row, store_day_rows)
        for _, row in problem_hours.iterrows()
    ]

    hour_blocks = [
        render_hour_block(result, store_label)
        for result in hour_results
    ]

    markdown = f"{summary}\n" + "\n\n".join(hour_blocks)

    return {
        "markdown": markdown,
        "rollup": rollup,
        "problem_hour_count": len(problem_hours),
        "hour_results": hour_results,
    }

def city_summary(
    dataframe: pd.DataFrame,
    city_clean: str,
    city_label: str,
    analysis_date: str,
) -> dict[str, Any]:
    """Build a deterministic city-day summary and rank its worst stores."""
    city_rows = dataframe[
        (dataframe["city_clean"] == city_clean)
        & (dataframe["charge_date"].astype(str) == str(analysis_date))
    ]

    if city_rows.empty:
        return {
            "markdown": (
                f"No data is available for {city_label} on {analysis_date}."
            ),
            "rollup": None,
            "problem_hour_count": 0,
            "worst_stores": [],
        }

    rollup = weighted_rollup(city_rows)
    problem_hours = city_rows[
        (city_rows["is_problem_hour"] == 1)
        & (city_rows["avg_or2a"] > OR2A_THRESHOLD_MIN)
    ]

    store_summaries: list[dict[str, Any]] = []

    for store_id, store_rows in city_rows.groupby("store"):
        store_rollup = weighted_rollup(store_rows)

        store_summaries.append(
            {
                "store_id": store_id,
                "weighted_avg_or2a": store_rollup["weighted_avg_or2a"],
                "weighted_breach_rate": store_rollup["weighted_breach_rate"],
            }
        )

    # Stores with no valid avg_or2a sort last rather than causing a crash.
    worst_stores = sorted(
        store_summaries,
        key=lambda item: (
            item["weighted_avg_or2a"] is None,
            -(item["weighted_avg_or2a"] or 0),
        ),
    )[:5]

    worst_store_lines = "\n".join(
        (
            f"{index}. {store['store_id']} — "
            f"weighted avg OR2A: "
            f"{format_minutes(store['weighted_avg_or2a']) if store['weighted_avg_or2a'] is not None else 'N/A'} min; "
            f"weighted breach rate: "
            f"{format_percentage(store['weighted_breach_rate'])}"
        )
        for index, store in enumerate(worst_stores, start=1)
    )

    markdown = (
        f"## {city_label} — {analysis_date}\n\n"
        f"- Total orders: {rollup['total_orders']}\n"
        f"- Weighted breach rate: "
        f"{format_percentage(rollup['weighted_breach_rate'])}\n"
        f"- Weighted avg OR2A: "
        f"{format_minutes(rollup['weighted_avg_or2a']) if rollup['weighted_avg_or2a'] is not None else 'N/A'} min\n"
        f"- Problem hours: {len(problem_hours)} "
        f"(threshold: {format_number(OR2A_THRESHOLD_MIN)} min; "
        "assumption)\n\n"
        "### Five stores with the highest weighted avg OR2A\n\n"
        f"{worst_store_lines}"
    )

    return {
        "markdown": markdown,
        "rollup": rollup,
        "problem_hour_count": len(problem_hours),
        "worst_stores": worst_stores,
    }