import { useEffect, useState } from 'react'

/** The screens. A hash is enough (no router dependency); `#/` is the city. */
export type Route = 'start' | 'city' | 'priorities' | 'live' | 'model' | 'activity'

const ROUTES: Route[] = ['start', 'priorities', 'live', 'model', 'activity']

const read = (): Route => {
  const h = window.location.hash
  return ROUTES.find((r) => h.startsWith(`#/${r}`)) ?? 'city'
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(read)
  useEffect(() => {
    const onChange = () => setRoute(read())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}
