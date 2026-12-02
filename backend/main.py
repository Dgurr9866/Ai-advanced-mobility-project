from contextlib import asynccontextmanager
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from weather_providers import SimulatedFloridaWeather, LiveFloridaWeather
from florida_map_grid import FloridaAirspaceGrid
from geo_utils import (
    FLORIDA_GEOJSON_PATH,
    FLORIDA_CITIES_GEOJSON_PATH,
    NO_FLY_ZONES_GEOJSON_PATH,
    haversine_miles,
)
from citygraph import City
from global_path_planner import RouteConfig, find_safest_route
#import the flight runner which handles pre-flight planning and step-by-step drone simulation
# Import the mass simulation function to run multiple drone missions across all models
from flight_runner import FlightRunner
from database import flight_history, flight_record

from mass_simulation import run_mass_simulation
import json
from pathlib import Path
import time


@asynccontextmanager
async def lifespan(app: FastAPI):
    flight_history.initialize()
    yield


app = FastAPI(title="Florida Drone Safety Simulator", lifespan=lifespan)

# Allow the local React frontend to access the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
    ],
    allow_credentials=False,
    # Allow GET requests for existing APIs and POST requests to start mass simulations
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

#only calculates/lookups once
weather_grid_cache: dict[tuple[str, float], dict] = {}

# Load Florida landmass & subtract FAA Restricted/Prohibited No-Fly Zones once on startup
airspace_grid = FloridaAirspaceGrid(
    florida_geojson_path=str(FLORIDA_GEOJSON_PATH),
    no_fly_zones_geojson_path=(
        str(NO_FLY_ZONES_GEOJSON_PATH) if NO_FLY_ZONES_GEOJSON_PATH.exists() else None
    ),
    cell_size_miles=5.0,
)

simulated_weather = SimulatedFloridaWeather.generate_random_scenario(num_storms=6)
live_weather = None
live_weather_fetched_at = 0.0
mass_sim_weather = None  # Store the weather used for the last mass simulation run

def _get_weather_provider(mode: str):
    if mode == "mass_sim" and mass_sim_weather is not None:
        return mass_sim_weather
    global live_weather, live_weather_fetched_at
    if mode == "live":
        is_stale = (time.time() - live_weather_fetched_at) > 900  # 15 minutes
        if live_weather is None or is_stale:
            #simulated_weather = SimulatedFloridaWeather.generate_random_scenario(num_storms=6)
            try:
                live_weather = LiveFloridaWeather(grid_spacing_degrees=0.5)
                live_weather_fetched_at = time.time()
            except Exception as error:
                print(f"Open-Meteo unavailable ({error}), falling back to simulated weather")
                return live_weather or simulated_weather
        return live_weather
    return simulated_weather

flight_runner = FlightRunner(airspace_grid)

#this is to refresh the simulated weather scenario, useful for testing different scenarios
@app.get("/api/weather/refresh")
def refresh_weather():
    global simulated_weather
    simulated_weather = SimulatedFloridaWeather.generate_random_scenario(num_storms=6)

    # Clear cached simulated weather grids so /api/weather recalculates them
    for key in list(weather_grid_cache.keys()):
        if key[0] == "simulated":
            del weather_grid_cache[key]

    return {"message": "Simulated weather refreshed."}


#gets cities from the geojson
@app.get("/api/cities")
def get_major_cities(min_population: int = 75000):
    cities_path = FLORIDA_CITIES_GEOJSON_PATH
    with open(cities_path, "r") as f:
        data = json.load(f)

    major_cities = {}
    for feature in data["features"]:
        props = feature.get("properties", {})
        geom = feature.get("geometry", {})
        if geom.get("type") != "Point":
            continue

        #might need to check its not in a no-fly zone or ocean, but for now just check population/highest x cities
        pop = props.get("population", 0)
        name = props.get("name")
        if name and pop >= min_population:
            lon, lat = geom["coordinates"][:2]
            # Only include cities that snap cleanly to valid Florida airspace
            if airspace_grid.snap_coordinate_to_grid(lon, lat) is not None:
                major_cities[name] = [lon, lat]

    return dict(sorted(major_cities.items()))

#runs direct flights using a* pathfinding with simulation
@app.get("/api/flight/plan")
def plan_flight(
    start_lon: float = -80.1918,   # Miami
    start_lat: float = 25.7617,
    goal_lon: float = -81.6557,    # Jacksonville
    goal_lat: float = 30.3322,
    mode: str = "simulated",
    time_step_hours: float = 0.0,
    payload_ratio: float = 0.5,
):
    provider = _get_weather_provider(mode)
    try:
        return flight_runner.plan_flight(
            weather_provider=provider,
            start=(start_lon, start_lat),
            goal=(goal_lon, goal_lat),
            time_step_hours=time_step_hours,
            payload_ratio=payload_ratio,
        )
    except (ValueError, RuntimeError) as error:
        raise HTTPException(status_code=400, detail=str(error))

@app.get("/api/flight/run_all")
def run_all_flights(
    flight_id: str,
    popup_storm: bool = False,
    mode: str = "simulated",
):
    provider = _get_weather_provider(mode)
    weather_source = "live" if isinstance(provider, LiveFloridaWeather) else "simulated"
    try:
        result = flight_runner.run_all_models(
            flight_id=flight_id,
            weather_provider=provider,
            popup_storm=popup_storm,
        )
    except (KeyError, ValueError, RuntimeError) as error:
        raise HTTPException(status_code=400, detail=str(error))
    plan = flight_runner.planned_flights[flight_id]
    flight_history.record(
        flight_record(plan, model, drone, weather_source)
        for model, drone in result["results"].items()
    )
    return {**result, "weather_source": weather_source}

@app.get("/api/flight/run")
def run_flight(
    flight_id: str,
    model_type: str = "baseline",
    popup_storm: bool = False,
    mode: str = "simulated",
):
    provider = _get_weather_provider(mode)
    weather_source = "live" if isinstance(provider, LiveFloridaWeather) else "simulated"
    try:
        result = flight_runner.run_flight(
            flight_id=flight_id,
            weather_provider=provider,
            model_type=model_type,
            popup_storm=popup_storm,
        )
    except (KeyError, ValueError, RuntimeError) as error:
        raise HTTPException(status_code=400, detail=str(error))
    plan = flight_runner.planned_flights[flight_id]
    flight_history.record([flight_record(plan, model_type, result["drone"], weather_source)])
    return {**result, "weather_source": weather_source}


@app.get("/api/flight/history")
def get_flight_history(
    limit: int = Query(50, ge=1, le=100),
    before_id: int | None = Query(None, ge=1),
    simulation_id: str | None = None,
):
    return flight_history.list_flights(limit, before_id, simulation_id)


@app.get("/api/flight/history/summary")
def get_flight_history_summary(simulation_id: str | None = None):
    return flight_history.summary(simulation_id)


@app.get("/api/flight/history/dashboard")
def get_flight_history_dashboard(
    view: Literal["all", "crashes", "best", "aborted", "mass", "analytics"] = "all",
    sort: str = "",
    descending: bool = True,
    page: int = Query(1, ge=1, le=1000000),
    limit: int = Query(25, ge=1, le=100),
    simulation_id: str | None = None,
    safety: float = Query(60, gt=0, le=100),
    energy: float = Query(25, gt=0, le=100),
    route: float = Query(15, gt=0, le=100),
):
    if not safety > energy > route:
        raise HTTPException(status_code=422, detail="Weights must satisfy safety > energy > route.")
    return flight_history.dashboard(view, sort, descending, page, limit, simulation_id, (safety, energy, route))

@app.get("/")
def home():
    return {
        "message": "Florida Drone Safety Simulator API"
    }

@app.get("/health")
def health():
    return {"status": "healthy"}

@app.get("/api/weather")
def get_weather_layer(mode: str = "simulated", time_step_hours: float = 0.0):
    provider = _get_weather_provider(mode)
    has_popup = any(s.get("is_popup", False) for s in getattr(provider, "storms", []))
    cache_key = (mode, round(time_step_hours, 1))

    if not has_popup and cache_key in weather_grid_cache:
        return weather_grid_cache[cache_key]

    geojson = airspace_grid.export_danger_grid_geojson(
        provider, time_step_hours=time_step_hours
    )
    if not has_popup:
        weather_grid_cache[cache_key] = geojson
    return geojson


@app.get("/routes/test")
def test_route():
    orlando = City("Orlando", 28.5383, -81.3792)
    tampa = City("Tampa", 27.9506, -82.4572)

    distance = haversine_miles(
        orlando.longitude, orlando.latitude,
        tampa.longitude, tampa.latitude,
    )

    return {
        "type": "Feature",
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [orlando.longitude, orlando.latitude],
                [tampa.longitude, tampa.latitude],
            ],
        },
        "properties": {
            "origin": orlando.name,
            "destination": tampa.name,
            "distance_miles": round(distance, 2),
            "route_type": "test",
        },
    }

#calls the pathfinder in global_path_planner.py to find the safest route between two points in florida
@app.get("/api/route")
def get_planned_route(
    start_lon: float = -81.3792,
    start_lat: float = 28.5383,
    goal_lon: float = -82.4572,
    goal_lat: float = 27.9506,
    mode: str = "simulated",
    time_step_hours: float = 0.0,
    danger_weight: float = 1.5,
):
    provider = _get_weather_provider(mode)
    config = RouteConfig(time_step_hours=time_step_hours, danger_weight=danger_weight)

    try:
        return find_safest_route(
            airspace_grid=airspace_grid,
            weather_provider=provider,
            start=(start_lon, start_lat),
            goal=(goal_lon, goal_lat),
            config=config,
        )
    except (ValueError, RuntimeError) as error:
        raise HTTPException(status_code=400, detail=str(error))

# Runs 10 random drone missions across all 7 models when requested by the frontend
@app.post("/api/flight/mass")
def run_mass_sim_endpoint(
    num_missions: int = 10,
    seed: int = 42,
    mode: str = "simulated",
    popup_storm: bool = False,
):
    global mass_sim_weather
    provider = _get_weather_provider(mode)
    weather_source = "live" if isinstance(provider, LiveFloridaWeather) else "simulated"
    try:
        output = run_mass_simulation(
            runner=flight_runner,
            weather_provider=provider,
            cities=get_major_cities(),
            num_missions=num_missions,
            seed=seed,
            popup_storm=popup_storm,
        )
    except (ValueError, RuntimeError, KeyError) as error:
        raise HTTPException(status_code=400, detail=str(error))

    results = output["results"]
    simulation_id = str(uuid4())
    flight_history.record(
        flight_record(
            mission, model, drone, weather_source,
            simulation_id=simulation_id,
            mission_number=mission["mission_number"],
            origin=mission["origin"],
            destination=mission["destination"],
        )
        for mission in results
        for model, drone in mission.get("models", {}).items()
    )
    mass_sim_weather = output["saved_weather"]
    # Drop cached frames from the previous snapshot.
    for key in list(weather_grid_cache.keys()):
        if key[0] == "mass_sim":
            del weather_grid_cache[key]

    return {"simulation_id": simulation_id, "results": results}
