// frontend/src/FlightReportView.tsx
interface FlightReportViewProps {
  startCity: string
  goalCity: string
  plannedArrivalBattery: number
  weatherSource?: 'live' | 'simulated'
  results: Record<string, any>
  modelStyles: Record<string, { label: string; color: string }>
  onBack: () => void
}

export function FlightReportView({
  startCity,
  goalCity,
  plannedArrivalBattery,
  weatherSource,
  results,
  modelStyles,
  onBack,
}: FlightReportViewProps) {
  const entries = Object.entries(results)
  const popupStormInjected = entries.some(([, data]) => data.popup_storm_injected === true)
  const hasStormMetadata = entries.every(([, data]) => typeof data.popup_storm_injected === 'boolean')

  // Compute task winners among models that didn't crash
  const survivors = entries.filter(([, d]) => d.status !== 'CRASHED')
  const arrivals = entries.filter(([, d]) => d.status === 'ARRIVED')

  const safest = survivors.length
    ? [...survivors].sort((a, b) => a[1].max_danger_encountered - b[1].max_danger_encountered)[0]
    : null

  const mostEfficient = arrivals.length
    ? [...arrivals].sort((a, b) => b[1].battery_percent - a[1].battery_percent)[0]
    : null

  const fastest = arrivals.length
    ? [...arrivals].sort((a, b) => a[1].sim_time_hours - b[1].sim_time_hours)[0]
    : null

  // Extract only the moments where a model changed its decision
  const getKeyDecisions = (telemetryLog: any[] = []) => {
    const events: any[] = []
    let lastDecision = ''
    for (const step of telemetryLog) {
      const decision = [step.requested_action, step.action, step.action_reason].join('|')
      if (step.action && decision !== lastDecision) {
        events.push(step)
        lastDecision = decision
      }
    }
    return events
  }

  // Count executed actions from the recorded simulation steps.
  const getActionCounts = (telemetryLog: any[] = []) => {
    const counts: Record<string, number> = {}
    for (const step of telemetryLog) {
      if (!step.action) continue
      counts[step.action] = (counts[step.action] || 0) + 1
    }
    return counts
  }

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        backgroundColor: '#0f172a',
        color: '#f8fafc',
        zIndex: 100,
        overflowY: 'auto',
        padding: '28px 36px',
        fontFamily: 'system-ui, -apple-system, sans-serif',
      }}
    >
      {/* Header */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          borderBottom: '1px solid #1e293b',
          paddingBottom: '16px',
          marginBottom: '24px',
        }}
      >
        <div>
          <h1 style={{ margin: 0, fontSize: '22px' }}>
            AI Mission Debrief: {startCity} → {goalCity}
          </h1>
          <div style={{ color: '#94a3b8', fontSize: '13px', marginTop: '4px' }}>
            {weatherSource === 'live' ? 'Live forecast' : weatherSource === 'simulated' ? 'Simulated weather' : 'Weather source unavailable'}
            {hasStormMetadata && (popupStormInjected ? ' · Pop-up storm injected' : ' · No pop-up storm')}
          </div>
        </div>

        <button
          onClick={onBack}
          style={{
            backgroundColor: '#2563eb',
            color: '#ffffff',
            border: 'none',
            borderRadius: '6px',
            padding: '10px 16px',
            fontWeight: 700,
            cursor: 'pointer',
            fontSize: '13px',
          }}
        >
          ← Back to Map
        </button>
      </div>

      {/* Best Model for Each Task */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
          gap: '14px',
          marginBottom: '26px',
        }}
      >
        {[
          {
            title: 'Best for Safety (Lowest Peak Danger)',
            winner: safest,
            stat: safest ? `Peak Danger: ${safest[1].max_danger_encountered}` : 'No survivors',
            accent: '#10b981',
          },
          {
            title: 'Most Battery at Destination',
            winner: mostEfficient,
            stat: mostEfficient ? `Remaining: ${mostEfficient[1].battery_percent}%` : 'No arrivals',
            accent: '#a855f7',
          },
          {
            title: 'Best for Speed (Fastest Arrival)',
            winner: fastest,
            stat: fastest ? `Flight Time: ${fastest[1].sim_time_hours} hrs` : 'No arrivals',
            accent: '#06b6d4',
          },
        ].map((card) => {
          const style = card.winner ? modelStyles[card.winner[0]] : null
          return (
            <div
              key={card.title}
              style={{
                backgroundColor: '#1e293b',
                borderRadius: '8px',
                padding: '14px 16px',
                borderTop: `3px solid ${card.accent}`,
              }}
            >
              <div style={{ fontSize: '11px', color: '#94a3b8', textTransform: 'uppercase' }}>
                {card.title}
              </div>
              <div style={{ fontSize: '18px', fontWeight: 700, marginTop: '6px', color: style?.color || '#cbd5e1' }}>
                {style ? style.label : 'N/A'}
              </div>
              <div style={{ fontSize: '13px', color: '#e2e8f0', marginTop: '2px' }}>{card.stat}</div>
            </div>
          )
        })}
      </div>

      {/* Summary Comparison Table */}
      <div style={{ marginBottom: '28px', overflowX: 'auto' }}>
        <h2 style={{ fontSize: '16px', marginBottom: '10px' }}>Performance Summary</h2>
        <table
          style={{
            width: '100%',
            borderCollapse: 'collapse',
            backgroundColor: '#1e293b',
            borderRadius: '8px',
            overflow: 'hidden',
            fontSize: '13px',
          }}
        >
          <thead>
            <tr style={{ backgroundColor: '#334155', textAlign: 'left' }}>
              <th style={{ padding: '10px 12px' }}>Model</th>
              <th style={{ padding: '10px 12px' }}>Outcome</th>
              <th style={{ padding: '10px 12px' }}>Planned Arrival Battery</th>
              <th style={{ padding: '10px 12px' }}>Actual Battery</th>
              <th style={{ padding: '10px 12px' }}>Difference (pp)</th>
              <th style={{ padding: '10px 12px' }}>Peak Danger</th>
              <th style={{ padding: '10px 12px' }}>Flight Time</th>
              <th style={{ padding: '10px 12px' }}>Applied Reroutes</th>
              <th style={{ padding: '10px 12px' }}>Reason</th>
            </tr>
          </thead>
          <tbody>
            {entries.map(([key, data]) => {
              const style = modelStyles[key] || { label: key, color: '#2563eb' }
              const counts = getActionCounts(data.telemetry_log)
              const batteryDelta = (data.battery_percent - plannedArrivalBattery).toFixed(1)
              return (
                <tr key={key} style={{ borderTop: '1px solid #334155' }}>
                  <td style={{ padding: '10px 12px', fontWeight: 700, color: style.color }}>
                    {style.label}
                  </td>
                  <td style={{ padding: '10px 12px', fontWeight: 700 }}>
                    <span
                      style={{
                        color:
                          data.status === 'ARRIVED'
                            ? '#4ade80'
                            : data.status === 'DIVERTED'
                            ? '#facc15'
                            : '#f87171',
                      }}
                    >
                      {data.status}
                    </span>
                  </td>
                  <td style={{ padding: '10px 12px' }}>{plannedArrivalBattery}%</td>
                  <td style={{ padding: '10px 12px' }}>
                    {data.battery_percent}%{data.status === 'DIVERTED' ? ' at diversion' : ''}
                  </td>
                  <td style={{ padding: '10px 12px' }}>
                    {data.status === 'ARRIVED' ? `${Number(batteryDelta) > 0 ? '+' : ''}${batteryDelta}` : '—'}
                  </td>
                  <td style={{ padding: '10px 12px' }}>{data.max_danger_encountered}</td>
                  <td style={{ padding: '10px 12px' }}>{data.sim_time_hours}h</td>
                  <td style={{ padding: '10px 12px' }}>{counts['REROUTE_ASTAR'] || 0}</td>
                  <td style={{ padding: '10px 12px', color: '#cbd5e1' }}>{data.status_reason}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {/* Per-Model Decision Logs */}
      <h2 style={{ fontSize: '16px', marginBottom: '12px' }}>Decision Timeline by Model</h2>
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))',
          gap: '14px',
        }}
      >
        {entries.map(([key, data]) => {
          const style = modelStyles[key] || { label: key, color: '#2563eb' }
          const events = getKeyDecisions(data.telemetry_log)
          const counts = getActionCounts(data.telemetry_log)

          return (
            <div
              key={key}
              style={{
                backgroundColor: '#1e293b',
                borderRadius: '8px',
                padding: '14px 16px',
                borderLeft: `4px solid ${style.color}`,
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '8px' }}>
                <b style={{ fontSize: '15px', color: style.color }}>{style.label}</b>
                <span style={{ fontSize: '12px', color: '#94a3b8' }}>
                  {data.status} ({data.battery_percent}% bat)
                </span>
              </div>

              {/* Action Count Pills */}
              <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', marginBottom: '10px' }}>
                {Object.entries(counts).map(([action, count]) => (
                  <span
                    key={action}
                    style={{
                      fontSize: '11px',
                      backgroundColor: '#0f172a',
                      padding: '2px 7px',
                      borderRadius: '999px',
                      color: '#cbd5e1',
                    }}
                  >
                    {action}: <b>{count}</b>
                  </span>
                ))}
              </div>

              {/* Decision Switches */}
              <div style={{ fontSize: '12px', maxHeight: '170px', overflowY: 'auto' }}>
                {events.map((ev, idx) => (
                  <div
                    key={idx}
                    style={{
                      padding: '4px 0',
                      borderTop: idx > 0 ? '1px solid rgba(255,255,255,0.06)' : 'none',
                      color: '#e2e8f0',
                    }}
                  >
                    <span style={{ color: '#93c5fd' }}>t=+{ev.time_hours}h</span> →{' '}
                    {ev.requested_action && ev.requested_action !== ev.action && (
                      <span>Requested <b>{ev.requested_action}</b> → </span>
                    )}
                    <b>{ev.action}</b>{ev.action_reason ? ` (${ev.action_reason})` : ''}{' '}
                    <span style={{ color: '#94a3b8' }}>
                      (Battery {ev.battery_percent}%, danger {ev.danger ?? '—'}
                      {ev.headwind_mph != null && `, headwind ${ev.headwind_mph} mph`}
                      {ev.rain_inches_per_hour != null && `, rain ${ev.rain_inches_per_hour} in/hr`})
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
