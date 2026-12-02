# backend/flight_runner.py
import uuid
from drone import Drone
from florida_map_grid import FloridaAirspaceGrid
from global_path_planner import RouteConfig, find_safest_route
from geo_utils import haversine_miles

# Add at top of backend/flight_runner.py
from flight_policies import (
    HybridMLPolicy,
    PhysicsFallbackPolicy,
    RLQLearningPolicy,
    SpecializedGBPolicy,
    find_nearest_hub,
)


CoordPair = tuple[float, float]


class FlightRunner:
    """Handles pre-flight A* planning and baseline step-by-step Drone simulation."""

    def __init__(self, grid: FloridaAirspaceGrid):
        self.grid = grid
        self.planned_flights: dict[str, dict] = {}
        self.policies = {
            "physics_fallback": PhysicsFallbackPolicy(),
            "hybrid_ml": HybridMLPolicy(),
            "rl_qlearning": RLQLearningPolicy(),
            "safe_eco": SpecializedGBPolicy("safe_eco"),
            "safe_fast": SpecializedGBPolicy("safe_fast"),
            "eco_fast": SpecializedGBPolicy("eco_fast"),
        }

    #plans flight accounting for battery usage and weather conditions, returns a flight plan with a unique flight id
    def plan_flight(
        self,
        weather_provider,
        start: CoordPair,
        goal: CoordPair,
        time_step_hours: float = 0.0,
        payload_ratio: float = 0.5,
    ) -> dict:
        if hasattr(weather_provider, "clear_popup_storms"):
            weather_provider.clear_popup_storms()
        
        """Computes an A* route and estimates battery usage for pre-flight approval."""
        route_geojson = find_safest_route(
            airspace_grid=self.grid,
            weather_provider=weather_provider,
            start=start,
            goal=goal,
            config=RouteConfig(
                time_step_hours=time_step_hours,
                payload_ratio=payload_ratio,
            ),
        )

        # Use Drone's own battery math for the pre-flight estimate
        preview_drone = Drone(
            longitude=start[0],
            latitude=start[1],
            payload_ratio=payload_ratio,
            sim_time_hours=time_step_hours,
        )
        distance_miles = route_geojson["properties"]["distance_miles"]
        est_burn = preview_drone.estimate_route_battery_burn(
            route_geojson["geometry"]["coordinates"], weather_provider
        )

        flight_id = str(uuid.uuid4())[:8]
        plan = {
            "flight_id": flight_id,
            "start": list(start),
            "goal": list(goal),
            "time_step_hours": time_step_hours,
            "payload_ratio": payload_ratio,
            "route_geojson": route_geojson,
            "summary": {
                "distance_miles": distance_miles,
                "estimated_arrival_battery": round(100.0 - est_burn, 1),
                "max_danger": route_geojson["properties"]["max_danger"],
            },
        }
        self.planned_flights[flight_id] = plan
        return plan

    def run_all_models(
        self,
        flight_id: str,
        weather_provider,
        popup_storm: bool = False,
        preserve_popup_storms: bool = False,
    ) -> dict:
        """Runs Baseline, Physics Backup, Hybrid ML, and RL Q-Learning on the same flight."""
        model_names = (
            "baseline",
            "physics_fallback",
            "hybrid_ml",
            "rl_qlearning",
            "safe_eco",
            "safe_fast",
            "eco_fast",
        )
        results = {}
        for name in model_names:
            sim = self.run_flight(
                flight_id=flight_id,
                weather_provider=weather_provider,
                model_type=name,
                popup_storm=popup_storm,
                preserve_popup_storms=preserve_popup_storms,
            )
            results[name] = sim["drone"]

        return {
            "flight_id": flight_id,
            "results": results,
        }

    #new run flight now has avoidance and uses the trained poicies and models to make decisions on the fly, it can also divert to a hub if necessary
    def run_flight(
        self,
        flight_id: str,
        weather_provider,
        model_type: str = "baseline",
        popup_storm: bool = False,
        preserve_popup_storms: bool = False,
        max_steps: int = 500,
    ) -> dict:
        """Flies a Drone step-by-step, optionally adapting with ML or RL."""
        plan = self.planned_flights.get(flight_id)
        if plan is None:
            raise KeyError(f"Flight '{flight_id}' not found.")

        waypoints = list(plan["route_geojson"]["geometry"]["coordinates"])

        # Spawn an unforecasted storm mid-route so adaptive models must react
        if preserve_popup_storms:
            storm_injected = any(
                storm.get("is_popup", False) for storm in getattr(weather_provider, "storms", [])
            )
        else:
            if hasattr(weather_provider, "clear_popup_storms"):
                weather_provider.clear_popup_storms()
            storm_injected = popup_storm and hasattr(weather_provider, "add_popup_storm") and len(waypoints) > 6
            if storm_injected:
                mid_idx = int(len(waypoints) * 0.45)
                mid_lon, mid_lat = waypoints[mid_idx]
                est_hours = plan["route_geojson"]["properties"]["estimated_flight_hours"]
                spawn_t = max(0.5, round(est_hours * 0.30, 1))
                weather_provider.add_popup_storm(mid_lon, mid_lat, spawn_time_hours=spawn_t)

        goal = tuple(plan["goal"])
        drone = Drone(
            longitude=plan["start"][0],
            latitude=plan["start"][1],
            payload_ratio=plan["payload_ratio"],
            sim_time_hours=plan["time_step_hours"],
        )

        policy = self.policies.get(model_type)
        waypoint_idx = 1
        diverting = False
        reroute_cooldown = 0
        reroutes_used = 0

        for _ in range(max_steps):
            if drone.status == "CRASHED":
                break
            if waypoint_idx >= len(waypoints):
                drone.status = "DIVERTED" if diverting else "ARRIVED"
                drone.status_reason = (
                    "Landed safely at diversion hub." if diverting else "Reached destination safely."
                )
                break

            action = "CONTINUE"
            if policy is not None and not diverting:
                action = policy.decide(drone, waypoints[waypoint_idx:], self.grid, weather_provider)

            requested_action = action
            action_reason = ""
            if action == "REROUTE_ASTAR" and reroute_cooldown == 0 and reroutes_used < 10:
                reroutes_used += 1
                reroute_cooldown = 16
                try:
                    reroute_weights = {"safe_eco": 3.2, "safe_fast": 3.2, "eco_fast": 0.8}
                    new_route = find_safest_route(
                        self.grid,
                        weather_provider,
                        start=(drone.longitude, drone.latitude),
                        goal=goal,
                        config=RouteConfig(
                            time_step_hours=drone.sim_time_hours,
                            payload_ratio=drone.payload_ratio,
                            danger_weight=reroute_weights.get(model_type, 2.0),
                        ),
                    )
                    waypoints = new_route["geometry"]["coordinates"]
                    waypoint_idx = 1
                except RuntimeError:
                    action = "CONSERVE_BATTERY"
                    action_reason = "No reroute found"

            elif action == "REROUTE_ASTAR":
                action = "CONTINUE"
                action_reason = "Reroute limit reached" if reroutes_used >= 10 else "Reroute cooldown"

            elif action == "DIVERT_HUB" and not diverting:
                _, hub_coords = find_nearest_hub(drone.longitude, drone.latitude)
                dist_to_goal = haversine_miles(drone.longitude, drone.latitude, goal[0], goal[1])
                dist_to_hub = haversine_miles(drone.longitude, drone.latitude, hub_coords[0], hub_coords[1])

                # Never fly past the destination to chase a farther diversion hub
                if dist_to_goal <= dist_to_hub:
                    action = "CONSERVE_BATTERY"
                    action_reason = "Destination is at least as close as the diversion hub"
                else:
                    try:
                        divert_route = find_safest_route(
                            self.grid,
                            weather_provider,
                            start=(drone.longitude, drone.latitude),
                            goal=hub_coords,
                            config=RouteConfig(
                                time_step_hours=drone.sim_time_hours,
                                payload_ratio=drone.payload_ratio,
                            ),
                        )
                        waypoints = divert_route["geometry"]["coordinates"]
                        waypoint_idx = 1
                        diverting = True
                    except RuntimeError:
                        action = "CONSERVE_BATTERY"
                        action_reason = "No route to the diversion hub"

            curr_idx = self.grid.snap_coordinate_to_grid(drone.longitude, drone.latitude)
            cell_danger = (
                self.grid.calculate_cell_danger(
                    curr_idx, weather_provider, drone.sim_time_hours, None, drone.payload_ratio
                )
                if curr_idx is not None
                else 0.0
            )

            speed_mult = 0.80 if action == "CONSERVE_BATTERY" else (1.25 if action == "BOOST_SPEED" else 1.0)
            target_lon, target_lat = waypoints[waypoint_idx]
            reached = drone.step_towards(
                target_lon,
                target_lat,
                weather_provider,
                speed_multiplier=speed_mult,
                action_label=action,
                cell_danger=cell_danger,
                requested_action=requested_action,
                action_reason=action_reason,
            )
            if reached:
                waypoint_idx += 1
            if reroute_cooldown > 0:
                reroute_cooldown -= 1

        return {
            "flight_id": flight_id,
            "model_type": model_type,
            "route_geojson": plan["route_geojson"],
            "drone": {**drone.to_dict(), "popup_storm_injected": storm_injected},
        }
