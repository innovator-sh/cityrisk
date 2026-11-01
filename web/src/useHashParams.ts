import { useEffect, useState } from 'react'

const read = () => new URLSearchParams(window.location.hash.split('?')[1] ?? '')

/**
 * Query parameters after the route in the hash, for deep links from the Start screen:
 * `#/?simulate=default`, `#/live?source=hai&start=1`, `#/priorities?focus=try`.
 */
export function useHashParams(): URLSearchParams {
  const [params, setParams] = useState(read)
  useEffect(() => {
    const on = () => setParams(read())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return params
}

/** Drop the parameters once acted on, so a reload does not repeat the action. */
export function clearHashParams() {
  const route = window.location.hash.split('?')[0] || '#/'
  window.history.replaceState(
    null,
    '',
    `${window.location.pathname}${window.location.search}${route}`,
  )
}
