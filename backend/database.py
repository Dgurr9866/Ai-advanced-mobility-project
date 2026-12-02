"""Persistent storage for completed simulation outcomes."""

from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from typing import Iterable

from flight_analytics import dashboard_data
from geo_utils import haversine_miles


class FlightHistoryDatabase:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection, connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS flight_history (
                    id INTEGER PRIMARY KEY,
                    fingerprint TEXT NOT NULL UNIQUE,
                    recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    flight_id TEXT NOT NULL,
                    simulation_id TEXT,
                    mission_number INTEGER,
                    model_type TEXT NOT NULL,
                    weather_source TEXT NOT NULL,
                    popup_storm_injected INTEGER NOT NULL,
                    origin TEXT,
                    destination TEXT,
                    start_lon REAL NOT NULL,
                    start_lat REAL NOT NULL,
                    goal_lon REAL NOT NULL,
                    goal_lat REAL NOT NULL,
                    status TEXT NOT NULL,
                    status_reason TEXT,
                    battery_percent REAL NOT NULL,
                    flight_hours REAL NOT NULL,
                    peak_danger REAL NOT NULL,
                    planned_distance_miles REAL NOT NULL,
                    flown_distance_miles REAL NOT NULL,
                    estimated_arrival_battery REAL NOT NULL,
                    reroute_count INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS flight_history_simulation
                    ON flight_history (simulation_id, id);
            """)
            # Serialize migrations when multiple backend workers start together.
            connection.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(flight_history)")}
            if "telemetry_summary" not in columns:
                connection.execute("ALTER TABLE flight_history ADD COLUMN telemetry_summary TEXT")

    def record(self, outcomes: Iterable[dict]) -> None:
        # Prepare all rows before taking the write lock.
        rows = list(outcomes)
        if not rows:
            return
        with closing(self._connect()) as connection, connection:
            connection.executemany("""
                INSERT INTO flight_history (
                    fingerprint, flight_id, simulation_id, mission_number, model_type,
                    weather_source, popup_storm_injected, origin, destination,
                    start_lon, start_lat, goal_lon, goal_lat, status, status_reason,
                    battery_percent, flight_hours, peak_danger, planned_distance_miles,
                    flown_distance_miles, estimated_arrival_battery, reroute_count, telemetry_summary
                ) VALUES (
                    :fingerprint, :flight_id, :simulation_id, :mission_number, :model_type,
                    :weather_source, :popup_storm_injected, :origin, :destination,
                    :start_lon, :start_lat, :goal_lon, :goal_lat, :status, :status_reason,
                    :battery_percent, :flight_hours, :peak_danger, :planned_distance_miles,
                    :flown_distance_miles, :estimated_arrival_battery, :reroute_count, :telemetry_summary
                ) ON CONFLICT (fingerprint) DO UPDATE SET telemetry_summary = excluded.telemetry_summary
                WHERE flight_history.telemetry_summary IS NULL AND excluded.telemetry_summary IS NOT NULL
            """, [{"telemetry_summary": None, **row} for row in rows])

    def list_flights(self, limit: int, before_id: int | None, simulation_id: str | None) -> dict:
        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT * FROM flight_history
                WHERE (:before_id IS NULL OR id < :before_id)
                    AND (:simulation_id IS NULL OR simulation_id = :simulation_id)
                ORDER BY id DESC
                LIMIT :limit
            """, dict(before_id=before_id, simulation_id=simulation_id, limit=limit + 1)).fetchall()

        flights = []
        for row in rows[:limit]:
            flight = dict(row)
            del flight["fingerprint"]
            del flight["telemetry_summary"]
            flight["popup_storm_injected"] = bool(flight["popup_storm_injected"])
            flights.append(flight)
        return {
            "flights": flights,
            "next_before_id": flights[-1]["id"] if len(rows) > limit else None,
        }

    def summary(self, simulation_id: str | None) -> dict:
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN")
            totals = connection.execute("""
                SELECT COUNT(*) AS total_flights,
                    COUNT(DISTINCT simulation_id) AS mass_simulations,
                    ROUND(AVG(battery_percent), 1) AS average_battery_percent,
                    ROUND(AVG(flight_hours), 2) AS average_flight_hours,
                    ROUND(AVG(peak_danger), 1) AS average_peak_danger
                FROM flight_history
                WHERE (? IS NULL OR simulation_id = ?)
            """, (simulation_id, simulation_id)).fetchone()
            outcomes = connection.execute("""
                SELECT status, COUNT(*) AS total FROM flight_history
                WHERE (? IS NULL OR simulation_id = ?) GROUP BY status
            """, (simulation_id, simulation_id)).fetchall()
        return {**dict(totals), "outcomes": {row["status"]: row["total"] for row in outcomes}}

    def dashboard(
        self, view: str, sort: str, descending: bool, page: int, limit: int,
        simulation_id: str | None, weights: tuple[float, float, float],
    ) -> dict:
        with closing(self._connect()) as connection, connection:
            connection.create_function("haversine_miles", 4, haversine_miles, deterministic=True)
            connection.execute("BEGIN")
            return dashboard_data(connection, view, sort, descending, page, limit, simulation_id, weights)


def flight_record(
    plan: dict,
    model_type: str,
    drone: dict,
    weather_source: str,
    simulation_id: str | None = None,
    mission_number: int | None = None,
    origin: str | None = None,
    destination: str | None = None,
) -> dict:
    """Convert the existing plan and simulation response into a history row."""
    route = plan["route_geojson"]["geometry"]["coordinates"]
    trail = drone["flown_trail_geojson"]["geometry"]["coordinates"]
    telemetry = drone["telemetry_log"]
    summary = plan["summary"]
    # A rerun with different results remains visible, while identical retries collapse.
    identity = json.dumps(
        [plan["flight_id"], simulation_id, model_type, weather_source, drone],
        sort_keys=True, separators=(",", ":"),
    )
    return {
        "fingerprint": sha256(identity.encode()).hexdigest(),
        "flight_id": plan["flight_id"],
        "simulation_id": simulation_id,
        "mission_number": mission_number,
        "model_type": model_type,
        "weather_source": weather_source,
        "popup_storm_injected": drone["popup_storm_injected"],
        "origin": origin,
        "destination": destination,
        "start_lon": route[0][0],
        "start_lat": route[0][1],
        "goal_lon": route[-1][0],
        "goal_lat": route[-1][1],
        "status": drone["status"],
        "status_reason": drone["status_reason"],
        "battery_percent": drone["battery_percent"],
        "flight_hours": round(drone["sim_time_hours"] - plan.get("time_step_hours", 0), 2),
        "peak_danger": drone["max_danger_encountered"],
        "planned_distance_miles": summary["distance_miles"],
        "flown_distance_miles": round(sum(haversine_miles(*start, *end) for start, end in zip(trail, trail[1:])), 2),
        "estimated_arrival_battery": summary["estimated_arrival_battery"],
        "reroute_count": sum(step["action"] == "REROUTE_ASTAR" for step in telemetry),
        "telemetry_summary": json.dumps({
            "final_position": drone.get("position"),
            "telemetry_steps": len(telemetry),
            "peak_wind_mph": max((step["wind_speed_mph"] for step in telemetry if "wind_speed_mph" in step), default=None),
            "peak_headwind_mph": max((step["headwind_mph"] for step in telemetry if "headwind_mph" in step), default=None),
            "peak_rain_in_hr": max((step["rain_inches_per_hour"] for step in telemetry if "rain_inches_per_hour" in step), default=None),
            "reroutes_requested": sum(
                step.get("requested_action", step["action"]) == "REROUTE_ASTAR" for step in telemetry
            ),
        }),
    }


flight_history = FlightHistoryDatabase(
    os.environ.get("FLIGHT_HISTORY_DB_PATH", Path(__file__).parent / "data" / "flight_history.sqlite3")
)
