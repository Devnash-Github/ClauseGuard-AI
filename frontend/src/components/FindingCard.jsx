import { ChevronDown } from 'lucide-react'
import { useState } from 'react'
import { clauseLocation } from '../services/format.js'
import ReviewPanel from './ReviewPanel.jsx'
import { Badge } from './ui.jsx'

const METHODS = {
  deterministic: 'Automated check',
  llm: 'AI assessment',
  'deterministic+llm': 'Automated check and AI assessment',
}
const FACTORS = {
  extraction_quality: 'Extraction',
  retrieval_relevance: 'Retrieval',
  evidence_quality: 'Evidence',
  rule_match: 'Rule match',
  validation: 'Validation',
}

function ClauseText({ text, evidence }) {
  const start = evidence ? text.indexOf(evidence) : -1
  if (start < 0) return text
  return (
    <>
      {text.slice(0, start)}
      <mark className="bg-amber-100 text-inherit">{evidence}</mark>
      {text.slice(start + evidence.length)}
    </>
  )
}

export default function FindingCard({ finding, defaultOpen = false, onChange }) {
  const [open, setOpen] = useState(defaultOpen)
  const { clause, rule, risk, redline } = finding
  const isObservation = finding.kind === 'observation'
  const isIssue = ['non_compliant', 'indeterminate'].includes(finding.status)
  const retrieval = finding.retrieval

  return (
    <article className="rounded-lg border border-slate-200 bg-white">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex w-full items-start gap-3 p-4 text-left sm:px-5"
      >
        <span className="min-w-0 flex-1">
          <span className="block font-medium">
            {clause.clause_ref} {clause.heading}
            {rule && <span className="font-normal text-slate-500"> · {rule.rule_name}</span>}
          </span>
          <span className="mt-2 flex flex-wrap gap-1.5">
            <Badge value={isObservation ? 'observation' : finding.status} />
            {isIssue && <Badge value={risk.severity} label={`${cap(risk.severity)} severity`} />}
            {isIssue && <Badge value="confidence" label={`${cap(risk.confidence_level)} confidence`} />}
            {finding.review_status !== 'not_required' && <Badge value={finding.review_status} />}
          </span>
        </span>
        <ChevronDown
          className={`mt-0.5 size-5 shrink-0 text-slate-400 ${open ? 'rotate-180' : ''}`}
          aria-hidden="true"
        />
      </button>

      {open && (
        <div className="space-y-5 px-4 pb-5 sm:px-5">
          <p className="text-sm text-slate-700">{finding.explanation}</p>
          {finding.missing_information && (
            <p className="text-sm text-slate-700">
              <span className="font-medium">Missing information: </span>
              {finding.missing_information}
            </p>
          )}
          <div className="grid gap-5 md:grid-cols-[3fr_2fr]">
            <div>
              <h4 className="mb-1.5 text-sm font-medium">
                Clause text <span className="font-normal text-slate-500">{clauseLocation(clause)}</span>
              </h4>
              <p className="max-h-72 overflow-y-auto rounded-md border border-slate-200 bg-slate-50 p-3 text-sm whitespace-pre-line">
                <ClauseText text={clause.text} evidence={finding.evidence} />
              </p>
              <p className="mt-1.5 text-xs text-slate-500">
                {finding.evidence ? 'Highlighted text is the evidence.' : 'No evidence was found in this clause.'}
              </p>
            </div>
            <dl className="space-y-3 text-sm">
              {rule && (
                <div>
                  <dt className="font-medium">Playbook rule {rule.rule_id}</dt>
                  <dd className="text-slate-700">{rule.description}</dd>
                </div>
              )}
              <div>
                <dt className="font-medium">Assessed by</dt>
                <dd className="text-slate-700">{METHODS[finding.method]}</dd>
              </div>
              {retrieval && (
                <div>
                  <dt className="font-medium">Rule retrieved by</dt>
                  <dd className="text-slate-700">
                    {[retrieval.structured && 'category lookup', retrieval.semantic && 'vector search']
                      .filter(Boolean)
                      .join(' and ')}{' '}
                    (similarity {retrieval.similarity.toFixed(2)})
                  </dd>
                </div>
              )}
              {isIssue && (
                <div>
                  <dt className="font-medium">
                    Confidence score {risk.confidence_score.toFixed(2)}{' '}
                    <span className="font-normal text-slate-500">(heuristic, not a probability)</span>
                  </dt>
                  <dd className="text-slate-700">
                    {Object.entries(risk.factors)
                      .map(([name, value]) => `${FACTORS[name]} ${value.toFixed(2)}`)
                      .join(', ')}
                  </dd>
                </div>
              )}
              {redline && (
                <div>
                  <dt className="font-medium">Routing</dt>
                  <dd className="text-slate-700">{risk.rationale}</dd>
                </div>
              )}
            </dl>
          </div>
          {finding.review_status !== 'not_required' && <ReviewPanel finding={finding} onChange={onChange} />}
        </div>
      )}
    </article>
  )
}

const cap = (word) => word[0].toUpperCase() + word.slice(1)
