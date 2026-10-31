import type cytoscape from 'cytoscape'
import type { Tokens } from './tokens'

/** Shared Cytoscape style: ember only marks risk, everything else is neutral ink. */
export function baseStyle(t: Tokens): cytoscape.StylesheetStyle[] {
  return [
    {
      selector: 'node',
      style: {
        width: 'data(size)',
        height: 'data(size)',
        'background-color': t.ink3,
        'border-width': 0,
        label: '',
        color: t.ink,
        'font-family': 'IBM Plex Sans, system-ui, sans-serif',
        'font-size': 12,
        'font-weight': 500,
        'text-valign': 'bottom',
        'text-margin-y': 6,
        'text-wrap': 'none',
        'min-zoomed-font-size': 0,
        // a backing plate keeps a name readable where lines or dots pass behind it
        'text-background-color': t.surface,
        'text-background-opacity': 0.85,
        'text-background-padding': '2px',
        'text-background-shape': 'roundrectangle',
        'z-index-compare': 'manual',
        'z-index': 2,
      },
    },
    { selector: 'node[?hot]', style: { 'background-color': t.risk } },
    { selector: 'node[?down]', style: { 'background-color': t.risk, 'border-width': 0 } },
    {
      selector: 'node[?service]',
      style: {
        shape: 'round-rectangle',
        'background-color': t.surface,
        'border-width': 1.6,
        'border-color': t.ink2,
      },
    },
    {
      selector: 'node[?service][?label]',
      style: {
        'text-valign': 'center',
        'text-halign': 'right',
        'text-margin-x': 10,
        'text-margin-y': 0,
      },
    },
    {
      selector: 'node[?service][?down]',
      style: { 'background-color': t.risk, 'border-color': t.risk },
    },
    { selector: 'node[?safe]', style: { 'border-style': 'dashed', 'border-color': t.ink3 } },
    { selector: 'node[?label]', style: { label: 'data(label)' } },
    {
      selector: 'node:active, node.hover',
      style: { 'overlay-opacity': 0, 'border-width': 2, 'border-color': t.accent },
    },
    {
      selector: 'edge',
      style: {
        width: 1,
        'line-color': t.line2,
        opacity: 0.1,
        'curve-style': 'haystack',
        'haystack-radius': 0,
      },
    },
    {
      selector: 'edge[?hot]',
      style: {
        width: 2.4,
        'line-color': t.risk,
        opacity: 0.95,
        'curve-style': 'straight',
        'line-cap': 'round',
        'z-index-compare': 'manual',
        'z-index': 1,
      },
    },
    {
      selector: 'edge[?soft]',
      style: { width: 1.2, 'line-color': t.ink3, opacity: 0.55, 'curve-style': 'straight' },
    },
  ]
}
