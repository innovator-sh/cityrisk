import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { PanelBoundary } from './PanelBoundary'

let broken = true

function Flaky() {
  if (broken) throw new Error('boom')
  return <p>recovered</p>
}

describe('PanelBoundary', () => {
  beforeEach(() => {
    broken = true
    vi.spyOn(console, 'error').mockImplementation(() => undefined)
  })
  afterEach(() => vi.restoreAllMocks())

  it('keeps the other panels when one throws, and says which section failed', () => {
    render(
      <>
        <PanelBoundary name="plan chart">
          <Flaky />
        </PanelBoundary>
        <p>a healthy panel</p>
      </>,
    )
    expect(screen.getByText('a healthy panel')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('The plan chart could not be shown')
    expect(console.error).toHaveBeenCalled()
  })

  it('renders the panel again when Try again is pressed', () => {
    render(
      <PanelBoundary name="threat panel">
        <Flaky />
      </PanelBoundary>,
    )
    broken = false
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(screen.getByText('recovered')).toBeInTheDocument()
  })
})
