import { AlertCircle, Loader2 } from 'lucide-react'

const TONES = {
  red: 'border-red-200 bg-red-50 text-red-800',
  amber: 'border-amber-200 bg-amber-50 text-amber-900',
  green: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  blue: 'border-blue-200 bg-blue-50 text-blue-800',
  slate: 'border-slate-200 bg-slate-50 text-slate-700',
}

const BADGES = {
  // Compliance
  compliant: ['green', 'Compliant'],
  non_compliant: ['red', 'Violation'],
  indeterminate: ['amber', 'Review required'],
  not_applicable: ['slate', 'Not applicable'],
  observation: ['slate', 'Outside playbook'],
  // Review
  not_required: ['slate', 'No decision needed'],
  pending_approval: ['blue', 'Pending approval'],
  needs_human_review: ['amber', 'Needs human review'],
  accepted: ['green', 'Accepted'],
  rejected: ['slate', 'Rejected'],
  modified: ['green', 'Modified'],
  escalated: ['amber', 'Escalated'],
  // Decisions
  accept: ['green', 'Accept'],
  reject: ['slate', 'Reject'],
  modify: ['green', 'Modify'],
  escalate: ['amber', 'Escalate'],
  // Validation
  passed: ['green', 'Validation passed'],
  failed: ['red', 'Validation failed'],
  inconclusive: ['amber', 'Validation inconclusive'],
  // Contracts
  uploaded: ['slate', 'Not analysed'],
  analysing: ['blue', 'Analysing'],
  analysed: ['green', 'Analysed'],
  analysis_failed: ['red', 'Analysis failed'],
  // Severity
  critical: ['red', 'Critical'],
  high: ['red', 'High'],
  medium: ['amber', 'Medium'],
  low: ['slate', 'Low'],
}

export function Badge({ value, label }) {
  const [tone, text] = BADGES[value] ?? ['slate', value]
  return (
    <span
      className={`inline-flex items-center rounded border px-1.5 py-0.5 text-xs font-medium whitespace-nowrap ${TONES[tone]}`}
    >
      {label ?? text}
    </span>
  )
}

export function Button({ variant = 'secondary', icon: Icon, busy = false, children, className = '', ...props }) {
  const variants = {
    primary: 'bg-blue-600 text-white hover:bg-blue-700',
    secondary: 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50',
  }
  return (
    <button
      type="button"
      {...props}
      disabled={props.disabled || busy}
      className={`inline-flex items-center justify-center gap-2 rounded-md px-3.5 py-2 text-sm font-medium disabled:cursor-not-allowed disabled:opacity-60 ${variants[variant]} ${className}`}
    >
      {busy ? (
        <Loader2 className="size-4 animate-spin" aria-hidden="true" />
      ) : (
        Icon && <Icon className="size-4" aria-hidden="true" />
      )}
      {children}
    </button>
  )
}

export function Notice({ tone = 'red', children }) {
  return (
    <div
      role={tone === 'red' ? 'alert' : undefined}
      className={`flex gap-2.5 rounded-md border px-4 py-3 text-sm ${TONES[tone]}`}
    >
      <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0">{children}</div>
    </div>
  )
}

export function Loading() {
  return (
    <p role="status" className="flex items-center gap-2 text-sm text-slate-500">
      <Loader2 className="size-4 animate-spin" aria-hidden="true" /> Loading…
    </p>
  )
}

export function Empty({ title, children }) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
      <p className="font-medium text-slate-700">{title}</p>
      {children && <div className="mt-1 text-sm text-slate-500">{children}</div>}
    </div>
  )
}

export function PageHeader({ title, description, children }) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold wrap-anywhere">{title}</h1>
        {description && <div className="mt-2 max-w-2xl text-slate-600">{description}</div>}
      </div>
      {children && <div className="flex shrink-0 flex-wrap gap-2">{children}</div>}
    </div>
  )
}

export function LegalNotice() {
  return (
    <p className="text-sm text-slate-500">
      AI-generated findings and wording are negotiation suggestions, not legal advice. Legal counsel must
      review them before use.
    </p>
  )
}
