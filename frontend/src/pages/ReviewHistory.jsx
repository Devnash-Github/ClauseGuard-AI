import { Link } from 'react-router-dom'
import { Badge, Empty, Loading, Notice, PageHeader } from '../components/ui.jsx'
import { useApi } from '../hooks/useApi.js'
import { getReviewHistory } from '../services/api.js'
import { formatDate } from '../services/format.js'

export default function ReviewHistory() {
  const { data, error } = useApi(getReviewHistory)
  return (
    <div className="space-y-8">
      <PageHeader title="Review History" description="Every decision reviewers have recorded, newest first." />
      {error && <Notice>{error}</Notice>}
      {!data && !error && <Loading />}
      {data?.length === 0 && <Empty title="No decisions yet">Decisions on findings will appear here.</Empty>}
      {data?.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-slate-500">
              <tr>
                {['Time', 'Contract', 'Clause and rule', 'Decision', 'Reviewer', 'Reason'].map((h) => (
                  <th key={h} className="px-4 py-3 font-medium">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 align-top">
              {data.map((d) => (
                <tr key={d.id}>
                  <td className="px-4 py-3 whitespace-nowrap text-slate-600">{formatDate(d.created_at)}</td>
                  <td className="min-w-40 px-4 py-3">
                    <Link to={`/contracts/${d.contract_id}`} className="text-blue-700 wrap-anywhere hover:underline">
                      {d.contract_filename}
                    </Link>
                  </td>
                  <td className="min-w-40 px-4 py-3">
                    {d.clause_ref} {d.clause_heading}
                    <span className="block text-slate-500">{d.rule_name}</span>
                  </td>
                  <td className="px-4 py-3">
                    <Badge value={d.decision} />
                  </td>
                  <td className="px-4 py-3">{d.reviewer}</td>
                  <td className="min-w-40 px-4 py-3 text-slate-700">{d.reason ?? '–'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
