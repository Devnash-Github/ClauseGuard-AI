import { AlertTriangle, Clock, FileCheck, FileText, Upload } from 'lucide-react'
import { Link } from 'react-router-dom'
import ContractTable from '../components/ContractTable.jsx'
import StatCard from '../components/StatCard.jsx'
import { Empty, Loading, Notice, PageHeader } from '../components/ui.jsx'
import { useApi } from '../hooks/useApi.js'
import { getDashboard } from '../services/api.js'

export default function Dashboard() {
  const { data, error } = useApi(getDashboard)

  return (
    <div className="space-y-8">
      <PageHeader
        title="Welcome to ClauseGuard AI"
        description="Review vendor contracts against your legal and procurement playbook, assess risk, and prepare redlines for human approval."
      >
        <Link
          to="/contracts"
          className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-blue-700"
        >
          <Upload className="size-4" aria-hidden="true" />
          Upload contract
        </Link>
      </PageHeader>

      {error && <Notice>{error}</Notice>}
      {!data && !error && <Loading />}
      {data && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard label="Total contracts" value={data.total_contracts} icon={FileText} />
            <StatCard label="Contracts analysed" value={data.analysed_contracts} icon={FileCheck} />
            <StatCard label="Pending reviews" value={data.pending_reviews} icon={Clock} />
            <StatCard label="High-risk findings" value={data.high_risk_findings} icon={AlertTriangle} />
          </div>
          <section>
            <h2 className="mb-4 font-semibold">Recent contracts</h2>
            {data.recent_contracts.length ? (
              <ContractTable contracts={data.recent_contracts} />
            ) : (
              <Empty title="No contracts yet">Upload a vendor contract to start.</Empty>
            )}
          </section>
        </>
      )}
    </div>
  )
}
