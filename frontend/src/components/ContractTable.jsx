import { Link } from 'react-router-dom'
import { formatDate } from '../services/format.js'
import { Badge } from './ui.jsx'

export default function ContractTable({ contracts }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-slate-200 text-slate-500">
          <tr>
            <th className="px-4 py-3 font-medium">Contract</th>
            <th className="px-4 py-3 font-medium">Status</th>
            <th className="px-4 py-3 text-right font-medium">Violations</th>
            <th className="px-4 py-3 text-right font-medium">Pending</th>
            <th className="px-4 py-3 font-medium">Uploaded</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {contracts.map((c) => (
            <tr key={c.id}>
              <td className="min-w-48 px-4 py-3">
                <Link to={`/contracts/${c.id}`} className="font-medium text-blue-700 wrap-anywhere hover:underline">
                  {c.filename}
                </Link>
              </td>
              <td className="px-4 py-3">
                <Badge value={c.status === 'failed' ? 'analysis_failed' : c.status} />
              </td>
              <td className="px-4 py-3 text-right tabular-nums">{c.status === 'analysed' ? c.violations : '–'}</td>
              <td className="px-4 py-3 text-right tabular-nums">
                {c.status === 'analysed' ? c.pending_reviews : '–'}
              </td>
              <td className="px-4 py-3 whitespace-nowrap text-slate-600">{formatDate(c.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
