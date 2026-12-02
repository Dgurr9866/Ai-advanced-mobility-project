import argparse
import csv
import json
import math
import os
import sqlite3

from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean


BENCHMARK_DIR = Path(__file__).parent
RESULTS_DIR = BENCHMARK_DIR / "results"

DATABASE_PATH = Path(
    os.environ.get("FLIGHT_HISTORY_DB_PATH")
    or BENCHMARK_DIR.parent / "data" / "flight_history.sqlite3"
)

MODELS = [
    "baseline",
    "physics_fallback",
    "hybrid_ml",
    "rl_qlearning",
    "safe_eco",
    "safe_fast",
    "eco_fast",
]

WEIGHTS = {
    "crash_avoidance": 50,
    "danger": 20,
    "completion": 15,
    "battery": 10,
    "duration": 5,
}

# Same danger reference used by flight_analytics.py.
HIGH_DANGER = 40.0

# Partial mission completion credit for safe diversions.
DIVERSION_CREDIT = 0.25

# Account for rounding in stored coordinates.
POSITION_TOLERANCE = 0.00001


# ==========================================
# DATA LOADING
# ==========================================

def load_benchmark(filename=None):

    if filename:
        path = Path(filename)

    else:
        files = sorted(
            RESULTS_DIR.glob("benchmark_*.json")
        )

        if not files:
            raise FileNotFoundError(
                "No benchmark logs found."
            )

        path = files[-1]

    print(f"Loading benchmark: {path.name}")

    benchmark = json.loads(
        path.read_text(encoding="utf-8")
    )

    return benchmark, path


def load_flights(benchmark):

    flights = {}
    batches = []

    database_uri = (
        DATABASE_PATH.resolve().as_uri() + "?mode=ro"
    )

    with sqlite3.connect(
        database_uri,
        uri=True
    ) as connection:

        connection.row_factory = sqlite3.Row

        for record in benchmark["records"]:

            if record["type"] != "mass":
                continue

            simulation_id = record.get("simulation_id")

            if not simulation_id:
                continue

            batches.append(record)

            rows = connection.execute("""
                SELECT *
                FROM flight_history
                WHERE simulation_id = ?
            """, (simulation_id,)).fetchall()

            for row in rows:

                flight = dict(row)

                flight["popup_storm_requested"] = (
                    record["popup_storm_requested"]
                )

                flights[flight["id"]] = flight

    return list(flights.values()), batches


# ==========================================
# TELEMETRY AND CRASH CLASSIFICATION
# ==========================================

def get_telemetry(flight):

    raw = flight.get("telemetry_summary")

    if not raw:
        return {}

    try:

        telemetry = json.loads(raw)

        if isinstance(telemetry, dict):
            return telemetry

    except (ValueError, TypeError):
        pass

    return {}


def get_crash_type(flight):

    if flight["status"] != "CRASHED":
        return None

    telemetry = get_telemetry(flight)

    flight_hours = flight.get("flight_hours")
    distance = flight.get("flown_distance_miles")
    steps = telemetry.get("telemetry_steps")
    position = telemetry.get("final_position")

    moved = None

    # Check whether the drone's final position
    # differs from its original starting position.
    if isinstance(position, (list, tuple)):

        if len(position) >= 2:

            moved = (
                abs(position[0] - flight["start_lon"])
                > POSITION_TOLERANCE

                or

                abs(position[1] - flight["start_lat"])
                > POSITION_TOLERANCE
            )

    # Any recorded flight progression indicates
    # that this was not an immediate failure.
    if (
        (flight_hours is not None and flight_hours > 0)
        or (distance is not None and distance > 0)
        or moved is True
    ):
        return "IN_FLIGHT_CRASH"

    # Confirm immediate failure using multiple fields.
    if (
        flight_hours == 0
        and distance == 0
        and steps == 0
        and moved is False
    ):
        return "DEPARTURE_FAILURE"

    # Do not guess when telemetry is insufficient.
    return "UNCLASSIFIED_CRASH"


def has_valid_danger(flight):

    telemetry = get_telemetry(flight)

    # Immediate crashes do not record the fatal
    # weather conditions in peak danger.
    if get_crash_type(flight) == "DEPARTURE_FAILURE":
        return False

    if (
        flight["status"] == "CRASHED"
        and telemetry.get("telemetry_steps") == 0
    ):
        return False

    if (
        get_crash_type(flight) == "UNCLASSIFIED_CRASH"
        and flight["peak_danger"] == 0
    ):
        return False

    return True


# ==========================================
# DATABASE VERIFICATION
# ==========================================

def group_missions(flights):

    missions = defaultdict(list)

    for flight in flights:

        key = (
            flight["simulation_id"],
            flight["mission_number"],
        )

        missions[key].append(flight)

    return missions


def verify_flights(benchmark, flights, batches):

    print("\n========== DATABASE VERIFICATION ==========")

    expected = benchmark["expected_flights"]
    completed = benchmark["completed_flights"]

    print(f"Expected flights: {expected}")
    print(f"Completed flights: {completed}")
    print(f"Database records found: {len(flights)}")
    print(f"Failed requests: {benchmark['failed_requests']}")
    print(f"Benchmark finished: {benchmark.get('finished', False)}")

    problems = []
    missions = group_missions(flights)

    if len(flights) != expected:
        problems.append("Incorrect database flight count.")

    if len(flights) != completed:
        problems.append("Database and runner counts differ.")

    if benchmark["failed_requests"] > 0:
        problems.append("Some benchmark requests failed.")

    if not benchmark.get("finished", False):
        problems.append("Benchmark did not finish.")

    if any(
        batch.get("mission_errors")
        for batch in batches
    ):
        problems.append("Runner reported mission errors.")

    expected_batches = (
        benchmark["configuration"]["mass"] * 2
    )

    if len(batches) != expected_batches:
        problems.append("Incorrect number of batches.")

    simulation_ids = [
        batch["simulation_id"]
        for batch in batches
    ]

    if len(set(simulation_ids)) != len(simulation_ids):
        problems.append("Duplicate simulation IDs.")

    # Verify each batch contains the expected missions.
    for batch in batches:

        matching = [
            key for key in missions
            if key[0] == batch["simulation_id"]
        ]

        if len(matching) != batch["requested_missions"]:

            problems.append(
                f"Batch {batch['simulation_id']}: "
                "Incorrect mission count."
            )

    # Verify every mission has seven unique models.
    for key, results in missions.items():

        counts = Counter(
            flight["model_type"]
            for flight in results
        )

        for model in MODELS:

            if counts[model] != 1:

                problems.append(
                    f"Mission {key}: "
                    f"{model} appears {counts[model]} times."
                )

        unexpected = set(counts) - set(MODELS)

        if unexpected:
            problems.append(
                f"Mission {key}: Unexpected models."
            )

        if key[1] is None:
            problems.append(
                f"Mission {key}: Missing mission number."
            )

        routes = {
            (
                flight["start_lon"],
                flight["start_lat"],
                flight["goal_lon"],
                flight["goal_lat"],
            )
            for flight in results
        }

        if len(routes) != 1:
            problems.append(
                f"Mission {key}: Different route endpoints."
            )

        weather_sources = {
            flight["weather_source"]
            for flight in results
        }

        if len(weather_sources) != 1:
            problems.append(
                f"Mission {key}: Different weather sources."
            )

        if any(
            flight["popup_storm_injected"]
            and not flight["popup_storm_requested"]
            for flight in results
        ):
            problems.append(
                f"Mission {key}: Unexpected storm injection."
            )

        storm_flags = {
            bool(flight["popup_storm_injected"])
            for flight in results
        }

        if len(storm_flags) != 1:
            problems.append(
                f"Mission {key}: Inconsistent storm flags."
            )

        # Verify numeric fields required for grading.
        for flight in results:

            for field in [
                "battery_percent",
                "flight_hours",
                "peak_danger",
                "flown_distance_miles",
                "reroute_count",
            ]:

                value = flight.get(field)

                if (
                    not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    or value < 0
                ):
                    problems.append(
                        f"Flight {flight['id']}: "
                        f"Invalid {field}."
                    )

            if (
                isinstance(
                    flight.get("battery_percent"),
                    (int, float)
                )
                and flight["battery_percent"] > 100
            ):
                problems.append(
                    f"Flight {flight['id']}: "
                    "Battery exceeds 100%."
                )

    expected_per_setting = expected // 2

    storm_enabled = sum(
        bool(flight["popup_storm_requested"])
        for flight in flights
    )

    storm_disabled = len(flights) - storm_enabled

    if (
        storm_enabled != expected_per_setting
        or storm_disabled != expected_per_setting
    ):
        problems.append("Incorrect storm-setting distribution.")

    print(f"Total missions found: {len(missions)}")

    if problems:

        print("\nVERIFICATION FAILED")

        for problem in problems:
            print(f"  - {problem}")

        return False

    print("\nVERIFICATION PASSED")
    print("All seven models present in every mission.")
    print("Route endpoints consistent within every mission.")
    print("Weather sources consistent within every mission.")
    print("Storm injection flags consistent.")
    print("Storm-setting distribution verified.")

    return True


# ==========================================
# PERFORMANCE STATISTICS
# ==========================================

def average_or_none(values):

    values = list(values)

    return mean(values) if values else None


def calculate_stats(flights):

    total = len(flights)

    if not total:
        return None

    arrived = [
        flight for flight in flights
        if flight["status"] == "ARRIVED"
    ]

    diverted = [
        flight for flight in flights
        if flight["status"] == "DIVERTED"
    ]

    crashed = [
        flight for flight in flights
        if flight["status"] == "CRASHED"
    ]

    crash_types = Counter(
        get_crash_type(flight)
        for flight in crashed
    )

    danger_flights = [
        flight for flight in flights
        if has_valid_danger(flight)
    ]

    return {
        "total_flights": total,

        "arrived": len(arrived),
        "diverted": len(diverted),
        "crashed": len(crashed),

        "departure_failures":
            crash_types["DEPARTURE_FAILURE"],

        "inflight_crashes":
            crash_types["IN_FLIGHT_CRASH"],

        "unclassified_crashes":
            crash_types["UNCLASSIFIED_CRASH"],

        "other_outcomes":
            total - len(arrived)
            - len(diverted) - len(crashed),

        "storm_injected_flights": sum(
            bool(flight["popup_storm_injected"])
            for flight in flights
        ),

        "arrival_rate":
            len(arrived) / total * 100,

        "crash_rate":
            len(crashed) / total * 100,

        "diversion_rate":
            len(diverted) / total * 100,

        "safe_outcome_rate":
            (len(arrived) + len(diverted))
            / total * 100,

        "average_peak_danger": average_or_none(
            flight["peak_danger"]
            for flight in danger_flights
        ),

        "danger_sample_size": len(danger_flights),

        "average_arrival_battery": average_or_none(
            flight["battery_percent"]
            for flight in arrived
        ),

        "average_flight_hours": average_or_none(
            flight["flight_hours"]
            for flight in arrived
        ),

        "average_reroutes": mean(
            flight["reroute_count"]
            for flight in flights
        ),

        "average_flown_distance": average_or_none(
            flight["flown_distance_miles"]
            for flight in arrived
        ),

        "average_battery_used_per_mile":
            average_or_none(
                (100 - flight["battery_percent"])
                / flight["flown_distance_miles"]

                for flight in arrived

                if flight["flown_distance_miles"] > 0
            ),
    }


def format_value(value, suffix=""):

    if value is None:
        return "N/A"

    return f"{value:.2f}{suffix}"


def percent_change(value, baseline):

    if (
        value is None
        or baseline is None
        or baseline == 0
    ):
        return None

    return (value - baseline) / baseline * 100


def compare_baseline(result, baseline):

    if not baseline:
        return {}

    return {
        "arrival_rate_change_pp":
            result["arrival_rate"]
            - baseline["arrival_rate"],

        "crash_rate_change_pp":
            result["crash_rate"]
            - baseline["crash_rate"],

        "safe_outcome_rate_change_pp":
            result["safe_outcome_rate"]
            - baseline["safe_outcome_rate"],

        "peak_danger_change_percent":
            percent_change(
                result["average_peak_danger"],
                baseline["average_peak_danger"],
            ),

        "arrival_battery_change_percent":
            percent_change(
                result["average_arrival_battery"],
                baseline["average_arrival_battery"],
            ),

        "flight_time_change_percent":
            percent_change(
                result["average_flight_hours"],
                baseline["average_flight_hours"],
            ),
    }


def display_report(flights, title):

    print(f"\n========== {title} ==========")
    print(f"Total flights: {len(flights)}")

    if not flights:
        print("No flights available.")
        return []

    stats = {}

    for model in MODELS:

        results = [
            flight for flight in flights
            if flight["model_type"] == model
        ]

        stats[model] = calculate_stats(results)

    baseline = stats["baseline"]
    report_rows = []

    for model in MODELS:

        result = stats[model]

        if result is None:
            continue

        print(f"\n{model.upper()}")
        print("-" * 45)

        print(f"Total flights: {result['total_flights']}")
        print(f"Arrived: {result['arrived']}")
        print(f"Diverted: {result['diverted']}")
        print(f"Crashed: {result['crashed']}")
        print(f"Departure failures: {result['departure_failures']}")
        print(f"In-flight crashes: {result['inflight_crashes']}")
        print(f"Unclassified crashes: {result['unclassified_crashes']}")
        print(f"Other outcomes: {result['other_outcomes']}")
        print(f"Storm-injected flights: {result['storm_injected_flights']}")

        print(f"Arrival rate: {result['arrival_rate']:.2f}%")
        print(f"Crash rate: {result['crash_rate']:.2f}%")
        print(f"Diversion rate: {result['diversion_rate']:.2f}%")
        print(f"Safe outcome rate: {result['safe_outcome_rate']:.2f}%")

        print(
            "Average peak danger:",
            format_value(result["average_peak_danger"])
        )

        print(
            "Danger samples:",
            result["danger_sample_size"]
        )

        print(
            "Average arrival battery:",
            format_value(
                result["average_arrival_battery"], "%"
            )
        )

        print(
            "Average successful flight time:",
            format_value(
                result["average_flight_hours"], "h"
            )
        )

        print(
            "Average flown distance:",
            format_value(
                result["average_flown_distance"], " miles"
            )
        )

        print(
            "Average battery used per mile:",
            format_value(
                result["average_battery_used_per_mile"],
                "%/mile"
            )
        )

        print(
            f"Average reroutes: "
            f"{result['average_reroutes']:.2f}"
        )

        comparison = compare_baseline(
            result, baseline
        )

        if model != "baseline":

            print("\nCompared to baseline:")

            for metric, value in comparison.items():

                suffix = (
                    " percentage points"
                    if metric.endswith("_pp")
                    else "%"
                )

                formatted = (
                    f"{value:+.2f}{suffix}"
                    if value is not None
                    else "N/A"
                )

                print(f"  {metric}: {formatted}")

        report_rows.append({
            "model": model,
            **result,
            **comparison,
        })

    return report_rows


# ==========================================
# FAILURE AND DIVERSION ANALYSIS
# ==========================================

def display_failure_analysis(flights):

    print("\n========== FAILURE ANALYSIS ==========")

    categories = {
        "DEPARTURE_FAILURE": [],
        "IN_FLIGHT_CRASH": [],
        "UNCLASSIFIED_CRASH": [],
        "DIVERTED": [],
        "OTHER_OUTCOME": [],
    }

    for flight in flights:

        status = flight["status"]

        if status == "CRASHED":

            category = get_crash_type(flight)

            categories[category].append(flight)

        elif status == "DIVERTED":

            categories["DIVERTED"].append(flight)

        elif status != "ARRIVED":

            categories["OTHER_OUTCOME"].append(flight)

    failure_rows = []

    for category, results in categories.items():

        print(f"\n--- {category} ---")
        print(f"Total events: {len(results)}")

        if not results:
            print("None recorded.")
            continue

        reasons = Counter(
            flight["status_reason"] or "Unknown"
            for flight in results
        )

        print("\nReason breakdown:")

        for reason, count in reasons.most_common():
            print(f"  {reason}: {count}")

        for flight in results:

            telemetry = get_telemetry(flight)

            event = {
                "category": category,
                "model": flight["model_type"],
                "simulation_id": flight["simulation_id"],
                "mission_number": flight["mission_number"],
                "origin": flight["origin"],
                "destination": flight["destination"],
                "status": flight["status"],
                "reason": flight["status_reason"],
                "battery_percent": flight["battery_percent"],
                "peak_danger": flight["peak_danger"],
                "flight_hours": flight["flight_hours"],

                "flown_distance_miles":
                    flight["flown_distance_miles"],

                "telemetry_steps":
                    telemetry.get("telemetry_steps"),

                "final_position":
                    telemetry.get("final_position"),

                "storm_requested":
                    bool(flight["popup_storm_requested"]),

                "storm_injected":
                    bool(flight["popup_storm_injected"]),

                "reroute_count":
                    flight["reroute_count"],
            }

            failure_rows.append(event)

            print(
                f"\n{event['model']} | "
                f"{event['origin']} -> {event['destination']}"
            )

            print(f"Mission: {event['mission_number']}")
            print(f"Simulation ID: {event['simulation_id']}")
            print(f"Status: {event['status']}")
            print(f"Reason: {event['reason']}")
            print(f"Battery: {event['battery_percent']:.2f}%")
            print(f"Flight time: {event['flight_hours']:.2f}h")
            print(f"Distance flown: {event['flown_distance_miles']:.2f} miles")
            print(f"Telemetry steps: {event['telemetry_steps']}")
            print(f"Final position: {event['final_position']}")
            print(f"Storm injected: {event['storm_injected']}")

    return failure_rows


# ==========================================
# WEIGHTED MODEL GRADING
# ==========================================

def clamp(value):

    return max(0.0, min(1.0, value))


def calculate_grades(flights):

    missions = group_missions(flights)

    if not missions:
        return []

    scores = {
        model: {
            category: []
            for category in WEIGHTS
        }
        for model in MODELS
    }

    for results in missions.values():

        successful_times = [
            flight["flight_hours"]
            for flight in results

            if flight["status"] == "ARRIVED"
            and flight["flight_hours"] > 0
        ]

        fastest_time = (
            min(successful_times)
            if successful_times else None
        )

        # Grade every model against the same mission.
        for flight in results:

            model = flight["model_type"]
            status = flight["status"]

            arrived = status == "ARRIVED"
            diverted = status == "DIVERTED"
            safe_outcome = arrived or diverted

            # 50%: Crash avoidance.
            safety_score = (
                1.0 if safe_outcome else 0.0
            )

            # 20%: Danger avoidance.
            # Fixed reference rather than relative
            # comparison against the worst model.
            if safe_outcome:

                danger = max(
                    0.0, flight["peak_danger"]
                )

                danger_score = (
                    1.0 / (1.0 + danger / HIGH_DANGER)
                )

            else:
                danger_score = 0.0

            # 15%: Mission completion.
            if arrived:
                completion_score = 1.0

            elif diverted:
                completion_score = DIVERSION_CREDIT

            else:
                completion_score = 0.0

            # 10%: Remaining battery.
            battery_score = (
                clamp(flight["battery_percent"] / 100)
                if arrived else 0.0
            )

            # 5%: Duration relative to the fastest
            # successful model on this mission.
            if (
                arrived
                and fastest_time is not None
                and flight["flight_hours"] > 0
            ):

                duration_score = clamp(
                    fastest_time / flight["flight_hours"]
                )

            else:
                duration_score = 0.0

            scores[model]["crash_avoidance"].append(
                safety_score
            )

            scores[model]["danger"].append(
                danger_score
            )

            scores[model]["completion"].append(
                completion_score
            )

            scores[model]["battery"].append(
                battery_score
            )

            scores[model]["duration"].append(
                duration_score
            )

    grades = []

    for model in MODELS:

        categories = {
            category:
                mean(values) * WEIGHTS[category]

            for category, values
            in scores[model].items()
        }

        grades.append({
            "model": model,
            "score": sum(categories.values()),
            **categories,
        })

    grades.sort(
        key=lambda grade: grade["score"],
        reverse=True
    )

    baseline_score = next(
        grade["score"]
        for grade in grades
        if grade["model"] == "baseline"
    )

    previous_score = None
    rank = 0

    for index, grade in enumerate(grades, start=1):

        rounded_score = round(grade["score"], 2)

        if rounded_score != previous_score:
            rank = index

        previous_score = rounded_score

        grade["rank"] = rank

        grade["difference_vs_baseline"] = (
            grade["score"] - baseline_score
        )

    return grades


def display_grades(flights, title):

    print(f"\n========== {title} ==========")

    grades = calculate_grades(flights)

    for grade in grades:

        print(
            f"{grade['rank']}. "
            f"{grade['model'].upper():20} "
            f"{grade['score']:6.2f}/100 "
            f"({grade['difference_vs_baseline']:+.2f} "
            "vs baseline)"
        )

    print("\nGrade breakdown:")

    for grade in grades:

        print(f"\n{grade['model'].upper()}")

        for category, maximum in WEIGHTS.items():

            print(
                f"  {category:20}: "
                f"{grade[category]:.2f}/{maximum}"
            )

        print(f"  TOTAL: {grade['score']:.2f}/100")

    return grades


# ==========================================
# EXPORT RESULTS
# ==========================================

def write_csv(path, rows):

    if not rows:
        return

    fields = list(
        dict.fromkeys(
            key
            for row in rows
            for key in row
        )
    )

    with path.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        writer.writeheader()
        writer.writerows(rows)


def export_results(
    benchmark_path,
    benchmark,
    reports,
    grades,
    failures,
    flights,
):

    export_dir = (
        RESULTS_DIR / f"{benchmark_path.stem}_report"
    )

    export_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    statistics_rows = []

    for condition, rows in reports.items():

        for row in rows:

            statistics_rows.append({
                "condition": condition,
                **row,
            })

    grade_rows = []

    for condition, rows in grades.items():

        for row in rows:

            grade_rows.append({
                "condition": condition,
                **row,
            })

    write_csv(
        export_dir / "model_statistics.csv",
        statistics_rows
    )

    write_csv(
        export_dir / "model_grades.csv",
        grade_rows
    )

    # Write headers even when there are no failures.
    write_csv(
        export_dir / "failure_analysis.csv",
        failures
    )

    if not failures:

        (
            export_dir / "failure_analysis.csv"
        ).write_text(
            "category,model,status,reason\n",
            encoding="utf-8"
        )

    raw_flights = []

    for flight in flights:

        row = dict(flight)

        row.pop("fingerprint", None)

        row["crash_classification"] = (
            get_crash_type(flight)
        )

        raw_flights.append(row)

    write_csv(
        export_dir / "flight_records.csv",
        raw_flights
    )

    report = {
        "benchmark_file": benchmark_path.name,
        "configuration": benchmark["configuration"],
        "expected_flights": benchmark["expected_flights"],
        "completed_flights": len(flights),
        "runtime_seconds": benchmark["runtime_seconds"],
        "verification_passed": True,

        "grading_weights": WEIGHTS,
        "high_danger_reference": HIGH_DANGER,
        "diversion_completion_credit": DIVERSION_CREDIT,

        "statistics": reports,
        "grades": grades,
        "failures": failures,

        "limitations": [
            "Weather is randomized between batches.",
            "Identical weather snapshots are not independently verified.",
            "Departure failures remain recorded crashes.",
            "Crash-causing weather may be missing from telemetry.",
            "Diversion requests are not explicitly counted.",
            "Storm injection does not guarantee storm exposure.",
            "Grades are custom simulation performance scores.",
        ],
    }

    (
        export_dir / "report.json"
    ).write_text(
        json.dumps(
            report,
            indent=4,
            allow_nan=False
        ),
        encoding="utf-8"
    )

    print("\n========== EXPORT COMPLETE ==========")
    print(f"Results saved to: {export_dir}")


# ==========================================
# MAIN
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--file",
        default=None
    )

    args = parser.parse_args()

    if (
        sum(WEIGHTS.values()) != 100
        or any(weight < 0 for weight in WEIGHTS.values())
    ):

        print("Invalid grading weights.")
        return 1

    if not DATABASE_PATH.exists():

        print(f"Database not found: {DATABASE_PATH}")
        return 1

    try:

        benchmark, benchmark_path = load_benchmark(
            args.file
        )

        flights, batches = load_flights(
            benchmark
        )

        valid = verify_flights(
            benchmark,
            flights,
            batches
        )

    except Exception as error:

        print(f"Report failed: {error}")
        return 1

    if not valid:

        print("\nReport stopped due to verification errors.")
        return 1

    no_storms = [
        flight for flight in flights
        if not flight["popup_storm_requested"]
    ]

    storms_enabled = [
        flight for flight in flights
        if flight["popup_storm_requested"]
    ]

    injected = [
        flight for flight in flights
        if flight["popup_storm_injected"]
    ]

    reports = {

        "overall": display_report(
            flights,
            "OVERALL MODEL PERFORMANCE"
        ),

        "storms_disabled": display_report(
            no_storms,
            "POP-UP STORMS DISABLED"
        ),

        "storms_enabled": display_report(
            storms_enabled,
            "POP-UP STORMS ENABLED"
        ),
    }

    print("\n========== STORM VERIFICATION ==========")

    print(f"Storm-disabled flights: {len(no_storms)}")
    print(f"Storm-enabled flights: {len(storms_enabled)}")
    print(f"Storm-injected flights: {len(injected)}")

    failures = display_failure_analysis(
        flights
    )

    print("\n========== GRADING WEIGHTS ==========")

    for category, weight in WEIGHTS.items():
        print(f"{category}: {weight}%")

    grades = {

        "overall": display_grades(
            flights,
            "OVERALL MODEL LEADERBOARD"
        ),

        "storms_disabled": display_grades(
            no_storms,
            "STORMS DISABLED LEADERBOARD"
        ),

        "storms_enabled": display_grades(
            storms_enabled,
            "STORMS ENABLED LEADERBOARD"
        ),
    }

    export_results(
        benchmark_path,
        benchmark,
        reports,
        grades,
        failures,
        flights,
    )

    print("\n========== REPORT COMPLETE ==========")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())