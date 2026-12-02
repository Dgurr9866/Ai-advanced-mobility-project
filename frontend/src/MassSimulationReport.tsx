type Props = {
  missions: any[]
  onBack: () => void
}

export function MassSimulationReport({ missions, onBack }: Props) {
// Calculate performance statistics for each model.
const modelStyles: Record<string, { label: string; color: string }> = {
  baseline: { label: 'Baseline', color: '#64748b' },
  physics_fallback: { label: 'Physics', color: '#10b981' },
  hybrid_ml: { label: 'Hybrid ML', color: '#2563eb' },
  rl_qlearning: { label: 'RL Q-Learning', color: '#f59e0b' },
  safe_eco: { label: 'Safe + Battery', color: '#a855f7' },
  safe_fast: { label: 'Safe + Speed', color: '#06b6d4' },
  eco_fast: { label: 'Battery + Speed', color: '#ec4899' }
}

const modelKeys = Object.keys(modelStyles)


const statistics = modelKeys.map(model => {
  const results = missions
    .map(mission => mission.models?.[model])
    .filter(Boolean)

  const total = results.length
	// Only compare efficiency for successful flights.
	const successful = results.filter(d => d.status === 'ARRIVED')
  return {
    model,
    total,
		missing: missions.length - total,
    arrived: results.filter(d => d.status === 'ARRIVED').length,
    diverted: results.filter(d => d.status === 'DIVERTED').length,
    crashed: results.filter(d => d.status === 'CRASHED').length,

    avgBattery: successful.length
			? successful.reduce((sum, d) => sum + d.battery_percent, 0) / successful.length
			: null,

    avgDanger: total
      ? results.reduce((sum, d) => sum + d.max_danger_encountered, 0) / total
      : null,

		avgDuration: successful.length
			? successful.reduce((sum, d) => sum + d.sim_time_hours, 0) / successful.length
			: null
  }
})
  return (
    <div style={{
      position: 'fixed',
      inset: 0,
      backgroundColor: '#0f172a',
			fontFamily: 'Arial, sans-serif',
			fontSize: '16px',
      color: '#ffffff',
      padding: 24,
      overflowY: 'auto',
      zIndex: 1000
    }}>
      <button onClick={onBack}>Back to Simulation</button>

      <h1>Mass Simulation Report</h1>
      <p>Total Missions: {missions.length}</p>
			<h2>Model Performance Comparison</h2>

<table style={{
  width: '100%',
  borderCollapse: 'collapse',
  textAlign: 'center'
}}>
  <thead>
    <tr>
      <th>Model</th>
      <th>Arrival Rate</th>
      <th>Arrived</th>
      <th>Diverted</th>
      <th>Crashed</th>
			<th>Missing Results</th>
			<th>Avg Arrival Battery</th>
			<th>Avg Max Danger</th>
			<th>Avg Successful Flight Time</th>
    </tr>
  </thead>

  <tbody>
    {statistics.map(stat => (
      <tr key={stat.model} style={{
        borderBottom: '1px solid #334155',
        height: 50
      }}>
        <td style={{
					color: modelStyles[stat.model].color,
					fontWeight: 700
				}}>
					{modelStyles[stat.model].label}
				</td>
        <td>{stat.total ? `${(stat.arrived / stat.total * 100).toFixed(1)}%` : 'N/A'}</td>
        <td style={{ color: '#22c55e' }}>{stat.arrived}</td>
        <td style={{ color: '#f59e0b' }}>{stat.diverted}</td>
        <td style={{ color: '#ef4444' }}>{stat.crashed}</td>
				<td>{stat.missing}</td>
        <td>{stat.avgBattery !== null ? `${stat.avgBattery.toFixed(1)}%` : 'N/A'}</td>
        <td>{stat.avgDanger?.toFixed(1) ?? 'N/A'}</td>
        <td>{stat.avgDuration !== null ? `${stat.avgDuration.toFixed(2)}h` : 'N/A'}</td>
      </tr>
    ))}
  </tbody>
</table>

{/* Dashboard chart grid */}
<div style={{
  display: 'grid',
  gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
  gap: 20,
  marginTop: 24
}}>

  {/* Danger, battery, and duration charts */}
  {[
    { title: 'Average Maximum Danger', key: 'avgDanger', unit: '', decimals: 1 },
    { title: 'Average Arrival Battery', key: 'avgBattery', unit: '%', decimals: 1 },
    { title: 'Average Successful Flight Time', key: 'avgDuration', unit: 'h', decimals: 2 }
  ].map(chart => {
    const key = chart.key as 'avgDanger' | 'avgBattery' | 'avgDuration'

    const max = key === 'avgBattery'
      ? 100
      : Math.max(1, ...statistics.map(s => s[key] ?? 0))

    return (
      <div key={key} style={{
        backgroundColor: '#1e293b',
        padding: 20,
        borderRadius: 12
      }}>
        <h2 style={{ marginTop: 0, fontSize: 18 }}>
          {chart.title}
        </h2>

        {statistics.map(stat => (
          <div key={stat.model} style={{ marginBottom: 10 }}>
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              marginBottom: 4,
              fontSize: 13
            }}>
              <span>{modelStyles[stat.model].label}</span>
              <span>
                {stat[key] !== null
                  ? `${stat[key].toFixed(chart.decimals)}${chart.unit}`
                  : 'N/A'}
              </span>
            </div>

            <div style={{
              height: 12,
              backgroundColor: '#334155',
              borderRadius: 6,
              overflow: 'hidden'
            }}>
              <div style={{
                height: '100%',
                width: `${(stat[key] ?? 0) / max * 100}%`,
                backgroundColor: modelStyles[stat.model].color
              }} />
            </div>
          </div>
        ))}
      </div>
    )
  })}

  {/* Mission outcomes chart */}
  <div style={{
    backgroundColor: '#1e293b',
    padding: 20,
    borderRadius: 12
  }}>
    <h2 style={{ marginTop: 0, fontSize: 18 }}>
      Mission Outcomes
    </h2>

    <div style={{
      display: 'flex',
      flexWrap: 'wrap',
      gap: 12,
      marginBottom: 12,
      fontSize: 12
    }}>
      <span style={{ color: '#22c55e' }}>■ Arrived</span>
      <span style={{ color: '#f59e0b' }}>■ Diverted</span>
      <span style={{ color: '#ef4444' }}>■ Crashed</span>
      <span style={{ color: '#94a3b8' }}>■ Missing / Other</span>
    </div>

    {statistics.map(stat => (
      <div key={stat.model} style={{ marginBottom: 10 }}>
        <div style={{ marginBottom: 4, fontSize: 13 }}>
          {modelStyles[stat.model].label}
        </div>

        <div style={{
          display: 'flex',
          height: 12,
          backgroundColor: '#334155',
          borderRadius: 6,
          overflow: 'hidden'
        }}>
          {[
            { count: stat.arrived, color: '#22c55e' },
            { count: stat.diverted, color: '#f59e0b' },
            { count: stat.crashed, color: '#ef4444' }
          ].map(outcome => (
            <div
              key={outcome.color}
              style={{
                width: `${missions.length ? outcome.count / missions.length * 100 : 0}%`,
                backgroundColor: outcome.color
              }}
            />
          ))}
        </div>
      </div>
    ))}
  </div>

</div>
    </div>
  )
}