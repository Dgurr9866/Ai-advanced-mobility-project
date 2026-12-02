import { Fragment, useState } from 'react'
import type { ReactNode } from 'react'

export interface HistoryFlight {
  id: number
  flight_id: string
  recorded_at: string
  simulation_id: string | null
  mission_number: number | null
  model_type: string
  route_label: string
  status: string
  status_reason: string | null
  battery_percent: number
  battery_used: number
  battery_per_mile: number | null
  estimated_arrival_battery: number
  flight_hours: number
  peak_danger: number
  direct_distance_miles: number
  planned_distance_miles: number
  flown_distance_miles: number
  route_efficiency: number | null
  performance_score: number | null
  safety_score: number
  energy_score: number | null
  performance_rank?: number
  reroute_count: number
  weather_source: string
  popup_storm_injected: boolean
  telemetry: {
    final_position: [number, number] | null
    telemetry_steps: number
    peak_wind_mph: number | null
    peak_headwind_mph: number | null
    peak_rain_in_hr: number | null
    reroutes_requested: number
  } | null
}

export interface HistoryBatch {
  simulation_id: string
  recorded_at: string
  missions: number
  flights: number
  arrived: number
  crashed: number
  aborted: number
  average_score: number | null
}

export interface ModelStatistics {
  model_type: string
  flights: number
  arrival_rate: number
  crash_rate: number
  aborted: number
  scored_flights: number
  average_battery_per_mile: number | null
  average_route_efficiency: number | null
  average_score: number | null
}

export interface CrashReason {
  reason: string
  flights: number
}

export interface Sort {
  key: string
  descending: boolean
}

interface Column<Row> {
  key: string
  label: string
  display: (row: Row) => ReactNode
}

interface TableOptions {
  sort: Sort
  onSort: (key: string) => void
}

function measure(value: number | null, unit = '', digits = 1) {
  return value === null ? '—' : value.toFixed(digits) + unit
}

const modelName = (name: string) => name.replaceAll('_', ' ')
const recordedAt = (date: string) => new Date(date).toLocaleString()

function TableHeader<Row>({ columns, sort, onSort }: TableOptions & { columns: Column<Row>[] }) {
  return (
    <thead><tr>
      {columns.map(({ key, label }) => (
        <th key={key} scope="col" aria-sort={sort.key === key ? (sort.descending ? 'descending' : 'ascending') : undefined}>
          <button type="button" onClick={() => onSort(key)}>
            {label}{sort.key === key && <span aria-hidden="true">{sort.descending ? ' ↓' : ' ↑'}</span>}
          </button>
        </th>
      ))}
    </tr></thead>
  )
}

function FlightDetails({ flight, openBatch }: { flight: HistoryFlight; openBatch: (id: string) => void }) {
  const telemetry = flight.telemetry
  const values = [
    ['Flight ID', flight.flight_id],
    ['Outcome reason', flight.status_reason || 'No reason recorded'],
    ['Flight time', measure(flight.flight_hours, ' h', 2)],
    ['Weather', (flight.weather_source === 'live' ? 'Live forecast' : 'Simulated') +
      (flight.popup_storm_injected ? ' · Pop-up storm scenario' : '')],
    ['Distance', `${measure(flight.flown_distance_miles, ' mi')} flown · ${measure(flight.planned_distance_miles, ' mi')} planned · ${measure(flight.direct_distance_miles, ' mi')} direct`],
    ['Battery', `${measure(flight.battery_used, ' pp')} used · ${measure(flight.estimated_arrival_battery, '%')} planned at arrival`],
    ['Reroutes', `${flight.reroute_count} applied${telemetry ? ` · ${telemetry.reroutes_requested} requested` : ''}`],
  ]
  if (telemetry) {
    values.push(
      ['Peak sampled wind', measure(telemetry.peak_wind_mph, ' mph')],
      ['Peak sampled headwind', measure(telemetry.peak_headwind_mph, ' mph')],
      ['Peak sampled rain', measure(telemetry.peak_rain_in_hr, ' in/hr', 3)],
      ['Final coordinates', telemetry.final_position ? [...telemetry.final_position].reverse().join(', ') : '—'],
      ['Telemetry samples', String(telemetry.telemetry_steps)],
    )
  }
  if (flight.performance_score !== null) {
    values.push(['Score components', `${measure(flight.safety_score)} safety · ${measure(flight.energy_score)} energy · ${measure(flight.route_efficiency)} route`])
  }
  return (
    <>
      <dl>
        {values.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
      </dl>
      {!telemetry && <p>Detailed telemetry is unavailable for this saved flight.</p>}
      {flight.simulation_id && (
        <button type="button" onClick={() => openBatch(flight.simulation_id!)}>
          Open mass simulation {flight.simulation_id.slice(0, 8)} · Mission {flight.mission_number}
        </button>
      )}
    </>
  )
}

export function FlightTable({ flights, sort, onSort, openBatch }: TableOptions & {
  flights: HistoryFlight[]
  openBatch: (id: string) => void
}) {
  const [expanded, setExpanded] = useState<number | null>(null)
  const columns: Column<HistoryFlight>[] = [
    { key: 'recorded', label: 'Recorded', display: flight => recordedAt(flight.recorded_at) },
    { key: 'route', label: 'Route', display: flight => flight.route_label },
    { key: 'model', label: 'Model', display: flight => modelName(flight.model_type) },
    { key: 'outcome', label: 'Outcome', display: flight => flight.status },
    { key: 'duration', label: 'Time (h)', display: flight => measure(flight.flight_hours, '', 2) },
    { key: 'danger', label: 'Peak danger', display: flight => measure(flight.peak_danger) },
    { key: 'battery', label: 'Final battery', display: flight => measure(flight.battery_percent, '%') },
    { key: 'energy', label: 'Battery used (pp/mi)', display: flight => measure(flight.battery_per_mile, '', 3) },
    { key: 'route_efficiency', label: 'Route efficiency', display: flight => measure(flight.route_efficiency, '%') },
    { key: 'score', label: 'Score / 100', display: flight => (
      <>{flight.performance_rank !== undefined && <strong>#{flight.performance_rank} · </strong>}{measure(flight.performance_score)}</>
    ) },
  ]
  return (
    <div className="flight-history-scroll">
      <table>
        <TableHeader columns={columns} sort={sort} onSort={onSort} />
        <tbody>
          {flights.map(flight => (
            <Fragment key={flight.id}>
              <tr>
                {columns.map(({ key, display }) => (
                  <td key={key}>
                    {key === 'route' ? (
                      <button type="button" aria-expanded={expanded === flight.id}
                        onClick={() => setExpanded(expanded === flight.id ? null : flight.id)}>
                        <span aria-hidden="true">{expanded === flight.id ? '▾ ' : '▸ '}</span>{display(flight)}
                      </button>
                    ) : display(flight)}
                  </td>
                ))}
              </tr>
              {expanded === flight.id && (
                <tr className="flight-history-details">
                  <td colSpan={columns.length}><FlightDetails flight={flight} openBatch={openBatch} /></td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function BatchTable({ batches, sort, onSort, openBatch }: TableOptions & {
  batches: HistoryBatch[]
  openBatch: (id: string) => void
}) {
  const columns: Column<HistoryBatch>[] = [
    { key: 'recorded', label: 'Recorded', display: batch => recordedAt(batch.recorded_at) },
    { key: 'simulation', label: 'Simulation ID', display: batch => (
      <button type="button" title={batch.simulation_id} onClick={() => openBatch(batch.simulation_id)}>
        {batch.simulation_id.slice(0, 8)}
      </button>
    ) },
    { key: 'missions', label: 'Recorded missions', display: batch => batch.missions },
    { key: 'flights', label: 'Flights', display: batch => batch.flights },
    { key: 'arrived', label: 'Arrived', display: batch => batch.arrived },
    { key: 'crashed', label: 'Crashed', display: batch => batch.crashed },
    { key: 'aborted', label: 'Aborted', display: batch => batch.aborted },
    { key: 'score', label: 'Mean arrival score', display: batch => measure(batch.average_score) },
  ]
  return (
    <div className="flight-history-scroll">
      <table>
        <TableHeader columns={columns} sort={sort} onSort={onSort} />
        <tbody>
          {batches.map(batch => <tr key={batch.simulation_id}>
            {columns.map(({ key, display }) => <td key={key}>{display(batch)}</td>)}
          </tr>)}
        </tbody>
      </table>
    </div>
  )
}

export function CrashStatistics({ reasons }: { reasons: CrashReason[] }) {
  const total = reasons.reduce((count, reason) => count + reason.flights, 0)
  return (
    <section>
      <h3>Crash reasons</h3>
      {total === 0 ? <p>No crashes recorded.</p> : (
        <ul className="flight-history-crashes">
          {reasons.map(reason => <li key={reason.reason}>
            <div>{reason.reason} <strong>{reason.flights} ({measure(100 * reason.flights / total, '%', 0)})</strong></div>
            <meter aria-label={reason.reason} min={0} max={total} value={reason.flights} />
          </li>)}
        </ul>
      )}
    </section>
  )
}

export function ModelAnalytics({ models, sort, onSort }: TableOptions & { models: ModelStatistics[] }) {
  const columns: Column<ModelStatistics>[] = [
    { key: 'model', label: 'Model', display: model => modelName(model.model_type) },
    { key: 'flights', label: 'Flights', display: model => model.flights },
    { key: 'arrival_rate', label: 'Arrival rate', display: model => measure(model.arrival_rate, '%') },
    { key: 'crash_rate', label: 'Crash rate', display: model => measure(model.crash_rate, '%') },
    { key: 'aborted', label: 'Aborted', display: model => model.aborted },
    { key: 'energy', label: 'Battery used (pp/mi)', display: model => measure(model.average_battery_per_mile, '', 3) },
    { key: 'route_efficiency', label: 'Route efficiency', display: model => measure(model.average_route_efficiency, '%') },
    { key: 'score', label: 'Mean arrival score', display: model => measure(model.average_score) },
    { key: 'scored_flights', label: 'Scored flights', display: model => model.scored_flights },
  ]
  return (
    <section>
      <h3>Performance by model</h3>
      <p>Efficiency and scores are averaged across arrivals with measurements.</p>
      {models.length === 0 ? <p>No flight outcomes recorded yet.</p> : (
        <div className="flight-history-scroll">
          <table>
            <TableHeader columns={columns} sort={sort} onSort={onSort} />
            <tbody>{models.map(model => (
              <tr key={model.model_type}>
                {columns.map(({ key, display }) => <td key={key}>{display(model)}</td>)}
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
    </section>
  )
}
