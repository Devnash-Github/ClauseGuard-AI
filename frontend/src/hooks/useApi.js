import { useCallback, useEffect, useState } from 'react'

/** Loads data on mount. `load` must be stable: a module function or wrapped in useCallback. */
export function useApi(load) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let active = true
    load().then(
      (result) => {
        if (!active) return
        setData(result)
        setError(null)
      },
      (reason) => active && setError(reason.message),
    )
    return () => {
      active = false
    }
  }, [load, version])

  const reload = useCallback(() => setVersion((v) => v + 1), [])
  return { data, error, reload, setData }
}
