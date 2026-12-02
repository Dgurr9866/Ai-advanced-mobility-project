import { useEffect, useRef, useState } from 'react'

const HISTORY_URL = 'http://localhost:8000/api/flight/history'

interface HistoryFlight {
  id: number
  recorded_at: string
  simulation_id: string | null
  mission_number: number | null
  model_type: string
  origin: string | null
  destination: string | null
  start_lat: number
  start_lon: number
  goal_lat: number
  goal_lon: number
  status: string
  status_reason: string | null
  battery_percent: number
  estimated_arrival_battery: number
  flight_hours: number
  peak_danger: number
  flown_distance_miles: number
  reroute_count: number
  weather_source: string
  popup_storm_injected: boolean
}

interface HistoryPage {
  flights: HistoryFlight[]
  next_before_id: number | null
}

interface HistorySummary {
  total_flights: number
  mass_simulations: number
  average_battery_percent: number | null
  average_flight_hours: number | null
  average_peak_danger: number | null
  outcomes: Record<string, number>
}

async function fetchHistory<T>(url: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal })
  if (!response.ok) throw new Error(`Flight history request failed (HTTP ${response.status}).`)
  return response.json()
}

const cellStyle = { padding: '8px 12px', borderBottom: '1px solid #334155' }

export function FlightHistory() {
  const dialog = useRef<HTMLDialogElement>(null)
  const [open, setOpen] = useState(false)
  const [beforeId, setBeforeId] = useState<number | null>(null)
  const [simulationId, setSimulationId] = useState<string | null>(null)
  const [page, setPage] = useState<HistoryPage | null>(null)
  const [summary, setSummary] = useState<HistorySummary | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    const filter = new URLSearchParams()
    if (simulationId) filter.set('simulation_id', simulationId)
    const paging = new URLSearchParams(filter)
    if (beforeId !== null) paging.set('before_id', String(beforeId))
    Promise.all([
      fetchHistory<HistoryPage>(`${HISTORY_URL}?${paging}`, controller.signal),
      fetchHistory<HistorySummary>(`${HISTORY_URL}/summary?${filter}`, controller.signal),
    ]).then(([historyPage, statistics]) => {
      setPage(historyPage)
      setSummary(statistics)
    }).catch((cause: unknown) => {
      if (!controller.signal.aborted) {
        setError(cause instanceof Error ? cause.message : 'Could not load flight history.')
      }
    })
    return () => controller.abort()
  }, [open, beforeId, simulationId])

  const selectPage = (cursor: number | null, batchId: string | null) => {
    if (cursor === beforeId && batchId === simulationId) return
    setPage(null)
    setError('')
    setBeforeId(cursor)
    setSimulationId(batchId)
  }

  return (
    <>
      <button onClick={() => {
        setPage(null)
        setSummary(null)
        setError('')
        setBeforeId(null)
        setSimulationId(null)
        dialog.current?.showModal()
        setOpen(true)
      }}>Flight History</button>

      <dialog
        ref={dialog}
        aria-labelledby="flight-history-title"
        onClose={() => setOpen(false)}
        style={{
          width: 'min(1100px, 92vw)', maxHeight: '85vh', padding: '24px',
          color: '#f8fafc', background: '#0f172a', border: '1px solid #475569', borderRadius: 8,
        }}
      >
        <header style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 16 }}>
          <h2 id="flight-history-title">Flight History</h2>
          <button onClick={() => dialog.current?.close()}>Close</button>
        </header>
        {simulationId && <p>Mass simulation <code>{simulationId}</code></p>}
        {page && summary && (
          <>
            <p>{summary.total_flights} model outcomes · {summary.mass_simulations} mass simulations</p>
            {summary.total_flights > 0 && (
              <p>
                {Object.entries(summary.outcomes).map(([status, count]) => `${status} ${count}`).join(' · ')}
                {' · '}Average final battery {summary.average_battery_percent}%
                {' · '}Average flight time {summary.average_flight_hours} h
                {' · '}Average peak danger {summary.average_peak_danger}
              </p>
            )}
          </>
        )}
        {error && <p role="alert">{error}</p>}
        {!page && !error && open && <p role="status">Loading flight history…</p>}
        {page?.flights.length === 0 && <p>No flight outcomes recorded yet.</p>}
        {page && page.flights.length > 0 && (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left' }}>
              <thead>
                <tr>
                  {['Recorded', 'Route', 'Model', 'Outcome', 'Battery', 'Flight statistics', 'Weather', 'Mass simulation'].map(label =>
                    <th key={label} scope="col" style={cellStyle}>{label}</th>
                  )}
                </tr>
              </thead>
              <tbody>
                {page.flights.map(flight => (
                  <tr key={flight.id}>
                    <td style={cellStyle}>{new Date(flight.recorded_at).toLocaleString()}</td>
                    <td style={cellStyle}>
                      {flight.origin ?? `${flight.start_lat.toFixed(2)}, ${flight.start_lon.toFixed(2)}`}
                      {' → '}
                      {flight.destination ?? `${flight.goal_lat.toFixed(2)}, ${flight.goal_lon.toFixed(2)}`}
                    </td>
                    <td style={cellStyle}>{flight.model_type.replaceAll('_', ' ')}</td>
                    <td style={cellStyle}>
                      {flight.status}{flight.status_reason && <><br />{flight.status_reason}</>}
                    </td>
                    <td style={cellStyle}>
                      {flight.battery_percent}% final<br />{flight.estimated_arrival_battery}% planned arrival
                    </td>
                    <td style={cellStyle}>
                      {flight.flight_hours} h · {flight.flown_distance_miles} mi<br />
                      Peak danger {flight.peak_danger} · {flight.reroute_count} reroutes
                    </td>
                    <td style={cellStyle}>
                      {flight.weather_source === 'live' ? 'Live forecast' : 'Simulated'}
                      {flight.popup_storm_injected && <><br />Pop-up storm</>}
                    </td>
                    <td style={cellStyle}>
                      {flight.simulation_id ? (
                        <>
                          <button title={flight.simulation_id} onClick={() => selectPage(null, flight.simulation_id)}>
                            {flight.simulation_id.slice(0, 8)}
                          </button>
                          <br />Mission {flight.mission_number}
                        </>
                      ) : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <nav aria-label="Flight history pages" style={{ display: 'flex', gap: 8, marginTop: 16 }}>
          {simulationId && <button onClick={() => selectPage(null, null)}>All flights</button>}
          {beforeId !== null && <button onClick={() => selectPage(null, simulationId)}>Latest</button>}
          {page?.next_before_id != null && (
            <button onClick={() => selectPage(page.next_before_id, simulationId)}>Older flights</button>
          )}
        </nav>
      </dialog>
    </>
  )
}
