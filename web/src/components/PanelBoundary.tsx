import { Component, type ErrorInfo, type ReactNode } from 'react'

interface Props {
  /** What the section is called in the message, e.g. "plan chart". */
  name: string
  children: ReactNode
}

interface State {
  failed: boolean
}

/**
 * One failing panel must not blank the page (it did twice: defects D-515, D-527). Each section of
 * the dashboard sits in its own boundary; a render error shows a short message and a retry in that
 * section only, and the rest of the page keeps working. The error itself goes to the console.
 */
export class PanelBoundary extends Component<Props, State> {
  state: State = { failed: false }

  static getDerivedStateFromError(): State {
    return { failed: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(`The ${this.props.name} failed to render`, error, info.componentStack)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div
        role="alert"
        className="mb-16 rounded-r2 border border-line2 bg-surface px-5 py-4 text-[14px] text-ink2"
      >
        <p>The {this.props.name} could not be shown. The rest of the page still works.</p>
        <button
          type="button"
          onClick={() => this.setState({ failed: false })}
          className="mt-3 h-9 rounded-r2 border border-line2 px-4 text-ink hover:bg-hover"
        >
          Try again
        </button>
      </div>
    )
  }
}
