import type { MarkerKind } from '../lib/states'

/** Farbe und Form tragen dieselbe Aussage; Alter wird als leere Kontur gezeigt. */
export const COLORS: Record<MarkerKind, string> = {
  low: '#e76624',
  normal: '#00a888',
  high: '#338ced',
  unknown: '#9fb0bf',
  disturbed: '#fbb315',
}

const SURFACE = '#0b1218'
export const BASE_SIZE = 20

export const KINDS: readonly MarkerKind[] = ['low', 'normal', 'high', 'unknown', 'disturbed']
export const iconName = (kind: MarkerKind, fresh: boolean) => `${kind}-${fresh ? 'fresh' : 'stale'}`

/** SVG-Pfad im 20er-Raster, gemeinsam für Karte und Legende. */
export const PATHS: Record<MarkerKind, string> = {
  low: 'M3 5H17L10 17Z',
  normal: 'M10 4.5A5.5 5.5 0 1 1 10 15.5A5.5 5.5 0 1 1 10 4.5Z',
  high: 'M10 3L17 15H3Z',
  unknown: 'M10 6A4 4 0 1 1 10 14A4 4 0 1 1 10 6Z',
  disturbed: 'M5 5L15 15M15 5L5 15',
}

export function drawIcon(kind: MarkerKind, fresh: boolean, ratio: number): ImageData | null {
  const size = Math.round(BASE_SIZE * ratio)
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = size
  const context = canvas.getContext('2d')
  if (!context) return null
  context.scale(size / BASE_SIZE, size / BASE_SIZE)
  context.lineJoin = context.lineCap = 'round'
  const path = new Path2D(PATHS[kind])
  const color = COLORS[kind]
  if (kind === 'disturbed') {
    context.strokeStyle = SURFACE
    context.lineWidth = 6
    context.stroke(path)
    context.strokeStyle = color
    context.lineWidth = 3
    context.stroke(path)
  } else {
    context.strokeStyle = SURFACE
    context.lineWidth = 4
    context.stroke(path)
    context.fillStyle = fresh ? color : SURFACE
    context.fill(path)
    if (!fresh) {
      context.strokeStyle = color
      context.lineWidth = 1.6
      context.stroke(path)
    }
  }
  return context.getImageData(0, 0, size, size)
}
