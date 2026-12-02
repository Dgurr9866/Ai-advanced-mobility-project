import argparse
import json
import random
import time
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode


API_BASE = "http://localhost:8000"

MODELS = [
    "baseline",
    "physics_fallback",
    "hybrid_ml",
    "rl_qlearning",
    "safe_eco",
    "safe_fast",
    "eco_fast",
]

RESULTS_DIR = Path(__file__).parent / "results"


# Send a request to the backend.
def request(endpoint, params=None, method="GET"):

    url = f"{API_BASE}{endpoint}"

    if params:
        url += "?" + urlencode(params)

    req = Request(url, method=method)

    with urlopen(req, timeout=1800) as response:
        return json.loads(response.read().decode())


# Generate new randomized weather.
def refresh_weather():
    return request("/api/weather/refresh")


# Execute a mass simulation.
def run_mass(num_missions, seed, popup_storm):

    return request(
        "/api/flight/mass",
        {
            "num_missions": num_missions,
            "seed": seed,
            "popup_storm": str(popup_storm).lower(),
            "mode": "simulated",
        },
        method="POST",
    )


# Save benchmark progress.
def save_results(path, data):

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(data, indent=4),
        encoding="utf-8",
    )

    temporary.replace(path)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--mass", type=int, default=1)
    parser.add_argument("--missions", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)

    args = parser.parse_args()

    if args.mass < 1 or args.missions < 1:
        parser.error("Batch and mission counts must be positive.")

    rng = random.Random(args.seed)

    # Reuse mission seeds across storm settings.
    mission_seeds = [
        rng.randint(0, 1000000000)
        for _ in range(args.mass)
    ]

    expected = (
        2 * args.mass * args.missions * len(MODELS)
    )

    benchmark_id = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    output_path = (
        RESULTS_DIR / f"benchmark_{benchmark_id}.json"
    )

    data = {
        "configuration": vars(args),
        "models": MODELS,
        "expected_flights": expected,
        "completed_flights": 0,
        "missing_flights": expected,
        "failed_requests": 0,
        "runtime_seconds": 0,
        "finished": False,
        "records": [],
    }

    try:
        request("/health")

    except Exception as error:
        print(f"Backend connection failed: {error}")
        return

    start_time = time.perf_counter()

    print("\n========== BENCHMARK STARTED ==========")
    print(f"Total batches: {args.mass * 2}")
    print(f"Missions per batch: {args.missions}")
    print(f"Models per mission: {len(MODELS)}")
    print(f"Expected flights: {expected}")
    print(f"Mission seed: {args.seed}")

    save_results(output_path, data)

    # Run paired mission batches with randomized weather.
    for batch_number, mission_seed in enumerate(
        mission_seeds, start=1
    ):

        for popup_storm in [False, True]:

            print("\n======================================")
            print(f"BATCH {batch_number}/{args.mass}")
            print(f"Mission seed: {mission_seed}")
            print(f"Pop-up storms: {popup_storm}")
            print("======================================")

            batch_start = time.perf_counter()

            record = {
                "type": "mass",
                "batch_number": batch_number,
                "seed": mission_seed,
                "popup_storm_requested": popup_storm,
                "requested_missions": args.missions,
                "expected_flights":
                    args.missions * len(MODELS),
            }

            try:

                # Each batch receives randomized weather.
                refresh_weather()

                result = run_mass(
                    args.missions,
                    mission_seed,
                    popup_storm,
                )

                record["simulation_id"] = result[
                    "simulation_id"
                ]

                missions = result["results"]

                completed = 0
                mission_errors = []

                for index, mission in enumerate(
                    missions, start=1
                ):

                    models = mission.get("models", {})

                    missing_models = [
                        model for model in MODELS
                        if model not in models
                    ]

                    unexpected_models = [
                        model for model in models
                        if model not in MODELS
                    ]

                    completed += sum(
                        model in models
                        for model in MODELS
                    )

                    if missing_models or unexpected_models:

                        mission_errors.append({
                            "mission": index,
                            "missing_models": missing_models,
                            "unexpected_models":
                                unexpected_models,
                        })

                    print(
                        f"Mission {index}: "
                        f"{len(MODELS) - len(missing_models)}"
                        f"/{len(MODELS)} models"
                    )

                record["completed_flights"] = completed
                record["returned_missions"] = len(missions)
                record["mission_errors"] = mission_errors

                data["completed_flights"] += completed

                print(
                    f"Completed {completed}/"
                    f"{record['expected_flights']} flights"
                )

                print(
                    f"Simulation ID: "
                    f"{record['simulation_id']}"
                )

            except Exception as error:

                data["failed_requests"] += 1

                record["error"] = str(error)

                print(f"Batch failed: {error}")

            record["runtime_seconds"] = (
                time.perf_counter() - batch_start
            )

            print(
                f"Elapsed: "
                f"{record['runtime_seconds']:.2f}s"
            )

            data["records"].append(record)

            data["missing_flights"] = (
                expected - data["completed_flights"]
            )

            data["runtime_seconds"] = (
                time.perf_counter() - start_time
            )

            # Save after every batch to preserve progress.
            save_results(output_path, data)

    data["finished"] = True

    data["runtime_seconds"] = (
        time.perf_counter() - start_time
    )

    save_results(output_path, data)

    print("\n========== BENCHMARK COMPLETE ==========")
    print(f"Expected flights: {expected}")
    print(f"Completed flights: {data['completed_flights']}")
    print(f"Missing flights: {data['missing_flights']}")
    print(f"Failed requests: {data['failed_requests']}")
    print(f"Total runtime: {data['runtime_seconds']:.2f}s")
    print(f"Benchmark log saved to: {output_path}")


if __name__ == "__main__":
    main()