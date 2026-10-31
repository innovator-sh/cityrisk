/**
 * The columns of the attack-path diagram. An asset's zone decides its column; the diagram itself
 * is built in pathModel.ts.
 */
import type { Zone } from '../api/types'

/** Attack-path lanes, left to right: where an attacker enters, then deeper towards the field. */
export const LANES: { key: string; label: string; hint: string; zones: Zone[] }[] = [
  {
    key: 'perimeter',
    label: 'Internet-facing',
    hint: 'Reachable from outside',
    zones: ['internet', 'dmz'],
  },
  { key: 'it', label: 'Office IT network', hint: 'Offices and servers', zones: ['corp_it'] },
  {
    key: 'control',
    label: 'Control systems',
    hint: 'Operator screens, servers',
    zones: ['ot_l3', 'ot_l2'],
  },
  { key: 'field', label: 'Field devices', hint: 'Pumps, relays, sensors', zones: ['ot_l1'] },
]

export const laneIndex = (zone: Zone): number =>
  Math.max(
    0,
    LANES.findIndex((l) => l.zones.includes(zone)),
  )
