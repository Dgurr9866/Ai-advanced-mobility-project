# backend/flight_runner.py
import uuid
from drone import Drone
from florida_map_grid import FloridaAirspaceGrid
from global_path_planner import RouteConfig, find_safest_route

# Add at top of backend/flight_runner.py
from flight_policies import HybridMLPolicy, RLQLearningPolicy, find_nearest_hub


CoordPair = tuple[float, float]


class FlightRunner:
    """Handles pre-flight A* planning and baseline step-by-step Drone simulation."""

    def __init__(self, grid: FloridaAirspaceGrid):
        self.grid = grid
        self.planned_flights: dict[str, dict] = {}
        self.policies = {
            "hybrid_ml": HybridMLPolicy(),
            "rl_qlearning": RLQLearningPolicy(),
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
        est_burn = preview_drone.estimate_battery_burn(distance_miles)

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

    #new run flight now has avoidance and uses the trained poicies and models to make decisions on the fly, it can also divert to a hub if necessary
    def run_flight(
        self,
        flight_id: str,
        weather_provider,
        model_type: str = "baseline",
        max_steps: int = 500,
    ) -> dict:
        """Flies a Drone step-by-step, optionally adapting with ML or RL."""
        plan = self.planned_flights.get(flight_id)
        if plan is None:
            raise KeyError(f"Flight '{flight_id}' not found.")

        waypoints = list(plan["route_geojson"]["geometry"]["coordinates"])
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
        reroute_cooldown = 0  # Avoid recalculating A* every single tick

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

            if action == "REROUTE_ASTAR" and reroute_cooldown == 0:
                try:
                    new_route = find_safest_route(
                        self.grid,
                        weather_provider,
                        start=(drone.longitude, drone.latitude),
                        goal=goal,
                        config=RouteConfig(
                            time_step_hours=drone.sim_time_hours,
                            payload_ratio=drone.payload_ratio,
                            danger_weight=2.0,
                        ),
                    )
                    waypoints = new_route["geometry"]["coordinates"]
                    waypoint_idx = 1
                    reroute_cooldown = 8
                except RuntimeError:
                    action = "CONSERVE_BATTERY"

            elif action == "DIVERT_HUB" and not diverting:
                _, hub_coords = find_nearest_hub(drone.longitude, drone.latitude)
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

            speed_mult = 0.80 if action == "CONSERVE_BATTERY" else (1.25 if action == "BOOST_SPEED" else 1.0)
            target_lon, target_lat = waypoints[waypoint_idx]
            reached = drone.step_towards(
                target_lon, target_lat, weather_provider, speed_multiplier=speed_mult, action_label=action
            )
            if reached:
                waypoint_idx += 1
            if reroute_cooldown > 0:
                reroute_cooldown -= 1

        return {
            "flight_id": flight_id,
            "model_type": model_type,
            "route_geojson": plan["route_geojson"],
            "drone": drone.to_dict(),
        }