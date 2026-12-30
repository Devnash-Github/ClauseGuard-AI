import { Badge, Loading, Notice, PageHeader } from '../components/ui.jsx'
import { useApi } from '../hooks/useApi.js'
import { getPlaybook } from '../services/api.js'

export default function Playbook() {
  const { data, error } = useApi(getPlaybook)
  return (
    <div className="space-y-8">
      <PageHeader title="Playbook" description="The rules every contract is checked against." />
      {error && <Notice>{error}</Notice>}
      {!data && !error && <Loading />}
      {data && (
        <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
          {data.map((rule) => (
            <li key={rule.rule_id} className="px-5 py-4">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-medium">
                  {rule.rule_id} {rule.rule_name}
                </h2>
                <Badge
                  value={rule.severity}
                  label={`${rule.severity[0].toUpperCase()}${rule.severity.slice(1)} severity`}
                />
                {!rule.active && <Badge value="inactive" label="Inactive" />}
              </div>
              <p className="mt-1 text-sm text-slate-700">{rule.description}</p>
              {rule.condition.approved?.length === 0 && (
                <p className="mt-1 text-sm text-slate-500">
                  No approved jurisdictions are configured, so every governing law clause goes to a reviewer.
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
