export type LocationCoords = {
  lat: number
  lon: number
}

export function parseLocationArtifact(
  contentText: string | null | undefined,
): LocationCoords | null

export function encodeLocationArtifact(lat: number, lon: number): string

export function formatCoords(coords: LocationCoords): string

export function osmEmbedUrl(coords: LocationCoords, span?: number): string

export function googleMapsNavigateUrl(coords: LocationCoords): string

export function appleMapsNavigateUrl(coords: LocationCoords, title?: string): string

export function geoUri(coords: LocationCoords, title?: string): string

export function prefersAppleMaps(): boolean
