import type { ReactNode } from 'react'
import { GLOSSARY, type TermKey } from '../glossary'

/**
 * A term with its plain-language definition on hover and keyboard focus. The text defaults to the
 * glossary's short form; pass children to use a longer phrase for the same definition.
 */
export function Term({ k, children }: { k: TermKey; children?: ReactNode }) {
  const entry = GLOSSARY[k]
  return (
    <span
      className="term"
      tabIndex={0}
      data-term={k}
      data-tip={entry.text}
      aria-label={`${entry.short}: ${entry.text}`}
    >
      {children ?? entry.short}
    </span>
  )
}
