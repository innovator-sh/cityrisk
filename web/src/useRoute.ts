import { useEffect, useState } from 'react'

export type Route = 'overview' | 'activity'

const read = (): Route => (window.location.hash.startsWith('#/activity') ? 'activity' : 'overview')

/** Two screens, so a hash is enough (no router dependency). Section anchors use `#section-id`. */
export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(read)
  useEffect(() => {
    const onChange = () => setRoute(read())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}
