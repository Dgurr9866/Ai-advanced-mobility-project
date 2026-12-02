type Props = {
  missions: any[]
  onBack: () => void
}

export function MassSimulationReport({ missions, onBack }: Props) {
  return (
    <div style={{
      position: 'absolute',
      inset: 0,
      backgroundColor: '#0f172a',
      color: '#ffffff',
      padding: 24,
      overflowY: 'auto',
      zIndex: 30
    }}>
      <button onClick={onBack}>Back to Simulation</button>

      <h1>Mass Simulation Report</h1>
      <p>Total Missions: {missions.length}</p>
    </div>
  )
}