import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  appleMapsNavigateUrl,
  encodeLocationArtifact,
  formatCoords,
  geoUri,
  googleMapsNavigateUrl,
  osmEmbedUrl,
  parseLocationArtifact,
} from './locationArtifact.mjs'

describe('locationArtifact', () => {
  it('parses and encodes lat/lon JSON', () => {
    const encoded = encodeLocationArtifact(32.0853, 34.7818)
    assert.equal(encoded, '{"lat":32.0853,"lon":34.7818}')
    assert.deepEqual(parseLocationArtifact(encoded), { lat: 32.0853, lon: 34.7818 })
  })

  it('rejects invalid payloads', () => {
    assert.equal(parseLocationArtifact(null), null)
    assert.equal(parseLocationArtifact('{"lat":91,"lon":0}'), null)
    assert.equal(parseLocationArtifact('not-json'), null)
  })

  it('builds map and navigation URLs', () => {
    const coords = { lat: 32.0853, lon: 34.7818 }
    assert.match(osmEmbedUrl(coords), /openstreetmap\.org\/export\/embed\.html/)
    assert.match(osmEmbedUrl(coords), /marker=32\.0853%2C34\.7818/)
    assert.equal(
      googleMapsNavigateUrl(coords),
      'https://www.google.com/maps/dir/?api=1&destination=32.0853%2C34.7818&travelmode=driving',
    )
    assert.match(appleMapsNavigateUrl(coords, 'Gate'), /maps\.apple\.com/)
    assert.match(geoUri(coords, 'Gate'), /^geo:32\.0853,34\.7818/)
    assert.equal(formatCoords(coords), '32.08530, 34.78180')
  })
})
