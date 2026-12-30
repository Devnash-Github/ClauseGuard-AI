import { Check, Pencil, TriangleAlert, X } from 'lucide-react'
import { useId, useState } from 'react'
import { saveDecision } from '../services/api.js'
import { formatDate } from '../services/format.js'
import { getReviewer } from '../services/reviewer.js'
import { Badge, Button, Notice } from './ui.jsx'

const CHECK_LABELS = {
  rule_check: 'Passes the automated rule check',
  no_new_numbers: 'Adds no new figures',
  text_changed: 'Changes the original text',
  satisfies_rule: 'Satisfies the rule',
  addresses_violation: 'Fixes the violation',
  no_unsupported_obligations: 'Adds no unsupported obligations',
  preserves_other_terms: 'Keeps unrelated terms',
  grounded: 'Grounded in the clause and rule',
}

function Validation({ redline }) {
  if (!redline.validations.length) return null
  const latest = redline.validations.at(-1)
  return (
    <div className="space-y-2 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <Badge value={latest.status} />
        <span className="text-slate-500">
          {latest.source === 'reviewer' ? 'Reviewer wording' : 'AI proposal'}
          {redline.retry_count > 0 && latest.source === 'ai' && ', redrafted once after failing validation'}
        </span>
      </div>
      <p className="text-slate-700">{latest.feedback}</p>
      <details>
        <summary className="cursor-pointer text-blue-700">Checks</summary>
        <ul className="mt-2 grid gap-1 sm:grid-cols-2">
          {Object.entries(CHECK_LABELS).map(([name, label]) => {
            const result = latest.checks[name]
            return (
              <li key={name} className="flex gap-2 text-slate-700">
                <span className="w-16 shrink-0 font-medium">
                  {result === true ? 'Pass' : result === false ? 'Fail' : 'Not run'}
                </span>
                {label}
              </li>
            )
          })}
        </ul>
      </details>
    </div>
  )
}

function Redline({ redline }) {
  const box = 'rounded-md border p-3 text-sm whitespace-pre-line'
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <h4 className="mb-1.5 text-sm font-medium">Original text</h4>
          <p className={`${box} border-red-200 bg-red-50`}>{redline.original_text}</p>
        </div>
        <div>
          <h4 className="mb-1.5 text-sm font-medium">Proposed replacement</h4>
          <p className={`${box} border-emerald-200 bg-emerald-50`}>{redline.proposed_text}</p>
        </div>
      </div>
      {redline.reviewer_text && (
        <div>
          <h4 className="mb-1.5 text-sm font-medium">Reviewer’s wording (used in the export)</h4>
          <p className={`${box} border-blue-200 bg-blue-50`}>{redline.reviewer_text}</p>
        </div>
      )}
      <p className="text-sm text-slate-700">{redline.explanation}</p>
      {[
        ['Assumptions', redline.assumptions],
        ['Notes for legal review', redline.legal_notes],
      ].map(
        ([title, items]) =>
          items.length > 0 && (
            <div key={title} className="text-sm">
              <h4 className="font-medium">{title}</h4>
              <ul className="mt-1 list-disc pl-5 text-slate-700">
                {items.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          ),
      )}
      <Validation redline={redline} />
    </div>
  )
}

export default function ReviewPanel({ finding, onChange }) {
  const { redline } = finding
  const id = useId()
  const [reason, setReason] = useState('')
  const [draft, setDraft] = useState(null) // text being edited, or null
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)

  async function decide(decision) {
    setBusy(decision)
    setError(null)
    try {
      const updated = await saveDecision(finding, {
        decision,
        reviewer: getReviewer(),
        reason: reason.trim() || null,
        modified_text: decision === 'modify' ? draft : null,
      })
      setReason('')
      setDraft(null)
      onChange(updated)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(null)
    }
  }

  const action = (decision, label, icon, props = {}) => (
    <Button
      icon={icon}
      busy={busy === decision}
      disabled={busy !== null}
      onClick={() => decide(decision)}
      {...props}
    >
      {label}
    </Button>
  )

  return (
    <div className="space-y-5 border-t border-slate-200 pt-5">
      {redline ? (
        <Redline redline={redline} />
      ) : (
        <Notice tone="amber">No redline was generated. {finding.risk.rationale}</Notice>
      )}

      <div className="space-y-3">
        <h4 className="text-sm font-medium">Your decision</h4>
        {draft !== null && (
          <div>
            <label htmlFor={`${id}-text`} className="mb-1.5 block text-sm text-slate-600">
              Replacement wording
            </label>
            <textarea
              id={`${id}-text`}
              rows={5}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white p-3 text-sm"
            />
          </div>
        )}
        <div>
          <label htmlFor={`${id}-reason`} className="mb-1.5 block text-sm text-slate-600">
            Reason{' '}
            {!redline || redline.validations.findLast((v) => v.source === 'ai')?.status !== 'passed'
              ? '(required to accept)'
              : '(optional)'}
          </label>
          <input
            id={`${id}-reason`}
            value={reason}
            maxLength={2000}
            onChange={(e) => setReason(e.target.value)}
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
          />
        </div>
        {error && <Notice>{error}</Notice>}
        <div className="flex flex-wrap gap-2">
          {draft !== null ? (
            <>
              {action('modify', busy === 'modify' ? 'Validating and saving…' : 'Save changes', Check, {
                variant: 'primary',
                disabled: busy !== null || !draft.trim(),
              })}
              <Button disabled={busy !== null} onClick={() => setDraft(null)}>
                Cancel
              </Button>
            </>
          ) : (
            <>
              {action('accept', redline ? 'Accept' : 'Accept clause as written', Check, { variant: 'primary' })}
              {redline && action('reject', 'Reject', X)}
              {redline && (
                <Button
                  icon={Pencil}
                  disabled={busy !== null}
                  onClick={() => setDraft(redline.reviewer_text ?? redline.proposed_text)}
                >
                  Modify
                </Button>
              )}
              {action('escalate', 'Escalate', TriangleAlert)}
            </>
          )}
        </div>
      </div>

      {finding.decisions.length > 0 && (
        <div className="text-sm">
          <h4 className="font-medium">Decision history</h4>
          <ul className="mt-2 space-y-1.5">
            {finding.decisions.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center gap-2 text-slate-600">
                <Badge value={d.decision} />
                {d.reviewer}, {formatDate(d.created_at)}
                {d.reason && <span className="text-slate-700">“{d.reason}”</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
