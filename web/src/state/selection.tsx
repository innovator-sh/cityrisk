import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'

export type SheetTab =
  'overview' | 'vulns' | 'paths' | 'cascade' | 'why' | 'fixes' | 'compliance' | 'explain'

interface Ctx {
  assetId: string | null
  tab: SheetTab
  open: (assetId: string, tab?: SheetTab) => void
  close: () => void
  setTab: (tab: SheetTab) => void
}

const SelectionContext = createContext<Ctx | null>(null)

/** Which asset the detail sheet shows. Any map point, graph node or table row calls `open`. */
export function SelectionProvider({ children }: { children: ReactNode }) {
  const [assetId, setAssetId] = useState<string | null>(null)
  const [tab, setTab] = useState<SheetTab>('overview')
  const open = useCallback((id: string, t: SheetTab = 'overview') => {
    setAssetId(id)
    setTab(t)
  }, [])
  const close = useCallback(() => setAssetId(null), [])
  const value = useMemo(() => ({ assetId, tab, open, close, setTab }), [assetId, tab, open, close])
  return <SelectionContext.Provider value={value}>{children}</SelectionContext.Provider>
}

export function useSelection(): Ctx {
  const ctx = useContext(SelectionContext)
  if (!ctx) throw new Error('useSelection must be used inside <SelectionProvider>')
  return ctx
}
