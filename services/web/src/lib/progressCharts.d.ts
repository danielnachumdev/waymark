export type ChartSegment = {
  key: string
  label: string
  value: number
  color: string
}

export function chartTotal(segments: ChartSegment[]): number

export function wipAgeBuckets(wip: {
  open: number
  open_older_than_7d: number
  open_older_than_30d: number
}): { fresh: number; mid: number; old: number }

export function niceCountTicks(maxCount: number): number[]

export function formatAxisTick(value: number, locale: string): string

export function parseChartBucket(bucket: string): { at: Date; hourly: boolean } | null

export function chartBucketLabels(
  bucket: string,
  locale: string,
): { label: string; fullLabel: string }

export function axisLabelIndexes(length: number, plotWidth?: number): number[]

export function chartAxisLabel(bucket: string, locale: string, includeDate?: boolean): string
