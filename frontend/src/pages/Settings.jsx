import { useState } from 'react'
import { Button, Loading, Notice, PageHeader } from '../components/ui.jsx'
import { useApi } from '../hooks/useApi.js'
import { getSystem } from '../services/api.js'
import { getReviewer, setReviewer } from '../services/reviewer.js'

export default function Settings() {
  const { data, error } = useApi(getSystem)
  const [name, setName] = useState(getReviewer)
  const [saved, setSaved] = useState(false)

  return (
    <div className="space-y-8">
      <PageHeader title="Settings" />
      <form
        className="max-w-xl"
        onSubmit={(e) => {
          e.preventDefault()
          setReviewer(name)
          setSaved(true)
        }}
      >
        <label htmlFor="reviewer" className="font-semibold">
          Reviewer name
        </label>
        <p className="mt-1 mb-3 text-sm text-slate-600">
          Recorded with your decisions. It is saved in this browser and is not a verified identity.
        </p>
        <div className="flex gap-2">
          <input
            id="reviewer"
            value={name}
            maxLength={100}
            onChange={(e) => {
              setName(e.target.value)
              setSaved(false)
            }}
            className="min-w-0 flex-1 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
          />
          <Button type="submit" disabled={!name.trim()}>
            {saved ? 'Saved' : 'Save'}
          </Button>
        </div>
      </form>

      <section className="max-w-xl">
        <h2 className="mb-3 font-semibold">System</h2>
        {error && <Notice>{error}</Notice>}
        {!data && !error && <Loading />}
        {data && (
          <>
            {!data.llm_configured && (
              <div className="mb-3">
                <Notice>GROQ_API_KEY is not set. Add it to the root .env file and restart the backend.</Notice>
              </div>
            )}
            <dl className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white text-sm">
              {[
                ['Groq API key', data.llm_configured ? 'Configured' : 'Missing'],
                ['Analysis and drafting model', data.llm_model],
                ['Validation model', data.validation_model],
                ['Embedding model', data.embedding_model],
                ['Upload limit', `${data.max_upload_mb} MB`],
              ].map(([label, value]) => (
                <div key={label} className="flex flex-wrap justify-between gap-x-4 px-4 py-3">
                  <dt className="text-slate-600">{label}</dt>
                  <dd className="font-medium wrap-anywhere">{value}</dd>
                </div>
              ))}
            </dl>
          </>
        )}
      </section>
    </div>
  )
}
