"""Unit tests for deterministic RCA rules."""

import pandas as pd

from app.rca_engine import (
    check_booking,
    check_demand,
    check_pileup,
    check_utilization,
    get_problem_hours,
    rca_for_hour,
    render_hour_block,
    weighted_rollup,
)


def test_weighted_rollup_uses_order_weights() -> None:
    """A high-volume hour must influence the OR2A average more."""
    dataframe = pd.DataFrame(
        [
            {
                "total_orders": 100,
                "breached_count": 20,
                "avg_or2a": 10.0,
            },
            {
                "total_orders": 10,
                "breached_count": 1,
                "avg_or2a": 2.0,
            },
        ]
    )

    result = weighted_rollup(dataframe)

    assert result["total_orders"] == 110
    assert result["breached_count"] == 21
    assert result["weighted_breach_rate"] == 21 / 110

    # This is (10.0 * 100 + 2.0 * 10) / 110, not the simple average of 6.0.
    assert result["weighted_avg_or2a"] == 9.272727272727273


def test_weighted_rollup_excludes_null_or2a_rows() -> None:
    """Null OR2A rows are excluded from both OR2A numerator and denominator."""
    dataframe = pd.DataFrame(
        [
            {
                "total_orders": 100,
                "breached_count": 20,
                "avg_or2a": 10.0,
            },
            {
                "total_orders": 50,
                "breached_count": 5,
                "avg_or2a": None,
            },
        ]
    )

    result = weighted_rollup(dataframe)

    # Breach rate still uses all orders, as it comes from the gold-table counts.
    assert result["total_orders"] == 150
    assert result["weighted_breach_rate"] == 25 / 150

    # OR2A uses only the row with a known value: (10.0 * 100) / 100.
    assert result["weighted_avg_or2a"] == 10.0


def test_demand_at_exact_boundary_is_not_a_spike() -> None:
    """Exactly 110% of projection is not above the strict threshold."""
    row = pd.Series(
        {
            "total_orders": 110,
            "order_projection": 100,
        }
    )

    result = check_demand(row)

    assert result["triggered"] is False
    assert result["percent_difference"] == 10.000000000000009


def test_demand_above_boundary_is_a_spike() -> None:
    """More than 110% of projection triggers demand spike."""
    row = pd.Series(
        {
            "total_orders": 111,
            "order_projection": 100,
        }
    )

    result = check_demand(row)

    assert result["triggered"] is True
    assert result["percent_difference"] == 11.00000000000001


def test_demand_with_zero_projection_does_not_divide_by_zero() -> None:
    """A zero forecast produces no percentage but still applies the flag rule."""
    row = pd.Series(
        {
            "total_orders": 5,
            "order_projection": 0,
        }
    )

    result = check_demand(row)

    assert result["triggered"] is True
    assert result["percent_difference"] is None


def test_pileup_is_sustained_after_three_consecutive_hours() -> None:
    """A three-hour consecutive pileup run marks every hour as sustained."""
    store_rows = pd.DataFrame(
        [
            {
                "charge_date": "2026-04-22",
                "hour": 7,
                "pileup_flag": 1,
                "pileup_count": 3,
            },
            {
                "charge_date": "2026-04-22",
                "hour": 5,
                "pileup_flag": 1,
                "pileup_count": 2,
            },
            {
                "charge_date": "2026-04-22",
                "hour": 6,
                "pileup_flag": 1,
                "pileup_count": 4,
            },
        ]
    )

    hour_five = store_rows[store_rows["hour"] == 5].iloc[0]

    result = check_pileup(hour_five, store_rows)

    assert result["triggered"] is True
    assert result["sustained"] is True


def test_pileup_gap_breaks_a_sustained_run() -> None:
    """A missing clock hour prevents a pileup run from being sustained."""
    store_rows = pd.DataFrame(
        [
            {
                "charge_date": "2026-04-22",
                "hour": 5,
                "pileup_flag": 1,
                "pileup_count": 2,
            },
            {
                "charge_date": "2026-04-22",
                "hour": 6,
                "pileup_flag": 1,
                "pileup_count": 3,
            },
            {
                "charge_date": "2026-04-22",
                "hour": 8,
                "pileup_flag": 1,
                "pileup_count": 1,
            },
        ]
    )

    hour_eight = store_rows[store_rows["hour"] == 8].iloc[0]

    result = check_pileup(hour_eight, store_rows)

    assert result["triggered"] is True
    assert result["sustained"] is False


def test_booking_gap_boundary_and_zero_capacity() -> None:
    """Booking must be strictly below 90%, and zero capacity is safe."""
    at_boundary = check_booking(
        pd.Series({"booked_size": 9, "current_size": 10})
    )
    zero_capacity = check_booking(
        pd.Series({"booked_size": 0, "current_size": 0})
    )

    assert at_boundary["triggered"] is False
    assert at_boundary["booking_ratio"] == 0.9

    assert zero_capacity["triggered"] is False
    assert zero_capacity["booking_ratio"] is None


def test_utilization_boundary_and_null_value() -> None:
    """Utilization at 0.85 is healthy; null means no booked riders."""
    at_boundary = check_utilization(
        pd.Series({"man_hour": 0.85, "noshow_count": 2})
    )
    no_booked_riders = check_utilization(
        pd.Series({"man_hour": None, "noshow_count": 4})
    )

    assert at_boundary["triggered"] is False
    assert at_boundary["display_value"] == "0.85"

    assert no_booked_riders["triggered"] is False
    assert no_booked_riders["man_hour"] is None
    assert no_booked_riders["display_value"] == "N/A (no booked riders)"
    assert no_booked_riders["noshow_count"] == 4

def test_rendered_block_includes_all_required_checks() -> None:
    """The fixed output template includes every playbook check, even when NO."""
    store_rows = pd.DataFrame(
        [
            {
                "charge_date": "2026-04-22",
                "hour": 8,
                "total_orders": 100,
                "order_projection": 100,
                "pileup_flag": 0,
                "pileup_count": 0,
                "booked_size": 10,
                "current_size": 10,
                "man_hour": 0.90,
                "noshow_count": 0,
                "avg_or2a": 6.0,
            }
        ]
    )

    result = rca_for_hour(store_rows.iloc[0], store_rows)
    markdown = render_hour_block(result, "STORE_001")

    assert "### STORE_001 — Hour 8" in markdown
    assert "1. Demand Spike: NO" in markdown
    assert "2. Pileup: NO" in markdown
    assert "3. Supply:" in markdown
    assert "a. Booking: 10 of 10 slots booked (100.0%)" in markdown
    assert "b. Utilization: man_hour ratio 0.90 (0 no-shows)" in markdown
    assert (
        "no playbook factor explains it; deeper investigation may be needed."
        in markdown
    )


def test_problem_hours_require_both_conditions() -> None:
    """The raw flag alone is not enough to make a store-hour a problem hour."""
    dataframe = pd.DataFrame(
        [
            {
                "store": "STORE_001",
                "charge_date": "2026-04-22",
                "hour": 8,
                "is_problem_hour": 1,
                "avg_or2a": 6.0,
            },
            {
                "store": "STORE_001",
                "charge_date": "2026-04-22",
                "hour": 9,
                "is_problem_hour": 1,
                "avg_or2a": 5.0,
            },
            {
                "store": "STORE_001",
                "charge_date": "2026-04-22",
                "hour": 10,
                "is_problem_hour": 0,
                "avg_or2a": 8.0,
            },
        ]
    )

    result = get_problem_hours(
        dataframe,
        "STORE_001",
        "2026-04-22",
    )

    assert result["hour"].tolist() == [8]