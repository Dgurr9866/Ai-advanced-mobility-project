// frontend/src/FlightOverlay.tsx
import { useEffect, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'

import { FlightReportView } from './FlightReportView'

interface FlightOverlayProps {
  map: maplibregl.Map | null
  weatherMode: 'simulated' | 'live'
  timeStepHours: number
  onTimeChange: (hours: number) => void
  isBusy: boolean
  onBusyChange: (busy: boolean) => void
}

const API_BASE = 'http://localhost:8000'

const CITY_PRESETS: Record<string, [number, number]> = {
  Miami: [-80.1918, 25.7617],
  Orlando: [-81.3792, 28.5383],
  Tampa: [-82.4572, 27.9506],
  Jacksonville: [-81.6557, 30.3322],
  Tallahassee: [-84.2807, 30.4383],
  'Fort Myers': [-81.8723, 26.6406],
}

const MODEL_STYLES: Record<string, { label: string; color: string }> = {
  baseline: { label: 'Base', color: '#64748b' },
  physics_fallback: { label: 'Physics', color: '#10b981' },
  hybrid_ml: { label: 'Hybrid ML', color: '#2563eb' },
  rl_qlearning: { label: 'RL Q-Learn', color: '#f59e0b' },
  safe_eco: { label: 'Safe+Bat', color: '#a855f7' },
  safe_fast: { label: 'Safe+Spd', color: '#06b6d4' },
  eco_fast: { label: 'Bat+Spd', color: '#ec4899' },
}

const ALL_MODELS = Object.keys(MODEL_STYLES)

const EMPTY_GEOJSON = {
  type: 'FeatureCollection' as const,
  features: [],
}

export function FlightOverlay({
  map,
  weatherMode,
  onTimeChange,
  isBusy,
  onBusyChange,
}: FlightOverlayProps) {
  const [startCity, setStartCity] = useState('Miami')
  const [goalCity, setGoalCity] = useState('Jacksonville')
  const [cities, setCities] = useState<Record<string, [number, number]>>(CITY_PRESETS)

  useEffect(() => {
    fetch(`${API_BASE}/api/cities?min_population=75000`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data && Object.keys(data).length > 0) {
          setCities(data)
        }
      })
      .catch(() => {}) // Keep CITY_PRESETS fallback if endpoint isn't ready
  }, [])

  const [showReport, setShowReport] = useState(false)
  const [runWeatherSource, setRunWeatherSource] = useState<'live' | 'simulated' | undefined>()

  const [modelType, setModelType] = useState('hybrid_ml')
  const [speedMs, setSpeedMs] = useState(180)
  const [popupStorm, setPopupStorm] = useState(true)

  const [plan, setPlan] = useState<any>(null)
  const [activeResults, setActiveResults] = useState<Record<string, any> | null>(null)
  const [liveTelemetryMap, setLiveTelemetryMap] = useState<Record<string, any>>({})
  const [isLoading, setIsLoading] = useState(false)
  const [isAnimating, setIsAnimating] = useState(false)

  const animationRef = useRef<number | null>(null)
  const lastWeatherTimeRef = useRef<number>(-1)
  const droneMarkersRef = useRef<Record<string, maplibregl.Marker>>({})
  const checkpointMarkersRef = useRef<maplibregl.Marker[]>([])

  const stopAnimation = () => {
    if (animationRef.current !== null) {
      window.clearInterval(animationRef.current)
      animationRef.current = null
    }
    setIsAnimating(false)
  }

  const clearAllDroneMarkers = () => {
    Object.values(droneMarkersRef.current).forEach((m) => m.remove())
    droneMarkersRef.current = {}
  }

  // Creates or moves a labeled pill marker for a specific model
  const updateDroneMarker = (modelKey: string, coords: [number, number]) => {
    if (!map) return
    const style = MODEL_STYLES[modelKey] || { label: modelKey, color: '#2563eb' }

    if (!droneMarkersRef.current[modelKey]) {
      const el = document.createElement('div')
      el.textContent = style.label
      el.style.backgroundColor = style.color
      el.style.color = '#ffffff'
      el.style.fontSize = '10px'
      el.style.fontWeight = '700'
      el.style.padding = '2px 6px'
      el.style.borderRadius = '999px'
      el.style.border = '2px solid #ffffff'
      el.style.boxShadow = '0 2px 6px rgba(0, 0, 0, 0.5)'
      el.style.whiteSpace = 'nowrap'

      droneMarkersRef.current[modelKey] = new maplibregl.Marker({ element: el })
        .setLngLat(coords)
        .addTo(map)
    } else {
      droneMarkersRef.current[modelKey].setLngLat(coords)
    }
  }

  const clearCheckpointMarkers = () => {
    checkpointMarkersRef.current.forEach((m) => m.remove())
    checkpointMarkersRef.current = []
  }

  const showCheckpointMarkers = (checkpoints: any[]) => {
    clearCheckpointMarkers()
    if (!map || !checkpoints) return

    checkpoints.forEach((cp) => {
      const badge = document.createElement('div')
      badge.textContent = `+${cp.time_hours}h`
      badge.style.backgroundColor = 'rgba(15, 23, 42, 0.9)'
      badge.style.color = '#f8fafc'
      badge.style.fontSize = '11px'
      badge.style.fontWeight = '700'
      badge.style.padding = '2px 6px'
      badge.style.borderRadius = '10px'
      badge.style.border = cp.danger >= 20 ? '2px solid #f59e0b' : '1px solid #94a3b8'
      badge.style.cursor = 'pointer'
      badge.style.boxShadow = '0 2px 6px rgba(0,0,0,0.4)'

      badge.addEventListener('click', () => {
        const snappedTime = Math.round(cp.time_hours * 2) / 2
        onTimeChange(snappedTime)
        clearAllDroneMarkers()
        updateDroneMarker(modelType, cp.coordinates)
      })

      const marker = new maplibregl.Marker({ element: badge })
        .setLngLat(cp.coordinates)
        .addTo(map)

      checkpointMarkersRef.current.push(marker)
    })
  }

  // Ensures planned-route + all 4 model trail layers exist on top of the weather grid
  const ensureFlightLayers = (targetMap: maplibregl.Map): boolean => {
    if (!targetMap.isStyleLoaded()) return false

    if (!targetMap.getSource('planned-route')) {
      targetMap.addSource('planned-route', { type: 'geojson', data: EMPTY_GEOJSON })
      targetMap.addLayer({
        id: 'planned-route-line',
        type: 'line',
        source: 'planned-route',
        paint: {
          'line-color': '#0f172a',
          'line-width': 3,
          'line-dasharray': [2, 2],
        },
      })
    }

    ALL_MODELS.forEach((key) => {
      const srcId = `trail-${key}`
      const layerId = `trail-line-${key}`
      if (!targetMap.getSource(srcId)) {
        targetMap.addSource(srcId, { type: 'geojson', data: EMPTY_GEOJSON })
        targetMap.addLayer({
          id: layerId,
          type: 'line',
          source: srcId,
          paint: {
            'line-color': MODEL_STYLES[key].color,
            'line-width': 4,
            'line-opacity': 0.9,
          },
        })
      }
    })

    if (targetMap.getLayer('planned-route-line')) targetMap.moveLayer('planned-route-line')
    ALL_MODELS.forEach((key) => {
      const layerId = `trail-line-${key}`
      if (targetMap.getLayer(layerId)) targetMap.moveLayer(layerId)
    })

    return true
  }

  useEffect(() => {
    onBusyChange(isLoading || isAnimating)
    return () => onBusyChange(false)
  }, [isLoading, isAnimating, onBusyChange])

  useEffect(() => {
    if (!map) return

    const onReady = () => ensureFlightLayers(map)
    onReady()

    map.on('load', onReady)
    map.on('style.load', onReady)

    return () => {
      map.off('load', onReady)
      map.off('style.load', onReady)
      stopAnimation()
      clearAllDroneMarkers()
      clearCheckpointMarkers()
      // Clear old flight paths when switching modes.
      const sourceIds = [
        'planned-route',
        ...ALL_MODELS.map((key) => `trail-${key}`)
      ]

      sourceIds.forEach((id) => {
        const source = map.getSource(id) as maplibregl.GeoJSONSource | undefined
        source?.setData(EMPTY_GEOJSON)
      })
    }
  }, [map])

  const setSourceData = (sourceId: string, data: any) => {
    if (!map) return
    ensureFlightLayers(map)
    const source = map.getSource(sourceId) as maplibregl.GeoJSONSource | undefined
    source?.setData(data)
  }

  const clearAllTrails = () => {
    ALL_MODELS.forEach((key) => setSourceData(`trail-${key}`, EMPTY_GEOJSON))
  }

  const clearFlight = () => {
    stopAnimation()
    setPlan(null)
    setActiveResults(null)
    setLiveTelemetryMap({})
    setSourceData('planned-route', EMPTY_GEOJSON)
    clearAllTrails()
    clearAllDroneMarkers()
    clearCheckpointMarkers()
  }

  // 1. Pre-flight HITL step: request A* plan & preview on map
  const handlePlanFlight = async () => {
    stopAnimation()
    setActiveResults(null)
    setLiveTelemetryMap({})
    setIsLoading(true)
    onTimeChange(0)
    clearAllTrails()
    clearAllDroneMarkers()

    const [startLon, startLat] = cities[startCity]
    const [goalLon, goalLat] = cities[goalCity]

    try {
      const params = new URLSearchParams({
        start_lon: String(startLon),
        start_lat: String(startLat),
        goal_lon: String(goalLon),
        goal_lat: String(goalLat),
        mode: weatherMode,
        time_step_hours: '0',
      })
      const res = await fetch(`${API_BASE}/api/flight/plan?${params}`)
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Failed to plan flight')

      setPlan({ ...data, startCity, goalCity })
      setSourceData('planned-route', data.route_geojson)
      updateDroneMarker(modelType, data.start)
      showCheckpointMarkers(data.route_geojson.properties.time_checkpoints)
    } catch (err) {
      console.error(err)
    } finally {
      setIsLoading(false)
    }
  }

  // 2A. Run single selected model
  const handleApproveAndLaunch = async () => {
    if (!plan?.flight_id) return
    setIsLoading(true)
    onTimeChange(0)

    try {
      const params = new URLSearchParams({
        flight_id: plan.flight_id,
        model_type: modelType,
        popup_storm: String(popupStorm),
        mode: weatherMode,
      })
      const res = await fetch(`${API_BASE}/api/flight/run?${params}`)
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Failed to run flight')

      const resultsObj = { [modelType]: data.drone }
      setRunWeatherSource(data.weather_source)
      setActiveResults(resultsObj)
      clearCheckpointMarkers()
      animateMultipleTrails(resultsObj)
    } catch (err) {
      console.error(err)
    } finally {
      setIsLoading(false)
    }
  }

  // 2B. Race all 4 models simultaneously
  const handleRunAll = async () => {
    if (!plan?.flight_id) return
    setIsLoading(true)
    onTimeChange(0)

    try {
      const params = new URLSearchParams({
        flight_id: plan.flight_id,
        popup_storm: String(popupStorm),
        mode: weatherMode,
      })
      const res = await fetch(`${API_BASE}/api/flight/run_all?${params}`)
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Failed to run all models')

      setRunWeatherSource(data.weather_source)
      setActiveResults(data.results)
      clearCheckpointMarkers()
      animateMultipleTrails(data.results)
    } catch (err) {
      console.error(err)
    } finally {
      setIsLoading(false)
    }
  }

  const animateMultipleTrails = (resultsByModel: Record<string, any>) => {
    stopAnimation()
    clearAllTrails()
    clearAllDroneMarkers()
    lastWeatherTimeRef.current = -1

    const modelKeys = Object.keys(resultsByModel)
    const maxSteps = Math.max(
      ...modelKeys.map((k) => resultsByModel[k].flown_trail_geojson.geometry.coordinates.length)
    )
    if (maxSteps < 2) return

    setIsAnimating(true)
    let step = 1

    animationRef.current = window.setInterval(() => {
      const nextTelemetry: Record<string, any> = {}
      let maxTimeThisTick = 0

      modelKeys.forEach((key) => {
        const coords: number[][] = resultsByModel[key].flown_trail_geojson.geometry.coordinates
        const log: any[] = resultsByModel[key].telemetry_log

        const clampedStep = Math.min(step, coords.length - 1)
        const slice = coords.slice(0, clampedStep + 1)
        const latestPos = slice[slice.length - 1]

        setSourceData(`trail-${key}`, {
          type: 'Feature',
          geometry: { type: 'LineString', coordinates: slice },
          properties: {},
        })
        updateDroneMarker(key, latestPos as [number, number])

        const tEntry = log[Math.min(clampedStep - 1, log.length - 1)]
        if (tEntry) {
          nextTelemetry[key] = {
            ...tEntry,
            finished: step >= coords.length - 1,
          }
          if (tEntry.time_hours > maxTimeThisTick) {
            maxTimeThisTick = tEntry.time_hours
          }
        }
      })

      setLiveTelemetryMap(nextTelemetry)

      const snappedTime = Math.round(maxTimeThisTick * 2) / 2
      if (snappedTime !== lastWeatherTimeRef.current) {
        lastWeatherTimeRef.current = snappedTime
        onTimeChange(snappedTime)
      }

      step += 1
      if (step >= maxSteps) {
        stopAnimation()
      }
    }, speedMs)
  }

  return (
    <>
      {/* Top-Left Flight Controls */}
      <div
        style={{
          position: 'absolute',
          top: '14px',
          left: '14px',
          backgroundColor: 'rgba(15, 23, 42, 0.92)',
          backdropFilter: 'blur(6px)',
          color: '#f8fafc',
          padding: '12px 14px',
          borderRadius: '8px',
          boxShadow: '0 4px 14px rgba(0, 0, 0, 0.3)',
          fontSize: '12px',
          display: 'flex',
          flexDirection: 'column',
          gap: '8px',
          zIndex: 15,
        }}
      >
        <div style={{ fontWeight: 700, fontSize: '13px' }}>Flight Planner</div>

        <div style={{ display: 'flex', gap: '6px' }}>
          <select value={startCity} onChange={(e) => setStartCity(e.target.value)}>
            {Object.keys(cities).map((city) => (
              <option key={city} value={city}>
                From: {city}
              </option>
            ))}
          </select>

          <select value={goalCity} onChange={(e) => setGoalCity(e.target.value)}>
            {Object.keys(cities).map((city) => (
              <option key={city} value={city}>
                To: {city}
              </option>
            ))}
          </select>

          <select value={modelType} onChange={(e) => setModelType(e.target.value)}>
            <option value="baseline">Baseline (No Adaptation)</option>
            <option value="physics_fallback">Base + Physics Backup</option>
            <option value="hybrid_ml">Hybrid ML (RandomForest)</option>
            <option value="rl_qlearning">RL (Q-Learning)</option>
            <option value="safe_eco">Safe + Battery (GB)</option>
            <option value="safe_fast">Safe + Speed (GB)</option>
            <option value="eco_fast">Battery + Speed (GB)</option>
          </select>

          <button
            onClick={handlePlanFlight}
            disabled={isLoading || isBusy}
            style={{
              backgroundColor: '#2563eb',
              color: '#fff',
              border: 'none',
              borderRadius: '4px',
              padding: '5px 10px',
              fontWeight: 600,
              cursor: 'pointer',
            }}
          >
            Plan Flight
          </button>
        </div>

        <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
            Speed:
            <select value={speedMs} onChange={(e) => setSpeedMs(Number(e.target.value))}>
              <option value={300}>Slow</option>
              <option value={180}>Normal</option>
              <option value={80}>Fast</option>
            </select>
          </label>

          <label style={{ display: 'flex', alignItems: 'center', gap: '4px', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={popupStorm}
              onChange={(e) => setPopupStorm(e.target.checked)}
            />
            Pop-up Storm
          </label>
        </div>
      </div>

      {/* Pre-Flight HITL Approval Card */}
      {plan && !activeResults && (
        <div
          style={{
            position: 'absolute',
            top: '136px',
            left: '14px',
            maxWidth: '350px',
            backgroundColor: 'rgba(15, 23, 42, 0.96)',
            color: '#f8fafc',
            padding: '14px 16px',
            borderRadius: '8px',
            borderLeft: '4px solid #22c55e',
            boxShadow: '0 6px 20px rgba(0, 0, 0, 0.4)',
            fontSize: '12px',
            lineHeight: 1.5,
            zIndex: 20,
          }}
        >
          <div style={{ fontWeight: 700, color: '#4ade80', marginBottom: '6px' }}>
            Approve Flight Plan ({plan.startCity} → {plan.goalCity})
          </div>
          <div style={{ color: '#cbd5e1', marginBottom: '8px' }}>
            Distance: <b>{plan.summary.distance_miles} mi</b>
            <br />
            Est. Arrival Battery: <b>{plan.summary.estimated_arrival_battery}%</b>
            <br />
            Max Forecast Danger: <b>{plan.summary.max_danger}</b>
          </div>

          <div style={{ fontSize: '11px', color: '#93c5fd', marginBottom: '10px' }}>
            Tip: Click any <b>+Xh</b> badge on the route to preview weather at that time.
          </div>

          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            <button
              onClick={handleApproveAndLaunch}
              disabled={isLoading}
              style={{
                backgroundColor: '#22c55e',
                color: '#0f172a',
                fontWeight: 700,
                border: 'none',
                borderRadius: '4px',
                padding: '6px 10px',
                cursor: 'pointer',
              }}
            >
              Launch Selected
            </button>

            <button
              onClick={handleRunAll}
              disabled={isLoading}
              style={{
                backgroundColor: '#f59e0b',
                color: '#0f172a',
                fontWeight: 700,
                border: 'none',
                borderRadius: '4px',
                padding: '6px 10px',
                cursor: 'pointer',
              }}
            >
              Race All
            </button>

            <button
              onClick={clearFlight}
              style={{
                backgroundColor: '#334155',
                color: '#f8fafc',
                border: 'none',
                borderRadius: '4px',
                padding: '6px 10px',
                cursor: 'pointer',
              }}
            >
              Reject
            </button>
          </div>
        </div>
      )}

      {/* Live Telemetry & Side-by-Side Comparison Card */}
      {activeResults && (
        <div
          style={{
            position: 'absolute',
            top: '136px',
            left: '14px',
            minWidth: '340px',
            backgroundColor: 'rgba(15, 23, 42, 0.94)',
            color: '#f8fafc',
            padding: '12px 14px',
            borderRadius: '8px',
            fontSize: '12px',
            lineHeight: 1.6,
            zIndex: 15,
          }}
        >
          <div style={{ fontWeight: 700, marginBottom: '6px' }}>
            Flight Telemetry ({plan?.startCity} → {plan?.goalCity})
          </div>
          {Object.entries(activeResults).map(([key, droneData]) => {
            const style = MODEL_STYLES[key] || { label: key, color: '#2563eb' }
            const t = liveTelemetryMap[key]
            const showFinal = !isAnimating || t?.finished
            return (
              <div
                key={key}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  borderTop: '1px solid rgba(255,255,255,0.08)',
                  paddingTop: '4px',
                  marginTop: '4px',
                }}
              >
                <span
                  style={{
                    width: '10px',
                    height: '10px',
                    borderRadius: '50%',
                    backgroundColor: style.color,
                    display: 'inline-block',
                    flexShrink: 0,
                  }}
                />
                <b style={{ minWidth: '72px' }}>{style.label}:</b>
                <span>
                  {showFinal ? (
                    <b>{droneData.status}</b>
                  ) : (
                    <span>{t?.action || 'IN_FLIGHT'}</span>
                  )}{' '}
                  | Bat: <b>{t ? `${t.battery_percent}%` : `${droneData.battery_percent}%`}</b> |{' '}
                  Max Dng: <b>{t ? t.max_danger : droneData.max_danger_encountered}</b> |{' '}
                  t=+{t ? t.time_hours : droneData.sim_time_hours}h
                </span>
              </div>
            )
          })}
          <button
            onClick={() => setShowReport(true)}
            style={{
              marginTop: '10px',
              width: '100%',
              backgroundColor: '#2563eb',
              color: '#ffffff',
              border: 'none',
              borderRadius: '5px',
              padding: '7px 10px',
              fontWeight: 700,
              cursor: 'pointer',
              fontSize: '12px',
            }}
          >
            View AI Decision Report →
          </button>
        </div>  
      )}
      {showReport && activeResults && plan && (
        <FlightReportView
          startCity={plan.startCity}
          goalCity={plan.goalCity}
          plannedArrivalBattery={plan.summary.estimated_arrival_battery}
          weatherSource={runWeatherSource}
          results={activeResults}
          modelStyles={MODEL_STYLES}
          onBack={() => setShowReport(false)}
        />
      )}
    </>
  )
}
