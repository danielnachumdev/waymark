/** Sum segment values, treating negatives as zero. */
export function chartTotal(segments) {
  return segments.reduce((sum, s) => sum + Math.max(0, s.value), 0)
}

/** Round steps (1/2/5 × 10ⁿ) so the axis reads 0 / 50 / 100 rather than the raw peak. */
export function niceCountTicks(maxCount) {
  const peak = Math.max(0, Math.ceil(maxCount))
  if (peak <= 0) return [0, 1]
  const raw = Math.max(peak / 4, 1)
  const exponent = Math.floor(Math.log10(raw))
  const fraction = raw / 10 ** exponent
  const nice = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 5 ? 5 : 10
  const step = Math.max(1, Math.round(nice * 10 ** exponent))
  const top = Math.ceil(peak / step) * step
  const ticks = []
  for (let value = 0; value <= top; value += step) ticks.push(value)
  return ticks
}

/** Compact axis labels once counts reach the thousands. */
export function formatAxisTick(value, locale) {
  return new Intl.NumberFormat(locale, {
    notation: Math.abs(value) >= 1000 ? 'compact' : 'standard',
    maximumFractionDigits: 1,
  }).format(value)
}

/**
 * Parse a UTC day (`YYYY-MM-DD`) or hour bucket (`YYYY-MM-DDTHH:MM`).
 * @param {string} bucket
 * @returns {{ at: Date, hourly: boolean } | null}
 */
export function parseChartBucket(bucket) {
  if (typeof bucket !== 'string' || bucket.length === 0) return null
  const hourly = bucket.includes('T')
  let iso = bucket
  if (hourly) {
    if (/^\d{4}-\d{2}-\d{2}T\d{2}$/.test(bucket)) iso = `${bucket}:00:00Z`
    else if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(bucket)) iso = `${bucket}:00Z`
    else if (!/[zZ]|[+-]\d{2}:\d{2}$/.test(bucket)) iso = `${bucket}Z`
  } else if (/^\d{4}-\d{2}-\d{2}$/.test(bucket)) {
    iso = `${bucket}T00:00:00Z`
  } else {
    return null
  }
  const at = new Date(iso)
  if (Number.isNaN(at.getTime())) return null
  return { at, hourly }
}

/**
 * Short axis label and a fuller hover/tap label for one bucket.
 * @param {string} bucket
 * @param {string} locale
 */
export function chartBucketLabels(bucket, locale) {
  const parsed = parseChartBucket(bucket)
  if (!parsed) return { label: bucket, fullLabel: bucket }
  if (parsed.hourly) {
    return {
      label: parsed.at.toLocaleTimeString(locale, {
        hour: 'numeric',
        minute: '2-digit',
        timeZone: 'UTC',
      }),
      fullLabel: parsed.at.toLocaleString(locale, {
        weekday: 'short',
        month: 'short',
        day: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
        timeZone: 'UTC',
      }),
    }
  }
  return {
    label: parsed.at.toLocaleDateString(locale, {
      month: 'short',
      day: 'numeric',
      timeZone: 'UTC',
    }),
    fullLabel: parsed.at.toLocaleDateString(locale, {
      weekday: 'short',
      month: 'short',
      day: 'numeric',
      timeZone: 'UTC',
    }),
  }
}

/**
 * Indexes to label on the X axis.
 * Every point when the series is short and labels fit; otherwise start / middle / end.
 * @param {number} length
 * @param {number} [plotWidth]
 */
export function axisLabelIndexes(length, plotWidth = Number.POSITIVE_INFINITY) {
  if (length <= 0) return []
  const gap = length <= 1 ? plotWidth : plotWidth / (length - 1)
  if (length <= 8 && gap >= 52) return Array.from({ length }, (_, index) => index)
  const last = length - 1
  if (last === 0) return [0]
  return [0, Math.floor(last / 2), last]
}

/**
 * X-axis text. Hour buckets that span more than one UTC day include the date
 * so the start and end are not the same clock time.
 * @param {string} bucket
 * @param {string} locale
 * @param {boolean} includeDate
 */
export function chartAxisLabel(bucket, locale, includeDate = false) {
  const labels = chartBucketLabels(bucket, locale)
  if (!includeDate) return labels.label
  const parsed = parseChartBucket(bucket)
  if (!parsed?.hourly) return labels.label
  return parsed.at.toLocaleString(locale, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    timeZone: 'UTC',
  })
}

/** Derive exclusive WIP age buckets from cumulative older_than_* counts. */
export function wipAgeBuckets(wip) {
  const old = Math.max(0, wip.open_older_than_30d)
  const mid = Math.max(0, wip.open_older_than_7d - old)
  const fresh = Math.max(0, wip.open - wip.open_older_than_7d)
  return { fresh, mid, old }
}
