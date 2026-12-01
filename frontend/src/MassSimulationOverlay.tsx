
import { useEffect, useState } from 'react'
import type * as maplibregl from 'maplibre-gl'

// Reuse the same model identifiers as FlightOverlay.tsx.
const MODELS = {
  baseline: 'Baseline',
  physics_fallback: 'Physics',
  hybrid_ml: 'Hybrid ML',
  rl_qlearning: 'RL Q-Learning',
  safe_eco: 'Safe + Battery',
  safe_fast: 'Safe + Speed',
  eco_fast: 'Battery + Speed',
}

// Match the model colors used by FlightOverlay
const MODEL_COLORS: Record<string, string> = {
  baseline: '#64748b',
  physics_fallback: '#10b981',
  hybrid_ml: '#2563eb',
  rl_qlearning: '#f59e0b',
  safe_eco: '#a855f7',
  safe_fast: '#06b6d4',
  eco_fast: '#ec4899',
}

type DroneResult = {
  status: string
  battery_percent: number
  max_danger_encountered: number
  sim_time_hours: number
  flown_trail_geojson: {
    geometry: { coordinates: number[][] }
  }
}

type Mission = {
  mission_number: number
  origin: string
  destination: string
  models?: Record<string, DroneResult>
  error?: string
}

type Props = {
  map: maplibregl.Map | null
}

export function MassSimulationOverlay({ map }: Props) {
  const [missions, setMissions] = useState<Mission[]>([])
  const [model, setModel] = useState('baseline')
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')

  // Run the backend simulation ONLY when the button is clicked
  async function runSimulation() {
    if (running) return

    setRunning(true)
    setError('')

    try {
      // Random seed generates new missions each time.
      const seed = Math.floor(Math.random() * 1000000000)

      const response = await fetch(
        `http://localhost:8000/api/flight/mass?num_missions=10&seed=${seed}`,
        { method: 'POST' }
      )

      if (!response.ok) {
        throw new Error(`Simulation failed (${response.status})`)
      }

      const data: { results: Mission[] } = await response.json()
      setMissions(data.results)

    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error')
    } finally {
      setRunning(false)
    }
  }

  // Draw all 10 routes for the selected model using MapLibre
  useEffect(() => {
    if (!map) return

    function drawRoutes() {
      if (!map || !map.isStyleLoaded()) return

      const features = missions.flatMap((mission) => {
        const drone = mission.models?.[model]
        const coords = drone?.flown_trail_geojson?.geometry?.coordinates

        if (!coords || coords.length < 2) return []

        return [{
          type: 'Feature' as const,
          // Color every route according to the selected model
          properties: { color: MODEL_COLORS[model] },
          geometry: {
            type: 'LineString' as const,
            coordinates: coords,
          },
        }]
      })

      const geojson = {
        type: 'FeatureCollection' as const,
        features,
      }

      // Use a separate source to avoid interfering with FlightOverlay
      const source = map.getSource('mass-routes') as
        maplibregl.GeoJSONSource | undefined

      if (source) {
        source.setData(geojson)
      } else {
        map.addSource('mass-routes', {
          type: 'geojson',
          data: geojson,
        })
      }

      if (!map.getLayer('mass-lines')) {
        map.addLayer({
          id: 'mass-lines',
          type: 'line',
          source: 'mass-routes',
          paint: {
            'line-color': ['get', 'color'],
            'line-width': 4,
            'line-opacity': 0.9,
          },
        })
      }
    }

    if (map.isStyleLoaded()) {
      drawRoutes()
    } else {
      map.on('load', drawRoutes)
    }

    return () => {
      map.off('load', drawRoutes)
    }
  }, [map, missions, model])

  // Calculate outcomes for the selected model
  const results = missions
    .map(m => m.models?.[model])
    .filter((d): d is DroneResult => d !== undefined)

  const arrived = results.filter(d => d.status === 'ARRIVED').length
  const diverted = results.filter(d => d.status === 'DIVERTED').length
  const crashed = results.filter(d => d.status === 'CRASHED').length

  return (
    <div style={{
      position: 'absolute',
      top: 16,
      right: 16,
      width: 280,
      maxHeight: '75%',
      overflowY: 'auto',
      background: 'rgba(15, 23, 42, 0.95)',
      color: 'white',
      padding: 14,
      borderRadius: 8,
      zIndex: 20,
      fontSize: 12,
    }}>
      <h3>Mass Simulation</h3>

      {/* Start 10 random missions across all seven models. */}
      <button
        onClick={runSimulation}
        disabled={running || !map}
      >
        {running ? 'Running 70 simulations...' : 'Run Simulation'}
      </button>

      {/* Switch models without rerunning the simulation. */}
      <div style={{ marginTop: 12 }}>
        <label>AI Model: </label>
        <select
          value={model}
          onChange={e => setModel(e.target.value)}
        >
          {Object.entries(MODELS).map(([key, label]) => (
            <option key={key} value={key}>{label}</option>
          ))}
        </select>
      </div>

      {error && <p style={{ color: '#f87171' }}>{error}</p>}

      {missions.length > 0 && (
        <>
          <h4>Fleet Results</h4>
          <p>
            Arrived: {arrived} | Diverted: {diverted} | Crashed: {crashed}
          </p>

          {/* Show all 10 mission outcomes. */}
          {missions.map((mission) => {
            const drone = mission.models?.[model]

            return (
              <div
                key={mission.mission_number}
                style={{
                  borderTop: '1px solid #475569',
                  padding: '8px 0',
                }}
              >
                <strong style={{ color: MODEL_COLORS[model] }}>
                  {mission.origin} → {mission.destination}
                </strong>

                {drone ? (
                  <div>
                    {drone.status} | Battery: {drone.battery_percent}%
                    <div>Danger: {drone.max_danger_encountered}</div>
                    <div>Time: {drone.sim_time_hours}h</div>
                  </div>
                ) : (
                  <div>{mission.error || 'No result'}</div>
                )}
              </div>
            )
          })}
        </>
      )}
    </div>
  )
}
