import type { Signal } from '../types/api'

interface Props {
  signal: Signal | null
}

export function SignalBadge({ signal }: Props) {
  if (!signal) return null

  const cls =
    signal === 'Hold' ? 'badge badge--hold'
    : signal === 'Sell Warning' ? 'badge badge--sell'
    : signal === 'Watch' ? 'badge badge--watch'
    : 'badge badge--neutral'

  return <span className={cls}>{signal}</span>
}
