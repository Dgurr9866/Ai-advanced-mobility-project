# backend/flight_policies.py
from typing import Literal
import numpy as np
from drone import Drone
from florida_map_grid import FloridaAirspaceGrid
from geo_utils import distance_and_bearing_miles, haversine_miles

try:
    from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False

ActionType = Literal[
    "CONTINUE",
    "CONSERVE_BATTERY",
    "BOOST_SPEED",
    "REROUTE_ASTAR",
    "DIVERT_HUB",
]

ACTIONS: list[ActionType] = [
    "CONTINUE",
    "CONSERVE_BATTERY",
    "BOOST_SPEED",
    "REROUTE_ASTAR",
    "DIVERT_HUB",
]

FLORIDA_HUBS: dict[str, tuple[float, float]] = {
    "Orlando Hub": (-81.3792, 28.5383),
    "Tampa Hub": (-82.4572, 27.9506),
    "Miami Hub": (-80.1918, 25.7617),
    "Jacksonville Hub": (-81.6557, 30.3322),
    "Tallahassee Hub": (-84.2807, 30.4383),
    "Fort Myers Hub": (-81.8723, 26.6406),
}


def find_nearest_hub(lon: float, lat: float) -> tuple[str, tuple[float, float]]:
    best_name, best_coords, best_dist = "Orlando Hub", FLORIDA_HUBS["Orlando Hub"], float("inf")
    for name, coords in FLORIDA_HUBS.items():
        d = haversine_miles(lon, lat, coords[0], coords[1])
        if d < best_dist:
            best_name, best_coords, best_dist = name, coords, d
    return best_name, best_coords


def evaluate_lookahead(
    drone: Drone,
    remaining_waypoints: list[list[float]],
    grid: FloridaAirspaceGrid,
    weather_provider,
    lookahead_steps: int = 6,
) -> dict:
    """Scans the upcoming route for moving storms and estimates arrival battery."""
    if not remaining_waypoints:
        return {"max_danger": 0.0, "proj_battery": drone.battery_percent, "crash_ahead": False}

    sim_t = drone.sim_time_hours
    prev_lon, prev_lat = drone.longitude, drone.latitude
    total_miles = 0.0
    max_danger = 0.0
    crash_ahead = False

    for i, wp in enumerate(remaining_waypoints):
        seg_miles, heading = distance_and_bearing_miles(prev_lon, prev_lat, wp[0], wp[1])
        total_miles += seg_miles
        sim_t += seg_miles / max(drone.cruise_speed_mph, 1.0)

        if i < lookahead_steps:
            idx = grid.snap_coordinate_to_grid(wp[0], wp[1])
            if idx is not None:
                danger = grid.calculate_cell_danger(
                    idx, weather_provider, sim_t, heading, drone.payload_ratio
                )
                max_danger = max(max_danger, danger)
                if danger >= 500.0:
                    crash_ahead = True

        prev_lon, prev_lat = wp[0], wp[1]

    est_burn = drone.estimate_battery_burn(total_miles)
    return {
        "max_danger": round(max_danger, 1),
        "proj_battery": round(drone.battery_percent - est_burn, 1),
        "crash_ahead": crash_ahead,
    }


def physics_fallback_policy(features: list[float], lookahead: dict) -> ActionType:
    """Deterministic safety & physics rules used as fallback and training teacher."""
    battery, _, _, _, _, headwind, rain = features
    proj_battery = lookahead["proj_battery"]
    max_danger = lookahead["max_danger"]

    if proj_battery < 8.0 or battery < 15.0:
        return "DIVERT_HUB"
    if lookahead["crash_ahead"] or max_danger >= 35.0 or rain > 0.65:
        return "REROUTE_ASTAR"
    if proj_battery < 20.0 and headwind <= 10.0:
        return "CONSERVE_BATTERY"
    if headwind >= 18.0 and battery > 35.0:
        return "BOOST_SPEED"
    return "CONTINUE"


class PhysicsFallbackPolicy:
    """Model 0.5: Pure deterministic physics & safety rules (no ML/RL)."""

    def decide(
        self, drone: Drone, remaining_waypoints: list[list[float]], grid: FloridaAirspaceGrid, weather_provider
    ) -> ActionType:
        target = remaining_waypoints[0]
        feats = drone.get_ml_features(target[0], target[1], weather_provider)
        lookahead = evaluate_lookahead(drone, remaining_waypoints, grid, weather_provider)
        return physics_fallback_policy(feats, lookahead)

#creates data to train a decision tree model the predict the best action
class HybridMLPolicy:
    """Model 1: RandomForestClassifier trained on telemetry + physics safety guard."""

    def __init__(self):
        self.model = None
        if HAS_SKLEARN:
            self._train()

    def _train(self, samples: int = 1200) -> None:
        rng = np.random.default_rng(42)
        X, y = [], []
        for _ in range(samples):
            battery = float(rng.uniform(10.0, 100.0))
            payload = float(rng.uniform(0.0, 1.0))
            dist_mi = float(rng.uniform(5.0, 350.0))
            bearing = float(rng.uniform(0.0, 360.0))
            wind = float(rng.uniform(2.0, 42.0))
            headwind = float(rng.uniform(-wind, wind))
            rain = float(max(0.0, rng.normal(0.15, 0.35)))

            max_danger = float(wind * 0.5 + rain * 30.0 + rng.uniform(0.0, 15.0))
            crash_ahead = bool(wind > 38.0 or rain > 0.95)
            proj_battery = battery - dist_mi * 0.20 * (1.0 + 0.35 * payload)

            feats = [battery, payload, dist_mi, bearing, wind, headwind, rain]
            lookahead = {"max_danger": max_danger, "proj_battery": proj_battery, "crash_ahead": crash_ahead}
            action = physics_fallback_policy(feats, lookahead)

            X.append(feats + [max_danger, proj_battery, float(crash_ahead)])
            y.append(ACTIONS.index(action))

        self.model = RandomForestClassifier(n_estimators=60, max_depth=8, random_state=42)
        self.model.fit(np.array(X), np.array(y))

    #has both hard coded safety as well as learned model to predict the best action
    def decide(
        self, drone: Drone, remaining_waypoints: list[list[float]], grid: FloridaAirspaceGrid, weather_provider
    ) -> ActionType:
        target = remaining_waypoints[0]
        feats = drone.get_ml_features(target[0], target[1], weather_provider)
        lookahead = evaluate_lookahead(drone, remaining_waypoints, grid, weather_provider)

        # Hard safety override for imminent crash or empty battery
        rule_action = physics_fallback_policy(feats, lookahead)
        if rule_action in ("DIVERT_HUB", "REROUTE_ASTAR"):
            return rule_action

        if self.model is not None:
            row = np.array([feats + [lookahead["max_danger"], lookahead["proj_battery"], float(lookahead["crash_ahead"])]])
            return ACTIONS[int(self.model.predict(row)[0])]

        return rule_action


class RLQLearningPolicy:
    """Model 2: Tabular Q-Learning agent with physics fallback on unseen states."""

    def __init__(self):
        self.q_table: dict[tuple[int, int, int, int], np.ndarray] = {}
        self._train(episodes=4000)

    def _discretize(self, features: list[float], lookahead: dict) -> tuple[int, int, int, int]:
        battery, _, _, _, _, headwind, _ = features
        bat_b = 0 if battery < 20 else (1 if battery < 50 else 2)
        margin_b = 0 if lookahead["proj_battery"] < 10 else (1 if lookahead["proj_battery"] < 22 else 2)
        wind_b = 0 if headwind < 8 else (1 if headwind < 18 else 2)
        danger_b = (
            3 if lookahead["crash_ahead"] or lookahead["max_danger"] >= 40
            else (2 if lookahead["max_danger"] >= 22 else (1 if lookahead["max_danger"] >= 12 else 0))
        )
        return (bat_b, margin_b, wind_b, danger_b)

    def _reward(self, state: tuple[int, int, int, int], action: ActionType) -> float:
        bat_b, margin_b, wind_b, danger_b = state
        if danger_b == 3:
            return 25.0 if action == "REROUTE_ASTAR" else -100.0
        if margin_b == 0 or bat_b == 0:
            return 30.0 if action == "DIVERT_HUB" else -80.0
        if danger_b == 2:
            return 18.0 if action == "REROUTE_ASTAR" else -15.0
        if margin_b == 1:
            return 14.0 if action == "CONSERVE_BATTERY" else -5.0
        if wind_b == 2 and bat_b == 2:
            return 12.0 if action == "BOOST_SPEED" else 2.0
        return 10.0 if action == "CONTINUE" else -4.0

    def _train(self, episodes: int = 4000, alpha: float = 0.15, gamma: float = 0.9) -> None:
        rng = np.random.default_rng(7)
        for ep in range(episodes):
            eps = max(0.05, 1.0 - ep / episodes)
            s = (int(rng.integers(0, 3)), int(rng.integers(0, 3)), int(rng.integers(0, 3)), int(rng.integers(0, 4)))
            self.q_table.setdefault(s, np.zeros(len(ACTIONS)))

            a_idx = int(rng.integers(0, len(ACTIONS))) if rng.random() < eps else int(np.argmax(self.q_table[s]))
            reward = self._reward(s, ACTIONS[a_idx])

            s_next = (max(0, s[0] - int(rng.integers(0, 2))), s[1], int(rng.integers(0, 3)), int(rng.integers(0, 4)))
            self.q_table.setdefault(s_next, np.zeros(len(ACTIONS)))

            td_target = reward + gamma * float(np.max(self.q_table[s_next]))
            self.q_table[s][a_idx] += alpha * (td_target - self.q_table[s][a_idx])

    def decide(
        self, drone: Drone, remaining_waypoints: list[list[float]], grid: FloridaAirspaceGrid, weather_provider
    ) -> ActionType:
        target = remaining_waypoints[0]
        feats = drone.get_ml_features(target[0], target[1], weather_provider)
        lookahead = evaluate_lookahead(drone, remaining_waypoints, grid, weather_provider)
        state = self._discretize(feats, lookahead)

        if state in self.q_table:
            return ACTIONS[int(np.argmax(self.q_table[state]))]
        return physics_fallback_policy(feats, lookahead)


ProfileType = Literal["safe_eco", "safe_fast", "eco_fast"]

#creates 3 models that maximze different trade offs between safety, speed, and battery efficiency
class SpecializedGBPolicy:
    """
    GradientBoostingClassifier trained for one of 3 pairwise trade-offs:
    - 'safe_eco':  Safety + Battery (slowest, lowest danger, highest battery)
    - 'safe_fast': Safety + Speed   (fast, lowest danger, higher battery burn)
    - 'eco_fast':  Battery + Speed  (fast & efficient, cuts close to storms)
    """

    def __init__(self, profile: ProfileType):
        self.profile = profile
        self.lookahead_steps = 4 if profile == "eco_fast" else 10
        self.model = None
        if HAS_SKLEARN:
            self._train()

    def _teacher_action(self, features: list[float], lookahead: dict) -> ActionType:
        battery, _, _, _, _, headwind, rain = features
        proj_battery = lookahead["proj_battery"]
        max_danger = lookahead["max_danger"]

        if self.profile == "safe_eco":
            if proj_battery < 10.0 or battery < 15.0:
                return "DIVERT_HUB"
            if lookahead["crash_ahead"] or max_danger >= 16.0 or rain > 0.30:
                return "REROUTE_ASTAR"
            if headwind < 14.0:
                return "CONSERVE_BATTERY"
            return "CONTINUE"

        if self.profile == "safe_fast":
            if proj_battery < 8.0 or battery < 14.0:
                return "DIVERT_HUB"
            if lookahead["crash_ahead"] or max_danger >= 16.0 or rain > 0.30:
                return "REROUTE_ASTAR"
            if headwind >= 10.0 and proj_battery > 20.0: #if proj_battery > 25.0 and battery > 30.0:
                return "BOOST_SPEED"
            if proj_battery < 15.0:
                return "CONSERVE_BATTERY"
            return "CONTINUE"

        # 'eco_fast' (Battery + Speed, higher risk tolerance)
        if proj_battery < 7.0 or battery < 12.0:
            return "DIVERT_HUB"
        if lookahead["crash_ahead"] or max_danger >= 45.0 or rain > 0.75:
            return "REROUTE_ASTAR"
        if headwind >= 10.0 and proj_battery > 20.0:
            return "BOOST_SPEED"
        if headwind <= -5.0 or proj_battery < 22.0:
            return "CONSERVE_BATTERY"
        return "CONTINUE"

    def _train(self, samples: int = 1500) -> None:
        seed = {"safe_eco": 101, "safe_fast": 102, "eco_fast": 103}[self.profile]
        rng = np.random.default_rng(seed)
        X, y = [], []

        for _ in range(samples):
            battery = float(rng.uniform(10.0, 100.0))
            payload = float(rng.uniform(0.0, 1.0))
            dist_mi = float(rng.uniform(5.0, 350.0))
            bearing = float(rng.uniform(0.0, 360.0))
            wind = float(rng.uniform(2.0, 42.0))
            headwind = float(rng.uniform(-wind, wind))
            rain = float(max(0.0, rng.normal(0.15, 0.35)))

            max_danger = float(wind * 0.5 + rain * 30.0 + rng.uniform(0.0, 15.0))
            crash_ahead = bool(wind > 38.0 or rain > 0.95)
            proj_battery = battery - dist_mi * 0.18 * (1.0 + 0.35 * payload)

            feats = [battery, payload, dist_mi, bearing, wind, headwind, rain]
            lookahead = {
                "max_danger": max_danger,
                "proj_battery": proj_battery,
                "crash_ahead": crash_ahead,
            }
            action = self._teacher_action(feats, lookahead)

            X.append(feats + [max_danger, proj_battery, float(crash_ahead)])
            y.append(ACTIONS.index(action))

        self.model = GradientBoostingClassifier(
            n_estimators=70, max_depth=4, learning_rate=0.1, random_state=seed
        )
        self.model.fit(np.array(X), np.array(y))

    def decide(
        self,
        drone: Drone,
        remaining_waypoints: list[list[float]],
        grid: FloridaAirspaceGrid,
        weather_provider,
    ) -> ActionType:
        target = remaining_waypoints[0]
        feats = drone.get_ml_features(target[0], target[1], weather_provider)
        lookahead = evaluate_lookahead(
            drone,
            remaining_waypoints,
            grid,
            weather_provider,
            lookahead_steps=self.lookahead_steps,
        )

        # Keep hard safety overrides for imminent crashes or critical battery
        teacher = self._teacher_action(feats, lookahead)
        if teacher in ("DIVERT_HUB", "REROUTE_ASTAR"):
            return teacher

        if self.model is not None:
            row = np.array([
                feats + [lookahead["max_danger"], lookahead["proj_battery"], float(lookahead["crash_ahead"])]
            ])
            return ACTIONS[int(self.model.predict(row)[0])]

        return teacher