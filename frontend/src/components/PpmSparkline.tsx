const W = 80
const H = 28
const PAD = 2

interface Props {
  values: number[]
}

export function PpmSparkline({ values }: Props) {
  if (values.length <= 1) {
    return (
      <svg width={W} height={H} className="sparkline" aria-hidden="true">
        <line x1={PAD} y1={H / 2} x2={W - PAD} y2={H / 2} stroke="var(--border)" strokeWidth={1.5} />
      </svg>
    )
  }

  const min = Math.min(...values)
  const max = Math.max(...values)
  const range = max - min || 1

  const points = values
    .map((v, i) => {
      const x = PAD + (i / (values.length - 1)) * (W - 2 * PAD)
      const y = H - PAD - ((v - min) / range) * (H - 2 * PAD)
      return `${x.toFixed(1)},${y.toFixed(1)}`
    })
    .join(' ')

  const rising = values[values.length - 1] > values[0]
  const stroke = rising ? 'var(--color-great)' : 'var(--color-terrible)'

  return (
    <svg width={W} height={H} className="sparkline" aria-hidden="true">
      <polyline
        points={points}
        fill="none"
        stroke={stroke}
        strokeWidth={1.5}
        strokeLinejoin="round"
        strokeLinecap="round"
      />
    </svg>
  )
}
