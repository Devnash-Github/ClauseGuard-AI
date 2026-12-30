import ContractTable from '../components/ContractTable.jsx'
import UploadPanel from '../components/UploadPanel.jsx'
import { Empty, Loading, Notice, PageHeader } from '../components/ui.jsx'
import { useApi } from '../hooks/useApi.js'
import { getContracts } from '../services/api.js'

export default function Contracts() {
  const { data, error, reload } = useApi(getContracts)

  return (
    <div className="space-y-8">
      <PageHeader title="Contracts" description="Upload a vendor contract and check it against the playbook." />
      <UploadPanel onUploaded={reload} />
      <section>
        <h2 className="mb-4 font-semibold">All contracts</h2>
        {error && <Notice>{error}</Notice>}
        {!data && !error && <Loading />}
        {data && (data.length ? <ContractTable contracts={data} /> : <Empty title="No contracts yet" />)}
      </section>
    </div>
  )
}
