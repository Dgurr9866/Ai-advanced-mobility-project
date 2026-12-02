
# backend/mass_simulation.py

import random

from flight_runner import FlightRunner


def run_mass_simulation(
    runner: FlightRunner,
    weather_provider,
    cities: dict,
    num_missions: int = 10,
    seed: int = 42,
    popup_storm: bool = False,
):
    """
    Generate random missions and test all seven flight models.

    Each mission:
    1. Selects two different Florida cities.
    2. Plans a route using A* pathfinding.
    3. Runs all seven flight models on that route.
    4. Stores each model's simulation results.
    """

    # Create a reproducible random number generator.
    rng = random.Random(seed)

    # Get all available city names.
    city_names = list(cities.keys())

    # Validate inputs before starting.
    if len(city_names) < 2:
        raise ValueError("At least two cities are required.")

    if num_missions < 1:
        raise ValueError("Number of missions must be at least 1.")

    results = []

    # Generate the requested number of random missions.
    for mission_number in range(1, num_missions + 1):

        # Select two different cities.
        origin, destination = rng.sample(city_names, 2)

        # Convert city coordinates into (longitude, latitude) tuples.
        start = tuple(cities[origin])
        goal = tuple(cities[destination])

        try:
            # Plan the flight using the existing A* pathfinder.
            plan = runner.plan_flight(
                weather_provider=weather_provider,
                start=start,
                goal=goal,
            )

            # Run all seven models on the same planned flight.
            simulation = runner.run_all_models(
                flight_id=plan["flight_id"],
                weather_provider=weather_provider,
                popup_storm=popup_storm,
            )

        except (ValueError, RuntimeError, KeyError) as error:
            # Record a failed mission without stopping the batch.
            print(f"Mission {mission_number} failed: {error}")

            results.append({
                "mission_number": mission_number,
                "origin": origin,
                "destination": destination,
                "error": str(error),
            })
            continue

        # Store the planned route and all seven model results.
        mission_result = {
            "mission_number": mission_number,
            "origin": origin,
            "destination": destination,
            "flight_id": plan["flight_id"],
            "route_geojson": plan["route_geojson"],
            "summary": plan["summary"],
            "models": simulation["results"],
        }

        results.append(mission_result)

        # Print mission information for debugging.
        print(f"\nMission {mission_number}")
        print(f"Route: {origin} -> {destination}")
        print(f"Flight ID: {plan['flight_id']}")
        print(
            f"Distance: {plan['summary']['distance_miles']:.2f} miles"
        )

        # Print the outcome of every model.
        for model_name, drone_result in simulation["results"].items():
            print(
                f"  {model_name}: "
                f"{drone_result['status']} | "
                f"Battery: {drone_result['battery_percent']}% | "
                f"Danger: {drone_result['max_danger_encountered']} | "
                f"Time: {drone_result['sim_time_hours']:.2f}h"
            )

        # Remove the temporary flight plan to prevent memory buildup.
        runner.planned_flights.pop(plan["flight_id"], None)

    return results

