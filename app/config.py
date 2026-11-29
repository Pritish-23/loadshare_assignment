"""Central configuration for deterministic RCA rules.

Values marked ASSUMPTION come from the take-home plan rather than an
unambiguous source-data definition.
"""

from datetime import date


# ASSUMPTION: The metric documentation mentions a typical 5-8 minute range.
# We use the low end until Loadshare confirms the client-specific threshold.
OR2A_THRESHOLD_MIN = 5.0

# A demand spike occurs only when actual orders are strictly above 110%
# of the hour's order projection.
DEMAND_SPIKE_FACTOR = 1.10

# A booking gap occurs when fewer than 90% of available slots are booked.
BOOKING_GAP_MIN = 0.90

# A utilization gap occurs when the man_hour ratio is below 85%.
UTILIZATION_MIN = 0.85

# A pileup is sustained when it appears in at least this many consecutive hours.
SUSTAINED_PILEUP_HOURS = 3

# The provided CSV contains data for this date only.
DEFAULT_DATE = date(2026, 4, 22)

# ASSUMPTION: Human-friendly hour ranges for phrases such as "morning hours".
# Ranges are inclusive at both ends.
HOUR_BUCKETS: dict[str, tuple[int, int]] = {
    "morning": (5, 11),
    "afternoon": (12, 16),
    "evening": (17, 20),
    "night": (21, 23),
    "late night": (0, 4),
}

# The table name is shared by the DuckDB and SQLite data-access paths.
GOLD_TABLE_NAME = "quick_commerce_orders_gold"