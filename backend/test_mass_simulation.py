
# backend/test_mass_simulation.py

import json

from geo_utils import (
    FLORIDA_GEOJSON_PATH,
    FLORIDA_CITIES_GEOJSON_PATH,
    NO_FLY_ZONES_GEOJSON_PATH,
)
from florida_map_grid import FloridaAirspaceGrid
from weather_providers import SimulatedFloridaWeather
from flight_runner import FlightRunner
from mass_simulation import run_mass_simulation


def main():
    # Initialize the same Florida airspace grid used by main.py.
    grid = FloridaAirspaceGrid(
        florida_geojson_path=str(FLORIDA_GEOJSON_PATH),
        no_fly_zones_geojson_path=(
            str(NO_FLY_ZONES_GEOJSON_PATH)
            if NO_FLY_ZONES_GEOJSON_PATH.exists()
            else None
        ),
        cell_size_miles=5.0,
    )

    # Generate simulated weather conditions.
    weather = SimulatedFloridaWeather.generate_random_scenario(
        num_storms=6
    )

    # Initialize the existing flight simulation engine.
    runner = FlightRunner(grid)

    # Load cities from the existing GeoJSON dataset.
    with open(FLORIDA_CITIES_GEOJSON_PATH, "r", encoding="utf-8") as file:
        data = json.load(file)

    cities = {}

    for feature in data["features"]:
        properties = feature.get("properties", {})
        geometry = feature.get("geometry", {})

        if geometry.get("type") != "Point":
            continue

        name = properties.get("name")
        population = properties.get("population", 0)

        if name and population >= 75000:
            lon, lat = geometry["coordinates"][:2]

            # Only include cities within valid Florida airspace.
            if grid.snap_coordinate_to_grid(lon, lat) is not None:
                cities[name] = [lon, lat]

    # Run one mission first to test all seven models.
    output = run_mass_simulation(
        runner=runner,
        weather_provider=weather,
        cities=cities,
        num_missions=10,
        seed=42,
        popup_storm=False,
    )
    results = output["results"]

    # Display how many missions and models were tested.
    successful = [
        mission for mission in results
        if "models" in mission
    ]

    total_models = sum(
        len(mission["models"]) for mission in successful
    )

    print("\n=== MASS SIMULATION TEST ===")
    print(f"Missions requested: {len(results)}")
    print(f"Missions successfully simulated: {len(successful)}")
    print(f"Model evaluations completed: {total_models}")


if __name__ == "__main__":
    print("TEST SCRIPT STARTED")
    main()
