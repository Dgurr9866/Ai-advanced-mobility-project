# Florida AAM Airspace & AI Flight Simulator

> **Cleared for Takeoff: AI for Florida's Skies**  
> An interactive Human-in-the-Loop (HITL) Advanced Air Mobility (AAM) simulator that races multiple AI decision policies in real time against dynamic Florida weather hazards, FAA No-Fly Zones, and unforecasted pop-up storms.

---

## Getting Started (Docker Setup)

### Prerequisites
* [Docker](https://docs.docker.com/get-docker/) and [Docker Compose](https://docs.docker.com/compose/install/) installed.

### 1. Clone the Repository
```bash
git clone https://github.com/Dgurr9866/Ai-advanced-mobility-project.git
cd Ai-advanced-mobility-project
```

### 2. Build & Start the Containers
```bash
sudo docker compose -f compose.yaml up
```
*(Add `--build` if you want to force a fresh rebuild after editing code.)*

Docker will automatically build the React frontend (served via Nginx) and start the FastAPI backend. Once setup finishes, the terminal will display the IP/URL where the app is running—open it in your browser to launch the dashboard.

### 3. Quick Demo Walkthrough
1. Select a Florida corridor (e.g., **Tallahassee → Orlando** or **Miami → Jacksonville**).
2. Keep **Pop-up Storm** checked and set **Speed** to **Normal**.
3. Click **Plan Flight**, then click any **`+Xh`** badge on the route to inspect forecasted weather along the path.
4. Click **Race All** to watch all 7 models react in real time as the pop-up storm forms.
5. Click **View AI Decision Report** to inspect the task winners, performance table, and decision logs.

### 4. GCP Access
- If the vm is running you will be able to access it using this link [Flight Sim](https://35.229.44.56/)

---

## The Problem & Why AI Is Essential

Florida's rapidly evolving convective weather (pop-up thunderstorms, shifting wind shear, and localized downpours) poses a major safety and battery-range challenge for Advanced Air Mobility (eVTOL air taxis and autonomous cargo drones). A static pre-flight route that looks safe at takeoff can become fatal hours later when headwinds delay arrival or a storm cell forms mid-corridor.

**AI is the core flight-control engine:**
* **4D Weather-Aware A\* Pathfinding:** Plans initial routes across a 5-mile Florida airspace grid while respecting FAA Restricted/Prohibited No-Fly Zones and forecasting storm movement over time.
* **Real-Time Adaptive Flight Policies:** At every simulation step, trained Machine Learning and Reinforcement Learning models evaluate live telemetry (battery margin, headwind/tailwind vectors, rain intensity, and multi-step storm lookahead) to dynamically choose between `CONTINUE`, `CONSERVE_BATTERY`, `BOOST_SPEED`, `REROUTE_ASTAR`, and `DIVERT_HUB`.
* **Side-by-Side Benchmarking & Decision Audit:** Operators can race all 7 models simultaneously on the exact same storm scenario and open a full **AI Decision Report** to compare safety, battery conservation, speed, and exact mid-flight interventions.

---

## AI Models & Policies Compared

| Model | Type | Optimization Focus |
| :--- | :--- | :--- |
| **Baseline** | Static A\* Only | Control group—follows the initial pre-flight route with zero mid-flight adaptation. |
| **Base + Physics Backup** | Rule-Based Heuristic | Deterministic safety thresholds for storm rerouting and low-battery diversion. |
| **Hybrid ML** | `RandomForestClassifier` + Safety Guard | Balances speed, battery, and weather avoidance using telemetry features. |
| **RL (Q-Learning)** | Tabular Reinforcement Learning | Learns state-action policies across discretized battery, wind, and danger states. |
| **Safe + Battery (GB)** | `GradientBoostingClassifier` | Maximizes safety & range (10-step storm lookahead, wide detours, eco-cruise). |
| **Safe + Speed (GB)** | `GradientBoostingClassifier` | Maximizes safety & arrival speed (wide storm detours + speed boosts when safe). |
| **Battery + Speed (GB)** | `GradientBoostingClassifier` | Maximizes efficiency & speed (tight storm margins, wind-aware throttle control). |

---

## Key Features

* **Flight History:** Open **Flight History** in the dashboard toolbar to review saved individual outcomes and mass simulations. Click a mass simulation ID in the table to view that batch. The API exposes paginated results at `GET /api/flight/history` and totals at `GET /api/flight/history/summary`. Both endpoints accept a `simulation_id` filter.
* **Persistent storage:** Docker Compose saves history in the `flight-history` named volume, which survives container removal and image rebuilds. Removing the volume also removes the history. For local backend runs, the default database is `backend/data/flight_history.sqlite3`. Set `FLIGHT_HISTORY_DB_PATH` to use a different location.

* **Human-in-the-Loop (HITL) Pre-Flight Planner:** Plan routes between major Florida cities with clickable hourly timestamp badges (`+1h`, `+2h`, etc.) to preview future storm positions before approving takeoff.
* **Live & Simulated Florida Weather:** Toggle between real-time **Open-Meteo** wind/precipitation forecasts and a 3D fractal-noise Florida weather simulator with optional **mid-flight pop-up storms**.
* **Multi-Model Race Mode:** Launch all 7 models simultaneously with color-coded trails, labeled drone markers, live weather-time synchronization, and adjustable playback speed (`Slow`, `Normal`, `Fast`).
* **AI Mission Debrief Report:** One-click full-screen audit showing task winners (*Best for Safety*, *Best for Range*, *Best for Speed*), a performance comparison table, and a step-by-step decision timeline for every model.

---

## Tech Stack

* **Backend:** Python, FastAPI, Uvicorn, NumPy, SciPy, Shapely, scikit-learn
* **Frontend:** React, TypeScript, Vite, MapLibre GL JS, Nginx
* **Infrastructure:** Docker, Docker Compose
* **Data & Weather:** Open-Meteo Forecast API, Florida Landmass & Cities GeoJSON, FAA No-Fly Zone GeoJSON

---

## Credits & Acknowledgments

In accordance with hackathon guidelines, we credit the following open-source libraries, APIs, datasets, and tools used in this project:

* **APIs & Data:**
  * [Open-Meteo API](https://open-meteo.com/) for live Florida wind and precipitation forecast data.
  * [FAA No Fly Zones](https://adds-faa.opendata.arcgis.com/datasets/special-use-airspace/explore?location=29.206895%2C-81.589260%2C9) for getting the no fly zones.
* **Open-Source Libraries & Infrastructure:**
  * [FastAPI](https://fastapi.tiangolo.com/), [scikit-learn](https://scikit-learn.org/), [NumPy](https://numpy.org/), [SciPy](https://scipy.org/), and [Shapely](https://shapely.readthedocs.io/) for backend simulation, spatial math, and ML models.
  * [React](https://react.dev/), [Vite](https://vite.dev/), and [MapLibre GL JS](https://maplibre.org/) for the interactive airspace dashboard.
  * [Docker](https://www.docker.com/) and [Nginx](https://nginx.org/) for containerized deployment and production serving.
* **AI Tools:**
  * [Google Gemini](https://gemini.google.com/) was used as a coding collaborator for architecture brainstorming, TypeScript/React UI scaffolding, and debugging assistance.

---

## Team
- Evan Tostado
- David Gurr
- Blake Thomas
