import type { MarkerKind } from '../lib/states'
import { BASE_SIZE, COLORS, PATHS } from '../maps/symbols'

interface Props {
  kind: MarkerKind
  fresh?: boolean
}

export function Marker({ kind, fresh = true }: Props) {
  const color = COLORS[kind]
  const outline = kind === 'disturbed' || !fresh
  return (
    <svg className="marker" viewBox={`0 0 ${String(BASE_SIZE)} ${String(BASE_SIZE)}`} aria-hidden>
      <path
        d={PATHS[kind]}
        fill={outline ? 'none' : color}
        stroke={outline ? color : 'none'}
        strokeWidth={kind === 'disturbed' ? 3 : 1.8}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
