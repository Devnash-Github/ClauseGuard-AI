import { FileText, Play, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { startAnalysis, uploadContract } from '../services/api.js'
import { formatSize } from '../services/format.js'
import { Button, Notice } from './ui.jsx'

const MAX_MB = 10

export default function UploadPanel({ onUploaded }) {
  const input = useRef(null)
  const navigate = useNavigate()
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(null) // 'uploading' | 'starting'
  const [error, setError] = useState(null)
  const [contract, setContract] = useState(null)

  async function upload(file) {
    if (!file || busy) return
    setError(null)
    setContract(null)
    if (!/\.(pdf|docx)$/i.test(file.name)) return setError('Choose a PDF or DOCX file.')
    if (file.size > MAX_MB * 1024 * 1024) return setError(`The file is larger than ${MAX_MB} MB.`)
    setBusy('uploading')
    try {
      setContract(await uploadContract(file))
      onUploaded?.()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(null)
    }
  }

  async function analyse() {
    setError(null)
    setBusy('starting')
    try {
      await startAnalysis(contract.id)
      navigate(`/contracts/${contract.id}`)
    } catch (e) {
      setError(e.message)
      setBusy(null)
    }
  }

  return (
    <section aria-label="Upload a contract" className="space-y-3">
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          upload(e.dataTransfer.files[0])
        }}
        className={`rounded-lg border-2 border-dashed px-6 py-10 text-center ${
          dragging ? 'border-blue-500 bg-blue-50' : 'border-slate-300 bg-white'
        }`}
      >
        <p className="font-medium text-slate-700">Drop a contract here</p>
        <p className="mt-1 mb-4 text-sm text-slate-500">PDF or DOCX with selectable text, up to {MAX_MB} MB</p>
        <Button icon={Upload} busy={busy === 'uploading'} onClick={() => input.current.click()}>
          {busy === 'uploading' ? 'Uploading and reading…' : 'Choose file'}
        </Button>
        <input
          ref={input}
          type="file"
          accept=".pdf,.docx"
          className="hidden"
          aria-label="Contract file"
          onChange={(e) => {
            upload(e.target.files[0])
            e.target.value = ''
          }}
        />
      </div>
      {error && <Notice>{error}</Notice>}
      {contract && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-4">
          <FileText className="size-5 text-blue-600" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <Link to={`/contracts/${contract.id}`} className="font-medium wrap-anywhere hover:underline">
              {contract.filename}
            </Link>
            <p className="text-sm text-slate-500">
              Uploaded, {formatSize(contract.size_bytes)}
              {contract.page_count ? `, ${contract.page_count} pages` : ''}
            </p>
          </div>
          <Button variant="primary" icon={Play} busy={busy === 'starting'} onClick={analyse}>
            Analyse contract
          </Button>
        </div>
      )}
    </section>
  )
}
