import { useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { BatchTable, CrashStatistics, FlightTable, ModelAnalytics } from './FlightHistoryTables'
import type { CrashReason, HistoryBatch, HistoryFlight, ModelStatistics, Sort } from './FlightHistoryTables'
import './FlightHistory.css'

const DASHBOARD_URL = 'http://localhost:8000/api/flight/history/dashboard'

const TABS = [
  ['all', 'All Flights'],
  ['crashes', 'Crash Reports'],
  ['best', 'Best Performers'],
  ['aborted', 'Aborted Flights'],
  ['mass', 'Mass Simulations'],
  ['analytics', 'Analytics'],
] as const

type View = typeof TABS[number][0]
type Weights = { safety: number; energy: number; route: number }

interface DashboardQuery {
  view: View
  sort: Sort
  page: number
  batchId: string | null
}

interface DashboardData {
  flights?: HistoryFlight[]
  batches?: HistoryBatch[]
  models?: ModelStatistics[]
  crash_reasons?: CrashReason[]
  has_more?: boolean
}

const defaultQuery = (view: View = 'all', batchId: string | null = null): DashboardQuery => ({
  view, batchId, page: 1,
  sort: { key: view === 'best' || view === 'analytics' ? 'score' : 'recorded', descending: true },
})

function ScoreSettings({ weights, onChange }: { weights: Weights; onChange: (weights: Weights) => void }) {
  const [error, setError] = useState('')

  function applyWeights(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const safety = Number(form.get('safety'))
    const energy = Number(form.get('energy'))
    const route = Number(form.get('route'))
    if (!(safety > energy && energy > route && route > 0)) {
      setError('Use weights in descending order: safety > energy > route.')
      return
    }
    setError('')
    onChange({ safety, energy, route })
  }

  return (
    <details className="flight-history-score">
      <summary>Scoring weights</summary>
      <p>Only arrivals with measured distance receive a score. Lower peak danger and battery use per mile score higher. Route efficiency is direct distance divided by flown distance, capped at 100%.</p>
      <form onSubmit={applyWeights}>
        <label>Safety <input type="number" name="safety" min="1" max="100" required defaultValue={weights.safety} /></label>
        <label>Energy <input type="number" name="energy" min="1" max="100" required defaultValue={weights.energy} /></label>
        <label>Route <input type="number" name="route" min="1" max="100" required defaultValue={weights.route} /></label>
        <button type="submit">Apply weights</button>
      </form>
      {error && <p role="alert">{error}</p>}
    </details>
  )
}

export function FlightHistory() {
  const dialog = useRef<HTMLDialogElement>(null)
  const tabList = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState<DashboardQuery>(() => defaultQuery())
  const [weights, setWeights] = useState<Weights>({ safety: 60, energy: 25, route: 15 })
  const [data, setData] = useState<DashboardData | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    const params = new URLSearchParams({
      view: query.view, page: String(query.page), sort: query.sort.key,
      descending: String(query.sort.descending), safety: String(weights.safety),
      energy: String(weights.energy), route: String(weights.route),
    })
    if (query.batchId) params.set('simulation_id', query.batchId)

    async function loadDashboard() {
      try {
        const response = await fetch(`${DASHBOARD_URL}?${params}`, { signal: controller.signal })
        if (!response.ok) throw new Error(`Flight history request failed (HTTP ${response.status}).`)
        const result: DashboardData = await response.json()
        if (!controller.signal.aborted) setData(result)
      } catch (cause) {
        if (!controller.signal.aborted) {
          setError(cause instanceof Error ? cause.message : 'Could not load flight history.')
        }
      }
    }
    void loadDashboard()
    return () => controller.abort()
  }, [open, query, weights])

  function updateQuery(next: DashboardQuery) {
    setData(null)
    setError('')
    setQuery(next)
  }

  function sortBy(key: string) {
    const descending = key === query.sort.key
      ? !query.sort.descending
      : !['route', 'model', 'simulation', 'outcome', 'energy', 'danger', 'duration', 'crash_rate'].includes(key)
    updateQuery({ ...query, page: 1, sort: { key, descending } })
  }

  function tabKey(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const nextIndex = {
      ArrowRight: (index + 1) % TABS.length,
      ArrowLeft: (index + TABS.length - 1) % TABS.length,
      Home: 0,
      End: TABS.length - 1,
    }[event.key]
    if (nextIndex === undefined) return
    event.preventDefault()
    updateQuery(defaultQuery(TABS[nextIndex][0]))
    tabList.current?.querySelectorAll('button')[nextIndex]?.focus()
  }

  const openBatch = (id: string) => updateQuery(defaultQuery('mass', id))

  return (
    <>
      <button type="button" aria-haspopup="dialog" onClick={() => {
        updateQuery(defaultQuery())
        dialog.current?.showModal()
        setOpen(true)
      }}>Flight History</button>

      <dialog className="flight-history" ref={dialog} aria-labelledby="flight-history-title"
        onClose={() => setOpen(false)}>
        <header>
          <h2 id="flight-history-title">Flight Performance &amp; Safety</h2>
          <button type="button" onClick={() => dialog.current?.close()}>Close</button>
        </header>
        <div className="flight-history-tabs" role="tablist" aria-label="Flight history views" ref={tabList}>
          {TABS.map(([view, label], index) => (
            <button type="button" role="tab" key={view} id={`flight-history-tab-${view}`}
              aria-selected={query.view === view} aria-controls="flight-history-panel"
              tabIndex={query.view === view ? 0 : -1}
              onKeyDown={event => tabKey(event, index)}
              onClick={() => updateQuery(defaultQuery(view))}>
              {label}
            </button>
          ))}
        </div>
        <section role="tabpanel" id="flight-history-panel" aria-labelledby={`flight-history-tab-${query.view}`} tabIndex={0}>
          {(query.view === 'best' || query.view === 'analytics') &&
            <ScoreSettings weights={weights} onChange={next => {
              setWeights(next)
              updateQuery({ ...query, page: 1 })
            }} />}
          {query.view === 'aborted' &&
            <p>Includes diversions and runs that ended without an arrival or crash. Preflight failures have no flight record.</p>}
          {query.batchId && (
            <p><button type="button" onClick={() => updateQuery(defaultQuery('mass'))}>All mass simulations</button>
              {' '}<code>{query.batchId}</code>
            </p>
          )}
          {error && <p role="alert">{error} <button type="button" onClick={() => updateQuery({ ...query })}>Retry</button></p>}
          {!data && !error && open && <p role="status">Loading flight history…</p>}
          {data?.crash_reasons && (query.view === 'crashes' || query.view === 'analytics') &&
            <CrashStatistics reasons={data.crash_reasons} />}
          {data?.models && <ModelAnalytics models={data.models} sort={query.sort} onSort={sortBy} />}
          {data?.flights && (data.flights.length > 0
            ? <FlightTable flights={data.flights} sort={query.sort} onSort={sortBy} openBatch={openBatch} />
            : <p>No flights in this view.</p>)}
          {data?.batches && (data.batches.length > 0
            ? <BatchTable batches={data.batches} sort={query.sort} onSort={sortBy} openBatch={openBatch} />
            : <p>No mass simulations recorded yet.</p>)}
          {data && (query.page > 1 || data.has_more) &&
            <nav aria-label="Flight history pages">
              <button type="button" disabled={query.page <= 1}
                onClick={() => updateQuery({ ...query, page: query.page - 1 })}>Previous</button>
              <span>Page {query.page}</span>
              <button type="button" disabled={!data.has_more}
                onClick={() => updateQuery({ ...query, page: query.page + 1 })}>Next</button>
            </nav>}
        </section>
      </dialog>
    </>
  )
}
