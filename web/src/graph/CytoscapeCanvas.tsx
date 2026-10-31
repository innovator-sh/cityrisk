import CytoscapeComponent from 'react-cytoscapejs'
import type cytoscape from 'cytoscape'

interface Props {
  elements: cytoscape.ElementDefinition[]
  stylesheet: cytoscape.StylesheetStyle[]
  height: number
  onNode?: (id: string) => void
  /** Node under the pointer, for the tooltip the parent shows (null when none). */
  onHover?: (id: string | null) => void
}

/**
 * Fixed (non-pannable, non-zoomable) Cytoscape canvas: positions come from layout.ts, so the lane
 * bands drawn behind it stay aligned. At 90 assets the whole city is visible at once; larger
 * profiles need zoom and grouping (not in the demo scope).
 */
export function CytoscapeCanvas({ elements, stylesheet, height, onNode, onHover }: Props) {
  return (
    <CytoscapeComponent
      elements={elements}
      stylesheet={stylesheet}
      layout={{ name: 'preset', fit: false }}
      style={{ width: '100%', height, background: 'transparent' }}
      userPanningEnabled={false}
      userZoomingEnabled={false}
      boxSelectionEnabled={false}
      autoungrabify
      minZoom={1}
      maxZoom={1}
      cy={(cy) => {
        cy.removeAllListeners()
        cy.on('tap', 'node', (e) => onNode?.(e.target.id() as string))
        cy.on('mouseover', 'node', (e) => {
          onHover?.(e.target.id() as string)
          const c = cy.container()
          if (c) c.style.cursor = 'pointer'
        })
        cy.on('mouseout', 'node', () => {
          onHover?.(null)
          const c = cy.container()
          if (c) c.style.cursor = 'default'
        })
      }}
    />
  )
}
