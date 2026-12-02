// React hooks for managing the map's lifecycle
// and accessing the HTML container.
import { useEffect, useRef, useState } from 'react'

// MapLibre library for rendering interactive vector maps.
import * as maplibregl from 'maplibre-gl'

// Default styling for MapLibre controls and components.
import 'maplibre-gl/dist/maplibre-gl.css'

// Custom application styling.
import './App.css'

// Import the background worker used to process map data.
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'

// FlightOverlay component for rendering flight paths and overlays on the map.
import { FlightOverlay } from './FlightOverlay'
import { FlightHistory } from './FlightHistory'

import { MassSimulationOverlay } from './MassSimulationOverlay'

// Configure MapLibre to use the worker bundled by Vite.
maplibregl.setWorkerUrl(workerUrl)

function App() {
  // State variable to track when the map is fully initialized and ready for interaction.
  const [mapReady, setMapReady] = useState<maplibregl.Map | null>(null)
  const [refreshTick, setRefreshTick] = useState(0)
  // Controls which flight simulation mode is active.
  const [simulationMode, setSimulationMode] = useState<'single' | 'mass'>('single')

  // Reference to the HTML element that will contain the map.
  const mapContainer = useRef<HTMLDivElement>(null)

  //shared colors for the key and map
  const DANGER_COLOR_STOPS: Array<[number, string, string]> = [
    [500, '#701a75', 'Crash Zone (500+)'],
    [100, '#991b1b', 'Extreme (100)'],
    [40,  '#ef4444', 'Severe (40)'],
    [25,  '#f97316', 'High (25)'],
    [15,  '#eab308', 'Moderate (15)'],
    [8,   '#84cc16', 'Low Risk (8)'],
    [0,   '#10b981', 'Optimal (0)'],
  ]

  // Ascending stops for MapLibre ['interpolate', ...]
  const ASCENDING_INTERPOLATE_STOPS = [...DANGER_COLOR_STOPS]
    .reverse()
    .flatMap(([value, color]) => [value, color]) as [number | string, ...(number | string)[]]

  // Top-to-bottom CSS gradient string derived from DANGER_COLOR_STOPS
  const LEGEND_GRADIENT = `linear-gradient(to bottom, ${DANGER_COLOR_STOPS.map(
    ([, color], index) => `${color} ${(index / (DANGER_COLOR_STOPS.length - 1)) * 100}%`
  ).join(', ')})`

  // used for weather
  const mapInstance = useRef<maplibregl.Map | null>(null)
  const latestWeatherRef = useRef<maplibregl.GeoJSONSourceSpecification['data'] | null>(null)
  const [weatherMode, setWeatherMode] = useState<'simulated' | 'live' | 'mass_sim'>('simulated')
  const [isSimBusy, setIsSimBusy] = useState(false)
  const [timeStepHours, setTimeStepHours] = useState<number>(0)

  const refreshWeather = async () => {
    try {
      const res = await fetch(`http://localhost:8000/api/weather/refresh`)
      if (!res.ok) throw new Error('Failed to refresh weather')

      setTimeStepHours(0) // use your actual time state setter name
      setRefreshTick((t) => t + 1) // forces the weather useEffect to re-fetch even if time was already 0
    } catch (err) {
      console.error(err)
    }
  }

  // Initialize the map after the component has mounted.
  useEffect(() => {

    // Ensure the HTML container exists before creating the map.
    if (!mapContainer.current) return

    // Create the interactive vector map.
    const map = new maplibregl.Map({
      container: mapContainer.current,

      // Vector map style provided by OpenFreeMap.
      style: 'https://tiles.openfreemap.org/styles/positron',

      // Initial map center (longitude, latitude).
      center: [-81.5, 27.8],

      // Initial zoom level.
      zoom: 6,
      
      // Prevent zooming out beyond the initial zoom level.
      minZoom: 6,

      // Restrict map movement to the Florida region.
      maxBounds: [
        [-92, 23.8], // Southwest boundary
        [-75, 32.5]  // Northeast boundary
      ]
    })

    mapInstance.current = map
    setMapReady(map)

    // Add zoom and compass controls.
    map.addControl(new maplibregl.NavigationControl())
    
    // Wait for the map to finish loading.
    map.on('load', () => {
      // Add a source for the planned route, initially empty.
      map.addSource('planned-route', {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: [] },
      })

      // Draw the planned route as a black line.
      map.addLayer({
        id: 'planned-route-line',
        type: 'line',
        source: 'planned-route',
        paint: {
          'line-color': '#111827',
          'line-width': 4,
        },
      })

      //add weather grid 
      map.addSource('weather-grid', {
        type: 'geojson',
        data: latestWeatherRef.current ?? {
          type: 'FeatureCollection',
          features: [],
        },
      })

      map.addLayer({
        id: 'weather-fill',
        type: 'fill',
        source: 'weather-grid',
        paint: {
          'fill-color': [
            'interpolate',
            ['linear'],
            ['get', 'danger_value'],
            ...ASCENDING_INTERPOLATE_STOPS,
          ],
          'fill-opacity': 0.45,
          'fill-antialias': false,
        },
      })

      // Register Florida's geographical boundary data.
      map.addSource('florida', {
        type: 'geojson',
        data: '/data/florida.geojson'
      })
      // Draw an outline around Florida's geographical boundary.
      map.addLayer({
        id: 'florida-border',
        type: 'line',
        source: 'florida',
        paint: {
          'line-color': '#000000',
          'line-width': 3,
          'line-opacity': 0.4
        }
      })

      mapInstance.current = map

      return () => {
        setMapReady(null)
        map.remove()
      }
    })

    // Destroy the map when the component unmounts
    // to prevent memory and resource leaks.
    return () => {
      mapInstance.current = null
      map.remove()
    }

  }, []) // Empty dependency array prevents reinitialization on updates.

  // contacts the weather api to update the map
  useEffect(() => {
    let isCancelled = false

    fetch(
      `http://localhost:8000/api/weather?mode=${weatherMode}&time_step_hours=${timeStepHours}`
    )
      .then((response) => {
        if (!response.ok) {
          throw new Error(`Weather API error: ${response.status}`)
        }
        return response.json()
      })
      .then((weatherGeoJson) => {
        if (isCancelled) return

        latestWeatherRef.current = weatherGeoJson

        const map = mapInstance.current
        if (!map) return
 
        const source = map.getSource('weather-grid') as
          | maplibregl.GeoJSONSource
          | undefined

        if (source) {
          source.setData(weatherGeoJson)
        }
      })
      .catch((error) => {
        if (!isCancelled) {
          console.error('Failed to fetch weather layer:', error)
        }
      })

    return () => {
      isCancelled = true
    }
  }, [weatherMode, timeStepHours, refreshTick]) // Re-fetch weather when mode, time step, or refresh tick changes

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', width: '100vw' }}>
      <div style={{ display: 'flex', gap: '16px', padding: '10px', backgroundColor: '#1e293b', color: '#fff', alignItems: 'center' }}>
        {/* Simulation mode selector */}
        <select
          value={simulationMode}
          disabled={isSimBusy}
          onChange={(event) => {
            const nextMode = event.target.value as 'single' | 'mass'
            setSimulationMode(nextMode)
            // Switch off the mass sim weather snapshot when returning to single flight
            if (nextMode === 'single' && weatherMode === 'mass_sim') {
              setWeatherMode('simulated')
            }
          }}
        >
          <option value="single">Single Flight</option>
          <option value="mass">Mass Simulation</option>
        </select>

        <select
          value={weatherMode}
          disabled={isSimBusy}
          onChange={(event) => {
            const source = mapInstance.current?.getSource('weather-grid') as
              | maplibregl.GeoJSONSource
              | undefined
            if (source) {
              source.setData({ type: 'FeatureCollection', features: [] })
            }
            setWeatherMode(event.target.value as 'simulated' | 'live' | 'mass_sim')
          }}
        >
          <option value="simulated">Simulated Storms</option>
          <option value="live">Live Forecast</option>
          {simulationMode === 'mass' && (
            <option value="mass_sim">Mass Sim Snapshot</option>
          )}
        </select>

        <label>
          Time: +{timeStepHours.toFixed(1)} hrs{' '}
          <input
            type="range"
            min={0}
            max={12}
            step={0.5}
            disabled={isSimBusy}
            value={timeStepHours}
            onChange={(event) => setTimeStepHours(parseFloat(event.target.value))}
          />
        </label>
        <FlightHistory />
        {weatherMode === 'simulated' && (
          <button
            onClick={refreshWeather}
            disabled={isSimBusy}
            style={{
              backgroundColor: isSimBusy ? '#475569' : '#2563eb',
              color: '#fff',
              border: 'none',
              borderRadius: '4px',
              padding: '5px 10px',
              fontWeight: 600,
              cursor: isSimBusy ? 'not-allowed' : 'pointer',
            }}
          >
            Refresh Simulated Weather
          </button>
        )}
      </div>

      {/* Renders the map and legend */}
      <div style={{ position: 'relative', flex: 1, minHeight: 0, width: '100%' }}>
        <div
          ref={mapContainer}
          style={{ position: 'absolute', inset: 0 }}
        />

        {/* Mass simulation controls and fleet routes */}
        {simulationMode === 'mass' && (
          <MassSimulationOverlay
            map={mapReady}
            onTimeChange={setTimeStepHours}
            onUseMassWeather={() => {
              setWeatherMode('mass_sim')
              setRefreshTick((t) => t + 1)
            }}
            isBusy={isSimBusy}
            onBusyChange={setIsSimBusy}
          />
        )}

        {/* Single flight overlay */}
        {simulationMode === 'single' && (
          <FlightOverlay
            map={mapReady}
            weatherMode={weatherMode === 'mass_sim' ? 'simulated' : weatherMode}
            timeStepHours={timeStepHours}
            onTimeChange={setTimeStepHours}
            isBusy={isSimBusy}
            onBusyChange={setIsSimBusy}
          />
        )}

        {/* Vertical Side Legend */}
        <div
          style={{
            position: 'absolute',
            bottom: '28px',
            right: '16px',
            backgroundColor: 'rgba(15, 23, 42, 0.9)',
            backdropFilter: 'blur(6px)',
            color: '#f8fafc',
            padding: '12px 14px',
            borderRadius: '8px',
            boxShadow: '0 4px 14px rgba(0, 0, 0, 0.3)',
            fontSize: '12px',
            zIndex: 10,
          }}
        >
          <div style={{ fontWeight: 600, marginBottom: '10px', fontSize: '13px' }}>
            Airspace Danger
          </div>

          <div style={{ display: 'flex', alignItems: 'stretch', gap: '10px' }}>
            <div
              style={{
                width: '12px',
                borderRadius: '4px',
                background: LEGEND_GRADIENT,
              }}
            />

            <div
              style={{
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                gap: '8px',
              }}
            >
              {DANGER_COLOR_STOPS.map(([value, , label]) => (
                <span key={value} style={{ lineHeight: 1 }}>
                  {label}
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

// Export the main application component.
export default App
