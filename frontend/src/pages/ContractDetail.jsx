import { Check, Download, Loader2, Play } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import FindingCard from '../components/FindingCard.jsx'
import StatCard from '../components/StatCard.jsx'
import { Badge, Button, LegalNotice, Loading, Notice, PageHeader } from '../components/ui.jsx'
import { useApi } from '../hooks/useApi.js'
import { downloadReview, getContract, getFindings, startAnalysis } from '../services/api.js'
import { clauseLocation, formatDate, formatSize } from '../services/format.js'

const STEPS = [
  ['extraction', 'Extract clauses'],
  ['compliance', 'Check against the playbook'],
  ['risk', 'Assess risk and confidence'],
  ['redline', 'Draft redlines'],
  ['validation', 'Validate redlines'],
]
const POLL_MS = 1500

const GROUPS = [
  ['Violations', (f) => f.status === 'non_compliant'],
  ['Review required', (f) => f.status === 'indeterminate'],
  ['Compliant', (f) => f.status === 'compliant'],
  ['Observations outside the playbook', (f) => f.kind === 'observation'],
]

function Progress({ step }) {
  const current = STEPS.findIndex(([key]) => key === step)
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5" role="status">
      <h2 className="font-semibold">Analysing</h2>
      <p className="mt-1 text-sm text-slate-500">
        This often takes under a minute. It can take longer if the AI provider limits requests.
      </p>
      <ol className="mt-4 space-y-2.5 text-sm">
        {STEPS.map(([key, label], index) => (
          <li key={key} className={`flex items-center gap-2.5 ${index > current ? 'text-slate-400' : ''}`}>
            {index < current ? (
              <Check className="size-4 text-emerald-600" aria-hidden="true" />
            ) : index === current ? (
              <Loader2 className="size-4 animate-spin text-blue-600" aria-hidden="true" />
            ) : (
              <span className="size-4" />
            )}
            {label}
          </li>
        ))}
      </ol>
    </div>
  )
}

function Findings({ findings, onChange }) {
  return GROUPS.map(([title, matches]) => {
    const items = findings.filter((f) => (f.kind === 'observation') === title.startsWith('Obs') && matches(f))
    if (!items.length) return null
    return (
      <section key={title}>
        <h2 className="mb-3 font-semibold">
          {title} <span className="font-normal text-slate-500">({items.length})</span>
        </h2>
        <div className="space-y-3">
          {items.map((f) => (
            <FindingCard key={f.id} finding={f} onChange={onChange} />
          ))}
        </div>
      </section>
    )
  })
}

function Clauses({ clauses, findings }) {
  return (
    <section>
      <h2 className="mb-3 font-semibold">
        All clauses <span className="font-normal text-slate-500">({clauses.length})</span>
      </h2>
      <div className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
        {clauses.map((c) => {
          const statuses = findings
            .filter((f) => f.clause.id === c.id && f.kind === 'playbook' && f.status !== 'not_applicable')
            .map((f) => f.status)
          return (
            <details key={c.id} className="px-4 py-3 text-sm sm:px-5">
              <summary className="cursor-pointer">
                <span className="mr-2 font-medium">
                  {c.clause_ref} {c.heading}
                </span>
                <span className="mr-2 text-slate-500">{clauseLocation(c)}</span>
                {statuses.length ? (
                  [...new Set(statuses)].map((s) => <Badge key={s} value={s} />)
                ) : (
                  <span className="text-slate-500">No playbook findings</span>
                )}
              </summary>
              <p className="mt-3 whitespace-pre-line text-slate-700">{c.text}</p>
            </details>
          )
        })}
      </div>
    </section>
  )
}

export default function ContractDetail() {
  const { id } = useParams()
  const load = useCallback(async () => {
    const contract = await getContract(id)
    return { contract, findings: contract.status === 'analysed' ? await getFindings(id) : [] }
  }, [id])
  const { data, error, reload, setData } = useApi(load)
  const [actionError, setActionError] = useState(null)
  const [busy, setBusy] = useState(null)

  const analysing = data?.contract.status === 'analysing'
  useEffect(() => {
    if (!analysing) return
    const timer = setTimeout(reload, POLL_MS)
    return () => clearTimeout(timer)
  }, [analysing, data, error, reload])

  if (!data) return error ? <Notice>{error}</Notice> : <Loading />
  const { contract, findings } = data
  const { summary } = contract

  async function run(name, action) {
    setBusy(name)
    setActionError(null)
    try {
      await action()
    } catch (e) {
      setActionError(e.message)
    } finally {
      setBusy(null)
    }
  }

  const analyse = () =>
    run('analyse', async () => {
      const started = await startAnalysis(id)
      setData({ contract: { ...contract, ...started }, findings: [] })
    })

  function updateFinding(updated) {
    setData((d) => ({ ...d, findings: d.findings.map((f) => (f.id === updated.id ? updated : f)) }))
    reload() // refresh the summary counts
  }

  return (
    <div className="space-y-8">
      <PageHeader
        title={contract.filename}
        description={
          <span className="text-sm">
            {formatSize(contract.size_bytes)}
            {contract.page_count ? `, ${contract.page_count} pages` : ''}, uploaded {formatDate(contract.created_at)}
            {contract.analysed_at && contract.status === 'analysed' && `, analysed ${formatDate(contract.analysed_at)}`}
          </span>
        }
      >
        {['uploaded', 'failed'].includes(contract.status) && (
          <Button variant="primary" icon={Play} busy={busy === 'analyse'} onClick={analyse}>
            Analyse contract
          </Button>
        )}
        {contract.status === 'analysed' && (
          <Button icon={Download} busy={busy === 'export'} onClick={() => run('export', () => downloadReview(id))}>
            Export DOCX
          </Button>
        )}
      </PageHeader>

      {(actionError || error) && <Notice>{actionError || error}</Notice>}
      {contract.status === 'failed' && <Notice>{contract.error}</Notice>}
      {analysing && <Progress step={contract.current_step} />}

      {contract.status === 'analysed' && (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
            <StatCard label="Clauses" value={summary.clauses} />
            <StatCard label="Violations" value={summary.violations} />
            <StatCard label="Review required" value={summary.review_required} />
            <StatCard label="Compliant" value={summary.compliant} />
            <StatCard label="Decided" value={`${summary.decided}/${summary.decided + summary.pending_reviews}`} />
          </div>
          <LegalNotice />
          {contract.warnings.length > 0 && (
            <Notice tone="amber">
              <ul className="space-y-1">
                {contract.warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            </Notice>
          )}
          <Findings findings={findings} onChange={updateFinding} />
          <Clauses clauses={contract.clauses} findings={findings} />
        </>
      )}
    </div>
  )
}
