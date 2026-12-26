import { useEffect, useState } from 'react'
import type { Bounds } from './GermanyMap'

export interface Region {
  name: string
  bounds: Bounds
}

type Geometry = GeoJSON.Polygon | GeoJSON.MultiPolygon

function boundsOf(geometry: Geometry): Bounds {
  const polygons = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
  const result: Bounds = [180, 90, -180, -90]
  for (const [x = 0, y = 0] of polygons.flat(2)) {
    result[0] = Math.min(result[0], x)
    result[1] = Math.min(result[1], y)
    result[2] = Math.max(result[2], x)
    result[3] = Math.max(result[3], y)
  }
  return result
}

export function toRegions(data: GeoJSON.FeatureCollection<Geometry, { name: string }>): Region[] {
  return data.features
    .map((feature) => ({ name: feature.properties.name, bounds: boundsOf(feature.geometry) }))
    .sort((a, b) => a.name.localeCompare(b.name, 'de'))
}

/** Länderausschnitte aus derselben lokalen Geometrie wie die Karte. */
export function useRegions(enabled: boolean): Region[] {
  const [regions, setRegions] = useState<Region[]>([])
  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    fetch('/geo/laender.json', { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error('Geometrie fehlt')
        return response.json()
      })
      .then((data: GeoJSON.FeatureCollection<Geometry, { name: string }>) => {
        setRegions(toRegions(data))
      })
      .catch(() => {
        // Ohne Auswahl bleibt die Gesamtansicht nutzbar.
      })
    return () => {
      controller.abort()
    }
  }, [enabled])
  return regions
}
