import { useCallback } from 'react'
import { useAssets, usePlan } from './api/hooks'
import type { Task } from './roles'
import { useSelection } from './state/selection'

/**
 * Runs a role shortcut: a deep link to a screen, or an asset drawer whose asset is chosen from the
 * data (the riskiest asset, the riskiest power control system, the plan's first refused patch), so
 * the shortcut fits every scenario.
 */
export function useRunTask(): (task: Task) => void {
  const assets = useAssets({ sort: 'gateway_value' })
  const plan = usePlan(40)
  const { open } = useSelection()
  return useCallback(
    (task: Task) => {
      if (task.href) {
        window.location.hash = task.href.slice(1)
        return
      }
      if (!task.drawer) return
      const rows = assets.data ?? []
      const refused = plan.data?.ot_refusals[0]?.action.target.split(':')[0]
      const id =
        task.drawer.pick === 'top'
          ? rows[0]?.asset_id
          : task.drawer.pick === 'topPower'
            ? rows.find((a) => a.sector === 'power' && a.zone.startsWith('ot_'))?.asset_id
            : (refused ?? rows.find((a) => a.zone === 'ot_l1')?.asset_id)
      if (id) open(id, task.drawer.tab)
    },
    [assets.data, plan.data, open],
  )
}
