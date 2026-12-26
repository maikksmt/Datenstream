import {
  Map as MapLibreMap,
  type GeoJSONSource,
  type LngLatBoundsLike,
  type StyleSpecification,
  setWorkerUrl,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { FeatureCollection } from '../api/types'
import { markerFor } from '../lib/states'
import { KINDS, drawIcon, iconName } from './symbols'

setWorkerUrl(workerUrl)

export const GERMANY: Bounds = [5.87, 47.27, 15.04, 55.06]
export type Bounds = [number, number, number, number]

const EMPTY = { type: 'FeatureCollection' as const, features: [] }

/** Ausschließlich lokale Geometrie, keine externen Kacheln oder Schriften. */
const STYLE: StyleSpecification = {
  version: 8,
  sources: {
    laender: { type: 'geojson', data: '/geo/laender.json' },
    grenzen: { type: 'geojson', data: '/geo/grenzen.json' },
    stations: { type: 'geojson', data: EMPTY },
    focus: { type: 'geojson', data: EMPTY },
  },
  layers: [
    { id: 'background', type: 'background', paint: { 'background-color': '#0b1218' } },
    { id: 'land', type: 'fill', source: 'laender', paint: { 'fill-color': '#1a2733' } },
    {
      id: 'inner',
      type: 'line',
      source: 'grenzen',
      filter: ['==', ['get', 'kind'], 'inner'],
      paint: { 'line-color': '#34485a', 'line-width': 1 },
    },
    {
      id: 'outer',
      type: 'line',
      source: 'grenzen',
      filter: ['==', ['get', 'kind'], 'outer'],
      paint: { 'line-color': '#5c7488', 'line-width': 1.6 },
    },
    {
      id: 'focus-ring',
      type: 'circle',
      source: 'focus',
      paint: {
        'circle-radius': 17,
        'circle-color': 'rgba(255,255,255,0.08)',
        'circle-stroke-color': '#ffffff',
        'circle-stroke-width': 2.5,
      },
    },
    {
      id: 'stations',
      type: 'symbol',
      source: 'stations',
      layout: {
        'icon-image': ['get', 'icon'],
        'icon-size': ['interpolate', ['linear'], ['zoom'], 4, 0.6, 5.5, 0.8, 8, 1.2],
        'icon-allow-overlap': true,
        'icon-ignore-placement': true,
        'symbol-sort-key': ['get', 'order'],
      },
    },
  ],
}

export interface Hover {
  id: string
  x: number
  y: number
}

interface Props {
  data: FeatureCollection | null
  /** Auf Minuten gerundete Serverzeit: Marker altern auch ohne neue Daten. */
  minute: number
  focus: [number, number] | null
  bounds: Bounds
  interactive: boolean
  /** Freier Rand links, z. B. für die Legende der Streamansicht */
  paddingLeft: number
  pixelRatio: number
  onSelect?: (id: string) => void
  onHover?: (hover: Hover | null) => void
  onState?: (state: MapState) => void
}

export type MapState = 'loading' | 'ready' | 'failed'

const ORDER = { unknown: 0, normal: 1, disturbed: 2, low: 3, high: 4 } as const

export function GermanyMap(props: Props) {
  const { data, minute, focus, bounds, interactive, paddingLeft, pixelRatio } = props
  const { onSelect, onHover, onState } = props
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapLibreMap | null>(null)
  const [ready, setReady] = useState(false)
  const [failed, setFailed] = useState(() => !supportsWebGl2())
  const handlers = useRef({ onSelect, onHover })
  const initialBounds = useRef(bounds)
  useEffect(() => {
    handlers.current = { onSelect, onHover }
  }, [onSelect, onHover])

  const mapState: MapState = failed ? 'failed' : ready ? 'ready' : 'loading'
  useEffect(() => {
    onState?.(mapState)
  }, [mapState, onState])

  useEffect(() => {
    if (!container.current || !supportsWebGl2()) return
    let instance: MapLibreMap
    try {
      instance = new MapLibreMap({
        container: container.current,
        style: STYLE,
        bounds: initialBounds.current as LngLatBoundsLike,
        interactive,
        pixelRatio,
        attributionControl: false, // dauerhaft lesbar in der Fußzeile
        renderWorldCopies: false,
        dragRotate: false,
        pitchWithRotate: false,
        minZoom: 3.5,
        maxZoom: 11,
        fadeDuration: 0,
      })
    } catch {
      queueMicrotask(() => {
        setFailed(true)
      })
      return
    }
    map.current = instance
    instance.touchZoomRotate.disableRotation()
    instance.on('load', () => {
      for (const kind of KINDS) {
        for (const fresh of [true, false]) {
          const image = drawIcon(kind, fresh, pixelRatio)
          if (image) instance.addImage(iconName(kind, fresh), image, { pixelRatio })
        }
      }
      setReady(true)
    })
    instance.on('webglcontextlost', () => {
      setFailed(true)
    })
    instance.on('webglcontextrestored', () => {
      setFailed(false)
    })
    if (interactive) {
      instance.on('click', 'stations', (event) => {
        const id: unknown = event.features?.[0]?.properties['id']
        if (typeof id === 'string') handlers.current.onSelect?.(id)
      })
      instance.on('mousemove', 'stations', (event) => {
        instance.getCanvas().style.cursor = 'pointer'
        const id: unknown = event.features?.[0]?.properties['id']
        if (typeof id === 'string') {
          handlers.current.onHover?.({ id, x: event.point.x, y: event.point.y })
        }
      })
      instance.on('mouseleave', 'stations', () => {
        instance.getCanvas().style.cursor = ''
        handlers.current.onHover?.(null)
      })
    }
    return () => {
      map.current = null
      setReady(false)
      instance.remove()
    }
  }, [interactive, pixelRatio])

  const stations = useMemo(
    () => ({
      type: 'FeatureCollection' as const,
      features: (data?.features ?? []).map((feature) => {
        const marker = markerFor(feature.properties, minute)
        return {
          type: 'Feature' as const,
          geometry: { type: 'Point' as const, coordinates: feature.geometry.coordinates },
          properties: {
            id: feature.id,
            icon: iconName(marker.kind, marker.fresh),
            order: marker.fresh ? ORDER[marker.kind] + 5 : ORDER[marker.kind],
          },
        }
      }),
    }),
    [data, minute],
  )

  useEffect(() => {
    if (ready) map.current?.getSource<GeoJSONSource>('stations')?.setData(stations)
  }, [ready, stations])

  const [longitude, latitude] = focus ?? [null, null]
  useEffect(() => {
    if (!ready) return
    const point =
      longitude === null || latitude === null
        ? EMPTY
        : {
            type: 'Feature' as const,
            geometry: { type: 'Point' as const, coordinates: [longitude, latitude] },
            properties: {},
          }
    map.current?.getSource<GeoJSONSource>('focus')?.setData(point)
  }, [ready, longitude, latitude])

  const [west, south, east, north] = bounds
  useEffect(() => {
    const instance = map.current
    if (!ready || !instance) return
    let moved = false
    const fit = () => {
      if (moved) return
      instance.fitBounds([west, south, east, north], {
        padding: { top: 24, right: 24, bottom: 24, left: paddingLeft },
        animate: false,
      })
    }
    // Neue Fenstergröße: neu einpassen, solange niemand die Karte selbst bewegt hat.
    const onMove = (event: { originalEvent?: unknown }) => {
      if (event.originalEvent) moved = true
    }
    fit()
    instance.on('resize', fit)
    instance.on('movestart', onMove)
    return () => {
      instance.off('resize', fit)
      instance.off('movestart', onMove)
    }
  }, [ready, west, south, east, north, paddingLeft])

  return (
    <>
      <div
        ref={container}
        className="map-canvas"
        data-ready={ready}
        data-stations={stations.features.length}
        role="img"
        aria-label="Karte der Pegelstationen in Deutschland"
        hidden={failed}
      />
      {failed && (
        <div className="map-error" role="status">
          <strong>Karte nicht verfügbar</strong>
          <p>
            Dieser Browser stellt kein WebGL 2 bereit. Kennzahlen, Ranglisten und Verlauf sind davon
            nicht betroffen.
          </p>
        </div>
      )}
    </>
  )
}

let webGl2: boolean | undefined

/** Einmalige Prüfung; der Testkontext wird sofort wieder freigegeben. */
function supportsWebGl2(): boolean {
  if (webGl2 === undefined) {
    const context = document.createElement('canvas').getContext('webgl2')
    webGl2 = context !== null
    context?.getExtension('WEBGL_lose_context')?.loseContext()
  }
  return webGl2
}
