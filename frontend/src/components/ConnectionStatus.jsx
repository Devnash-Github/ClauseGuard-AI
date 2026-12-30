import { useBackendStatus } from '../hooks/useBackendStatus.js'

const STATES = {
  checking: { label: 'Checking…', dot: 'bg-slate-400' },
  connected: { label: 'Connected', dot: 'bg-emerald-500' },
  disconnected: { label: 'Disconnected', dot: 'bg-red-500' },
}

export default function ConnectionStatus() {
  const status = useBackendStatus()
  const { label, dot } = STATES[status]

  return (
    <div
      role="status"
      data-status={status}
      className="flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700"
    >
      <span className={`size-2 rounded-full ${dot}`} aria-hidden="true" />
      <span>
        <span className="text-slate-500">Backend: </span>
        {label}
      </span>
    </div>
  )
}
