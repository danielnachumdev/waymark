/**
 * @typedef {{ lat: number, lon: number }} LocationCoords
 */

/**
 * @param {string | null | undefined} contentText
 * @returns {LocationCoords | null}
 */
export function parseLocationArtifact(contentText) {
  const raw = contentText?.trim()
  if (!raw) return null
  try {
    const data = JSON.parse(raw)
    if (!data || typeof data !== 'object') return null
    const lat = data.lat
    const lon = data.lon
    if (typeof lat !== 'number' || typeof lon !== 'number') return null
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null
    if (lat < -90 || lat > 90 || lon < -180 || lon > 180) return null
    return { lat, lon }
  } catch {
    return null
  }
}

/**
 * @param {number} lat
 * @param {number} lon
 */
export function encodeLocationArtifact(lat, lon) {
  return JSON.stringify({ lat, lon })
}

/** @param {LocationCoords} coords */
export function formatCoords({ lat, lon }) {
  return `${lat.toFixed(5)}, ${lon.toFixed(5)}`
}

/**
 * OSM embed with a marker pin (no API key).
 * @param {LocationCoords} coords
 * @param {number} [span]
 */
export function osmEmbedUrl({ lat, lon }, span = 0.01) {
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

/**
 * Google Maps directions; origin omitted so Maps uses the user's current location.
 * @param {LocationCoords} coords
 */
export function googleMapsNavigateUrl({ lat, lon }) {
  const params = new URLSearchParams({
    api: '1',
    destination: `${lat},${lon}`,
    travelmode: 'driving',
  })
  return `https://www.google.com/maps/dir/?${params.toString()}`
}

/**
 * @param {LocationCoords} coords
 * @param {string} [title]
 */
export function appleMapsNavigateUrl({ lat, lon }, title) {
  const params = new URLSearchParams({
    daddr: `${lat},${lon}`,
    dirflg: 'd',
  })
  if (title?.trim()) params.set('q', title.trim())
  return `https://maps.apple.com/?${params.toString()}`
}

/**
 * @param {LocationCoords} coords
 * @param {string} [title]
 */
export function geoUri({ lat, lon }, title) {
  const label = title?.trim() ? `(${encodeURIComponent(title.trim())})` : ''
  return `geo:${lat},${lon}?q=${lat},${lon}${label}`
}

export function prefersAppleMaps() {
  if (typeof navigator === 'undefined') return false
  return /iPhone|iPad|iPod|Macintosh/i.test(navigator.userAgent)
}
