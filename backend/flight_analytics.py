"""Read-only dashboard queries and scoring for saved simulator outcomes."""

import json
import sqlite3

from drone import Drone


ABORTED = "status IN ('DIVERTED', 'IN_FLIGHT', 'IDLE', 'ABORTED')"
FLIGHT_SORTS = {
    "recorded": "id", "route": "route_label", "model": "model_type", "outcome": "status",
    "battery": "battery_percent", "energy": "battery_per_mile", "route_efficiency": "route_efficiency",
    "danger": "peak_danger", "duration": "flight_hours", "score": "performance_score",
}
BATCH_SORTS = {
    "recorded": "last_id", "simulation": "simulation_id", "missions": "missions",
    "flights": "flights", "arrived": "arrived", "crashed": "crashed",
    "aborted": "aborted", "score": "average_score",
}
MODEL_SORTS = {
    "model": "model_type", "flights": "flights", "arrival_rate": "arrival_rate",
    "crash_rate": "crash_rate", "aborted": "aborted", "energy": "average_battery_per_mile",
    "route_efficiency": "average_route_efficiency", "score": "average_score",
    "scored_flights": "scored_flights",
}
# The simulator uses 40 as its high-danger threshold.
HIGH_DANGER = 40.0
METRICS = """
    WITH measured AS (
        SELECT *,
            COALESCE(origin, printf('%.2f, %.2f', start_lat, start_lon)) || ' → ' ||
                COALESCE(destination, printf('%.2f, %.2f', goal_lat, goal_lon)) AS route_label,
            100.0 - battery_percent AS battery_used,
            haversine_miles(start_lon, start_lat, goal_lon, goal_lat) AS direct_distance_miles
        FROM flight_history
        WHERE (:simulation_id IS NULL OR simulation_id = :simulation_id)
    ), efficiency AS (
        SELECT *,
            battery_used / NULLIF(flown_distance_miles, 0) AS battery_per_mile,
            CASE WHEN status = 'ARRIVED' AND direct_distance_miles > 0
                THEN MIN(100.0, 100.0 * direct_distance_miles / NULLIF(flown_distance_miles, 0))
            END AS route_efficiency
        FROM measured
    ), components AS (
        SELECT *,
            100.0 / (1.0 + peak_danger / :high_danger) AS safety_score,
            100.0 / (1.0 + battery_per_mile / :base_burn) AS energy_score
        FROM efficiency
    ), scored AS (
        SELECT *,
            CASE WHEN route_efficiency IS NOT NULL THEN
                :safety * safety_score + :energy * energy_score + :route * route_efficiency
            END AS performance_score
        FROM components
    )
"""


def _crash_reasons(connection: sqlite3.Connection, params: dict) -> list[dict]:
    return [dict(row) for row in connection.execute(METRICS + """
        SELECT CASE
            WHEN status_reason LIKE 'Exceeded weather limits%' THEN 'Weather limits exceeded'
            WHEN status_reason LIKE 'Battery depleted%' THEN 'Battery depleted'
            WHEN NULLIF(TRIM(status_reason), '') IS NULL THEN 'Unspecified'
            ELSE 'Other recorded reason'
        END AS reason, COUNT(*) AS flights
        FROM scored WHERE status = 'CRASHED'
        GROUP BY reason ORDER BY flights DESC, reason
    """, params)]


def dashboard_data(
    connection: sqlite3.Connection, view: str, sort: str, descending: bool,
    page: int, limit: int, simulation_id: str | None, weights: tuple[float, float, float],
) -> dict:
    safety, energy, route = (weight / sum(weights) for weight in weights)
    params = dict(
        simulation_id=simulation_id, safety=safety, energy=energy, route=route,
        high_danger=HIGH_DANGER, base_burn=Drone.BASE_BURN_PER_MILE,
        limit=limit + 1, offset=(page - 1) * limit,
    )
    direction = "DESC" if descending else "ASC"
    if view == "analytics":
        column = MODEL_SORTS.get(sort, "average_score")
        models = connection.execute(METRICS + f"""
            SELECT model_type, COUNT(*) AS flights,
                100.0 * AVG(status = 'ARRIVED') AS arrival_rate,
                100.0 * AVG(status = 'CRASHED') AS crash_rate,
                COUNT(*) FILTER (WHERE {ABORTED}) AS aborted,
                COUNT(performance_score) AS scored_flights,
                AVG(battery_per_mile) FILTER (WHERE status = 'ARRIVED') AS average_battery_per_mile,
                AVG(route_efficiency) AS average_route_efficiency,
                AVG(performance_score) AS average_score
            FROM scored GROUP BY model_type ORDER BY {column} {direction} NULLS LAST, model_type
        """, params)
        return {"models": [dict(row) for row in models], "crash_reasons": _crash_reasons(connection, params)}

    if view == "mass" and simulation_id is None:
        column = BATCH_SORTS.get(sort, "last_id")
        rows = connection.execute(METRICS + f"""
            SELECT simulation_id, MAX(id) AS last_id, MAX(recorded_at) AS recorded_at,
                COUNT(DISTINCT mission_number) AS missions, COUNT(*) AS flights,
                COUNT(*) FILTER (WHERE status = 'ARRIVED') AS arrived,
                COUNT(*) FILTER (WHERE status = 'CRASHED') AS crashed,
                COUNT(*) FILTER (WHERE {ABORTED}) AS aborted,
                AVG(performance_score) AS average_score
            FROM scored WHERE simulation_id IS NOT NULL GROUP BY simulation_id
            ORDER BY {column} {direction} NULLS LAST, last_id DESC LIMIT :limit OFFSET :offset
        """, params).fetchall()
        return {"batches": [dict(row) for row in rows[:limit]], "has_more": len(rows) > limit}

    condition = {
        "crashes": "status = 'CRASHED'", "best": "performance_score IS NOT NULL", "aborted": ABORTED,
    }.get(view, "1 = 1")
    column = FLIGHT_SORTS.get(sort, "performance_score" if view == "best" else "id")
    ranking = ", ROW_NUMBER() OVER (ORDER BY performance_score DESC, id DESC) AS performance_rank" if view == "best" else ""
    rows = connection.execute(METRICS + f"""
        SELECT * {ranking} FROM scored WHERE {condition}
        ORDER BY {column} {direction} NULLS LAST, id DESC LIMIT :limit OFFSET :offset
    """, params).fetchall()
    flights = []
    for row in rows[:limit]:
        flight = dict(row)
        del flight["fingerprint"]
        telemetry = flight.pop("telemetry_summary")
        flight["telemetry"] = json.loads(telemetry) if telemetry else None
        flight["popup_storm_injected"] = bool(flight["popup_storm_injected"])
        flights.append(flight)
    return {
        "flights": flights, "has_more": len(rows) > limit,
        "crash_reasons": _crash_reasons(connection, params) if view == "crashes" else [],
    }
