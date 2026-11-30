export type LocationCoords = {
  lat: number
  lon: number
}

export function parseLocationArtifact(contentText: string | null | undefined): LocationCoords | null {
  const raw = contentText?.trim()
  if (!raw) return null
  try {
    const data = JSON.parse(raw) as unknown
    if (!data || typeof data !== 'object') return null
    const lat = (data as { lat?: unknown }).lat
    const lon = (data as { lon?: unknown }).lon
    if (typeof lat !== 'number' || typeof lon !== 'number') return null
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null
    if (lat < -90 || lat > 90 || lon < -180 || lon > 180) return null
    return { lat, lon }
  } catch {
    return null
  }
}

export function encodeLocationArtifact(lat: number, lon: number): string {
  return JSON.stringify({ lat, lon })
}

export function formatCoords({ lat, lon }: LocationCoords): string {
  return `${lat.toFixed(5)}, ${lon.toFixed(5)}`
}

/** OSM embed with a marker pin (no API key). */
export function osmEmbedUrl({ lat, lon }: LocationCoords, span = 0.01): string {
  const minLon = lon - span
  const minLat = lat - span
  const maxLon = lon + span
  const maxLat = lat + span
  const bbox = `${minLon},${minLat},${maxLon},${maxLat}`
  const params = new URLSearchParams({
    bbox,
    layer: 'mapnik',
    marker: `${lat},${lon}`,
  })
  return `https://www.openstreetmap.org/export/embed.html?${params.toString()}`
}

/** Google Maps directions; origin omitted so Maps uses the user's current location. */
export function googleMapsNavigateUrl({ lat, lon }: LocationCoords): string {
  const params = new URLSearchParams({
    api: '1',
    destination: `${lat},${lon}`,
    travelmode: 'driving',
  })
  return `https://www.google.com/maps/dir/?${params.toString()}`
}

export function appleMapsNavigateUrl({ lat, lon }: LocationCoords, title?: string): string {
  const params = new URLSearchParams({
    daddr: `${lat},${lon}`,
    dirflg: 'd',
  })
  if (title?.trim()) params.set('q', title.trim())
  return `https://maps.apple.com/?${params.toString()}`
}

export function geoUri({ lat, lon }: LocationCoords, title?: string): string {
  const label = title?.trim() ? `(${encodeURIComponent(title.trim())})` : ''
  return `geo:${lat},${lon}?q=${lat},${lon}${label}`
}

export function prefersAppleMaps(): boolean {
  if (typeof navigator === 'undefined') return false
  return /iPhone|iPad|iPod|Macintosh/i.test(navigator.userAgent)
}
