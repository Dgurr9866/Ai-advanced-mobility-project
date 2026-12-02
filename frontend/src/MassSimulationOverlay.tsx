import { MassSimulationReport } from './MassSimulationReport'
import { useEffect, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'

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
  telemetry_log?: Array<{ time_hours: number }>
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
  onTimeChange: (hours: number) => void
  onUseMassWeather: () => void
  isBusy: boolean
  onBusyChange: (busy: boolean) => void
}

export function MassSimulationOverlay({
  map,
  onTimeChange,
  onUseMassWeather,
  isBusy,
  onBusyChange,
}: Props) {
  const [missions, setMissions] = useState<Mission[]>([])
  const [model, setModel] = useState('baseline')
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')
	// Controls whether the simulation report is visible.
	const [showReport, setShowReport] = useState(false)

  const [popupStorm, setPopupStorm] = useState(true)

  const animationRef = useRef<number | null>(null)
  const droneMarkersRef = useRef<Record<number, maplibregl.Marker>>({})
  const [isAnimating, setIsAnimating] = useState(false)
  const [speedMs] = useState(180)
  const lastWeatherHourRef = useRef<number>(-1)

  const stopAnimation = () => {
    if (animationRef.current !== null) {
      cancelAnimationFrame(animationRef.current)
      animationRef.current = null
    }
    setIsAnimating(false)
    onBusyChange(false)
  }

  const updateDroneMarker = (
    missionNumber: number,
    coords: [number, number]
  ) => {
    if (!map) return

    if (!droneMarkersRef.current[missionNumber]) {
      const el = document.createElement('div')
      el.style.width = '32px'
      el.style.height = '32px'
      el.style.backgroundColor = MODEL_COLORS[model]
      el.style.mask = "url('/sprites/drone.svg') center / contain no-repeat"
      el.style.webkitMask = "url('/sprites/drone.svg') center / contain no-repeat"

      const marker = new maplibregl.Marker({ element: el })
      marker.setLngLat(coords).addTo(map)
      droneMarkersRef.current[missionNumber] = marker
    } else {
      droneMarkersRef.current[missionNumber].setLngLat(coords)
    }
  }

  const clearDroneMarkers = () => {
    Object.values(droneMarkersRef.current).forEach(marker => marker.remove())
    droneMarkersRef.current = {}
  }

  const animateFleet = () => {
    stopAnimation()
    clearDroneMarkers()

    const flights = missions
      .map(mission => {
        const drone = mission.models?.[model]
        return {
          number: mission.mission_number,
          coordinates: drone?.flown_trail_geojson.geometry.coordinates,
          simTimeHours: drone?.sim_time_hours ?? 0,
          telemetryLog: drone?.telemetry_log,
        }
      })
      .filter(flight => flight.coordinates && flight.coordinates.length > 1)

    if (flights.length === 0) return

    // Lock top bar, show saved mass-sim weather, and reset timeline to 0h
    onUseMassWeather()
    onBusyChange(true)
    lastWeatherHourRef.current = 0
    onTimeChange(0)

    const segmentDuration = speedMs
    const startTime = performance.now()
    setIsAnimating(true)

    const animate = (now: number) => {
      const elapsed = Math.max(0, now - startTime)
      const progress = elapsed / segmentDuration
      const step = Math.floor(progress)
      const fraction = progress - step

      let finished = true
      let activeSimHour = 0

      flights.forEach(flight => {
        const coordinates = flight.coordinates!
        const lastIdx = coordinates.length - 1

        const index = Math.min(step, lastIdx)
        const nextIndex = Math.min(index + 1, lastIdx)

        const start = coordinates[Math.max(0, index)]
        const end = coordinates[Math.max(0, nextIndex)]

        const longitude = start[0] + (end[0] - start[0]) * fraction
        const latitude = start[1] + (end[1] - start[1]) * fraction

        updateDroneMarker(flight.number, [longitude, latitude])

        if (step < lastIdx) {
          finished = false
          const flightHour =
            flight.telemetryLog?.[index]?.time_hours ??
            ((index + fraction) / lastIdx) * flight.simTimeHours
          if (flightHour > activeSimHour) {
            activeSimHour = flightHour
          }
        }
      })

      const snappedHour = Math.round(activeSimHour * 2) / 2
      if (!finished && snappedHour !== lastWeatherHourRef.current) {
        lastWeatherHourRef.current = snappedHour
        onTimeChange(snappedHour)
      }

      if (finished) {
        stopAnimation()
        return
      }

      animationRef.current = requestAnimationFrame(animate)
    }

    animationRef.current = requestAnimationFrame(animate)
  }

  async function runSimulation() {
    if (running || isBusy) return

    stopAnimation()
    clearDroneMarkers()

    setRunning(true)
    onBusyChange(true)
    setError('')

    try {
      const seed = Math.floor(Math.random() * 1000000000)

      const response = await fetch(
        `http://localhost:8000/api/flight/mass?num_missions=10&seed=${seed}&popup_storm=${popupStorm}`,
        { method: 'POST' }
      )

      if (!response.ok) {
        throw new Error(`Simulation failed (${response.status})`)
      }

      const data: { results: Mission[] } = await response.json()
      setMissions(data.results)

      // Switch the map to the saved mass-sim weather snapshot
      onUseMassWeather()
      onTimeChange(0)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error')
    } finally {
      setRunning(false)
      onBusyChange(false)
    }
  }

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

      const source = map.getSource('mass-routes') as
        | maplibregl.GeoJSONSource
        | undefined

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
            'line-opacity': 0.4,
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

  // Clean up mass simulation when switching modes.
  useEffect(() => {
    return () => {
      stopAnimation()
      clearDroneMarkers()

      const source = map?.getSource('mass-routes') as
        | maplibregl.GeoJSONSource
        | undefined

      source?.setData({
        type: 'FeatureCollection',
        features: [],
      })
    }
  }, [map])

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

      <button
        onClick={runSimulation}
        disabled={running || isBusy || !map}
      >
        {running ? 'Running 70 simulations...' : 'Run Simulation'}
      </button>

      <div style={{ marginTop: 12 }}>
        <label>AI Model: </label>
        <select
          value={model}
          disabled={running}
          onChange={e => {
            stopAnimation()
            clearDroneMarkers()
            setModel(e.target.value)
          }}
        >
          {Object.entries(MODELS).map(([key, label]) => (
            <option key={key} value={key}>{label}</option>
          ))}
        </select>

        <label style={{ display: 'flex', alignItems: 'center', gap: '4px', cursor: 'pointer', marginTop: 6 }}>
          <input
            type="checkbox"
            checked={popupStorm}
            disabled={running}
            onChange={(e) => setPopupStorm(e.target.checked)}
          />
          Pop-up Storm
        </label>
      </div>

      {error && <p style={{ color: '#f87171' }}>{error}</p>}

      {missions.length > 0 && (
        <>
					{/* Play or stop the fleet animation */}
					<button
						onClick={isAnimating ? stopAnimation : animateFleet}
            disabled={running}
            style={{ marginTop: 8 }}
					>
						{isAnimating ? 'Stop Animation' : 'Play Animation'}
					</button>
					<button onClick={() => setShowReport(true)}>
						View Simulation Report
					</button>
					{showReport && (
						<MassSimulationReport
							missions={missions}
							onBack={() => setShowReport(false)}
						/>
					)}
          <h4>Fleet Results</h4>
          <p>
            Arrived: {arrived} | Diverted: {diverted} | Crashed: {crashed}
          </p>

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