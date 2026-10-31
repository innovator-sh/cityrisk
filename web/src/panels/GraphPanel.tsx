import { useState } from 'react'
import { AttackPathView } from '../graph/AttackPathView'
import { ImpactView } from '../graph/ImpactView'
import { MapView } from '../graph/MapView'

type View = 'path' | 'impact' | 'map'

const TABS: { id: View; label: string }[] = [
  { id: 'path', label: 'Attack path' },
  { id: 'impact', label: 'Service impact' },
  { id: 'map', label: 'Map' },
]

/** Three views of the same city: network lanes, dependency cascade, and geography (P6-4). */
export function GraphPanel() {
  const [view, setView] = useState<View>('path')
  return (
    <div className="mt-6 overflow-hidden rounded-r3 border border-line bg-surface">
      <div className="flex items-center justify-between border-b border-line px-4">
        <div role="tablist" aria-label="Graph views" className="flex gap-6">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={view === t.id}
              onClick={() => setView(t.id)}
              className={`relative h-[46px] text-[14px] ${
                view === t.id ? 'font-medium text-ink' : 'text-ink3 hover:text-ink'
              }`}
            >
              {t.label}
              {view === t.id ? (
                <span className="absolute inset-x-0 -bottom-px h-0.5 bg-accent" />
              ) : null}
            </button>
          ))}
        </div>
        <span className="text-[13px] text-ink3">Select any point for details</span>
      </div>
      {view === 'path' ? <AttackPathView /> : null}
      {view === 'impact' ? <ImpactView /> : null}
      {view === 'map' ? <MapView /> : null}
    </div>
  )
}
