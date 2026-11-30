import { useTranslation } from 'react-i18next'
import { Icon } from '../../components/Icon'
import {
  appleMapsNavigateUrl,
  formatCoords,
  geoUri,
  googleMapsNavigateUrl,
  osmEmbedUrl,
  parseLocationArtifact,
  prefersAppleMaps,
  type LocationCoords,
} from '../../lib/locationArtifact'
import { ArtifactEnlargeButton } from './ArtifactFullView'
import './ArtifactLocationPreview.css'

type Props = {
  title: string
  contentText: string | null
  variant?: 'row' | 'hover' | 'full'
  onEnlarge?: () => void
}

function NavigateActions({ coords, title }: { coords: LocationCoords; title: string }) {
  const { t } = useTranslation('artifacts')
  const google = googleMapsNavigateUrl(coords)
  const apple = appleMapsNavigateUrl(coords, title)
  const geo = geoUri(coords, title)
  const appleFirst = prefersAppleMaps()

  return (
    <div className="location-nav-actions">
      <a
        className="btn primary small"
        href={appleFirst ? apple : google}
        target="_blank"
        rel="noopener noreferrer"
      >
        <Icon name="external" size={14} />
        {t('navigate')}
      </a>
      <a
        className="btn ghost small"
        href={appleFirst ? google : apple}
        target="_blank"
        rel="noopener noreferrer"
      >
        {appleFirst ? t('navigateGoogle') : t('navigateApple')}
      </a>
      <a className="btn ghost small" href={geo}>
        {t('navigateGeo')}
      </a>
    </div>
  )
}

export function ArtifactLocationPreview({
  title,
  contentText,
  variant = 'row',
  onEnlarge,
}: Props) {
  const { t } = useTranslation('artifacts')
  const coords = parseLocationArtifact(contentText)
  if (!coords) {
    return <p className="muted small">{t('locationInvalid')}</p>
  }

  const mapSrc = osmEmbedUrl(coords, variant === 'hover' ? 0.008 : 0.012)
  const frameClass =
    variant === 'full'
      ? 'location-map-frame location-map-frame-full'
      : variant === 'hover'
        ? 'location-map-frame location-map-frame-hover'
        : 'location-map-frame'

  return (
    <div className={`location-preview location-preview-${variant}`}>
      <div className={frameClass}>
        {onEnlarge && <ArtifactEnlargeButton title={title} onClick={onEnlarge} />}
        <iframe
          className="location-map-iframe"
          title={t('locationMapTitle', { title })}
          src={mapSrc}
          loading="lazy"
          referrerPolicy="no-referrer-when-downgrade"
        />
      </div>
      <div className="location-preview-meta">
        <p className="muted small location-coords mono">{formatCoords(coords)}</p>
        {variant !== 'hover' && <NavigateActions coords={coords} title={title} />}
      </div>
    </div>
  )
}
