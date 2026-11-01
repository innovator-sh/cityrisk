import { useCallback, useEffect, useMemo, useState } from 'react'
import { useCascade, usePaths } from '../api/hooks'
import type { CascadeOut, PathOut } from '../api/types'

export type SimPhase = 'idle' | 'loading' | 'breakin' | 'outage' | 'done'

const HOP_MS = 1300 // one hop of the break-in
const STEP_MS = 85 // one 15-minute step of the outage (24 h in about 8 s)
const PAUSE_MS = 900 // breath between the two acts

export interface AttackSim {
  target: string | null
  phase: SimPhase
  playing: boolean
  /** Top path from outside (null when none reaches the asset). */
  path: PathOut | null
  cascade: CascadeOut | null
  /** Drawn path segments, internet -> first hop counted as one. */
  revealed: number
  /** Cascade step index on screen. */
  step: number
  error: boolean
  start: (assetId: string) => void
  toggle: () => void
  scrub: (step: number) => void
  replay: () => void
  reset: () => void
}

/**
 * The attack simulation as a small state machine over two engine results: the most likely path
 * in (GET /paths) animates hop by hop, then the 24 h cascade from the target (GET /cascade) plays
 * step by step. The browser only sequences what the engine computed; it computes nothing.
 */
export function useAttackSim(): AttackSim {
  const [target, setTarget] = useState<string | null>(null)
  const [phase, setPhase] = useState<SimPhase>('idle')
  const [playing, setPlaying] = useState(false)
  const [revealed, setRevealed] = useState(0)
  const [step, setStep] = useState(0)
  const paths = usePaths(target)
  const cascade = useCascade(target)
  const path = paths.data?.paths[0] ?? null
  const hops = path?.hops.length ?? 0
  const steps = cascade.data?.steps.length ?? 0

  // Both results in: start the break-in (or go straight to the outage when nothing reaches it).
  useEffect(() => {
    if (phase !== 'loading' || !paths.data || !cascade.data) return
    setPhase(paths.data.paths.length ? 'breakin' : 'outage')
  }, [phase, paths.data, cascade.data])

  useEffect(() => {
    if (!playing) return
    if (phase === 'breakin') {
      if (revealed < hops) {
        const t = setTimeout(() => setRevealed((r) => r + 1), revealed === 0 ? 350 : HOP_MS)
        return () => clearTimeout(t)
      }
      const t = setTimeout(() => setPhase('outage'), PAUSE_MS + 500)
      return () => clearTimeout(t)
    }
    if (phase === 'outage') {
      if (step < steps - 1) {
        const t = setTimeout(() => setStep((s) => s + 1), step === 0 ? PAUSE_MS : STEP_MS)
        return () => clearTimeout(t)
      }
      setPhase('done')
      setPlaying(false)
    }
    return undefined
  }, [playing, phase, revealed, hops, step, steps])

  const start = useCallback((id: string) => {
    setTarget(id)
    setRevealed(0)
    setStep(0)
    setPlaying(true)
    setPhase('loading')
  }, [])

  const toggle = useCallback(() => {
    if (phase === 'done') {
      setStep(0)
      setPhase('outage')
      setPlaying(true)
      return
    }
    setPlaying((p) => !p)
  }, [phase])

  const scrub = useCallback(
    (s: number) => {
      setPlaying(false)
      setRevealed(hops)
      setStep(s)
      setPhase(s >= steps - 1 ? 'done' : 'outage')
    },
    [hops, steps],
  )

  const replay = useCallback(() => {
    if (!target) return
    setRevealed(0)
    setStep(0)
    setPlaying(true)
    setPhase(paths.data?.paths.length ? 'breakin' : 'outage')
  }, [target, paths.data])

  const reset = useCallback(() => {
    setTarget(null)
    setPhase('idle')
    setPlaying(false)
    setRevealed(0)
    setStep(0)
  }, [])

  return useMemo(
    () => ({
      target,
      phase,
      playing,
      path,
      cascade: cascade.data ?? null,
      revealed,
      step,
      error: paths.isError || cascade.isError,
      start,
      toggle,
      scrub,
      replay,
      reset,
    }),
    [
      target,
      phase,
      playing,
      path,
      cascade.data,
      revealed,
      step,
      paths.isError,
      cascade.isError,
      start,
      toggle,
      scrub,
      replay,
      reset,
    ],
  )
}
