# backend/mass_simulation.py

import copy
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
    rng = random.Random(seed)
    city_names = list(cities.keys())

    if len(city_names) < 2:
        raise ValueError("At least two cities are required.")
    if num_missions < 1:
        raise ValueError("Number of missions must be at least 1.")

    # Freeze an isolated copy of the weather for this mass sim
    saved_weather = copy.deepcopy(weather_provider)

    # ---------------------------------------------------------
    # PASS 1: Plan all A* routes BEFORE adding pop-up storms
    # ---------------------------------------------------------
    planned_missions = []
    results = []

    for mission_number in range(1, num_missions + 1):
        origin, destination = rng.sample(city_names, 2)
        start = tuple(cities[origin])
        goal = tuple(cities[destination])

        try:
            plan = runner.plan_flight(
                weather_provider=saved_weather,
                start=start,
                goal=goal,
            )
            planned_missions.append({
                "mission_number": mission_number,
                "origin": origin,
                "destination": destination,
                "plan": plan,
            })
        except (ValueError, RuntimeError, KeyError) as error:
            print(f"Mission {mission_number} planning failed: {error}")
            results.append({
                "mission_number": mission_number,
                "origin": origin,
                "destination": destination,
                "error": str(error),
            })

    # ---------------------------------------------------------
    # PASS 2: Bake pop-up storms onto saved_weather along each A* path
    # ---------------------------------------------------------
    if popup_storm and hasattr(saved_weather, "add_popup_storm"):
        for item in planned_missions[:4]:
            route = item["plan"]["route_geojson"]
            coords = route["geometry"]["coordinates"]
            if len(coords) < 3:
                continue

            mid_idx = len(coords) // 2
            storm_lon, storm_lat = coords[mid_idx][0], coords[mid_idx][1]

            # Spawn the storm slightly before the drone reaches the midpoint
            checkpoints = route.get("properties", {}).get("time_checkpoints", [])
            if checkpoints:
                mid_cp = checkpoints[len(checkpoints) // 2]
                spawn_time = max(0.25, mid_cp["time_hours"] - 0.5)
            else:
                spawn_time = 1.0

            saved_weather.add_popup_storm(storm_lon, storm_lat, spawn_time)
            print(f"[Mass Sim] Added pop-up storm on Mission {item['mission_number']} at t=+{spawn_time}h")

    # ---------------------------------------------------------
    # PASS 3: Run all 7 models against the baked saved_weather
    # ---------------------------------------------------------
    for item in planned_missions:
        plan = item["plan"]
        try:
            # popup_storm=False here because saved_weather already has all pop-up storms baked in
            simulation = runner.run_all_models(
                flight_id=plan["flight_id"],
                weather_provider=saved_weather,
                popup_storm=False,
                preserve_popup_storms=True,
            )
            results.append({
                "mission_number": item["mission_number"],
                "origin": item["origin"],
                "destination": item["destination"],
                "flight_id": plan["flight_id"],
                "route_geojson": plan["route_geojson"],
                "summary": plan["summary"],
                "models": simulation["results"],
            })
        except (ValueError, RuntimeError, KeyError) as error:
            print(f"Mission {item['mission_number']} run failed: {error}")
            results.append({
                "mission_number": item["mission_number"],
                "origin": item["origin"],
                "destination": item["destination"],
                "error": str(error),
            })
        finally:
            runner.planned_flights.pop(plan["flight_id"], None)

    results.sort(key=lambda r: r["mission_number"])

    return {
        "results": results,
        "saved_weather": saved_weather,
    }
