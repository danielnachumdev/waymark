import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import {
  axisLabelIndexes,
  chartAxisLabel,
  chartBucketLabels,
  chartTotal,
  formatAxisTick,
  niceCountTicks,
  wipAgeBuckets,
} from './progressCharts.mjs'

describe('chartTotal', () => {
  it('sums non-negative values', () => {
    assert.equal(
      chartTotal([
        { key: 'a', label: 'A', value: 2, color: 'x' },
        { key: 'b', label: 'B', value: 3, color: 'y' },
      ]),
      5,
    )
  })

  it('clamps negatives to zero', () => {
    assert.equal(chartTotal([{ key: 'a', label: 'A', value: -4, color: 'x' }]), 0)
  })
})

describe('niceCountTicks', () => {
  it('uses round steps for a mid-range peak', () => {
    assert.deepEqual(niceCountTicks(87), [0, 50, 100])
  })

  it('keeps small counts on integer steps', () => {
    assert.deepEqual(niceCountTicks(4), [0, 1, 2, 3, 4])
  })

  it('still draws a baseline when the peak is zero', () => {
    assert.deepEqual(niceCountTicks(0), [0, 1])
  })
})

describe('formatAxisTick', () => {
  it('compacts thousands', () => {
    assert.match(formatAxisTick(1500, 'en'), /1\.5K|1500/)
  })
})

describe('chartBucketLabels', () => {
  it('labels a UTC day', () => {
    const labels = chartBucketLabels('2026-03-28', 'en')
    assert.match(labels.label, /Mar/)
    assert.match(labels.fullLabel, /28/)
  })

  it('labels an hour bucket with a clock time', () => {
    const labels = chartBucketLabels('2026-03-28T14:00', 'en')
    assert.match(labels.label, /2:00|14:00/)
    assert.match(labels.fullLabel, /28/)
  })
})

describe('axisLabelIndexes', () => {
  it('labels every point in a short window', () => {
    assert.deepEqual(axisLabelIndexes(7), [0, 1, 2, 3, 4, 5, 6])
  })

  it('labels the start, middle, and end of a long window', () => {
    assert.deepEqual(axisLabelIndexes(30), [0, 14, 29])
  })

  it('drops interior labels when a short window is too narrow', () => {
    assert.deepEqual(axisLabelIndexes(7, 280), [0, 3, 6])
  })
})

describe('chartAxisLabel', () => {
  it('adds the date when an hour window crosses midnight', () => {
    assert.match(chartAxisLabel('2026-03-28T14:00', 'en', true), /Mar/)
    assert.equal(chartAxisLabel('2026-03-28T14:00', 'en', false), chartBucketLabels('2026-03-28T14:00', 'en').label)
  })
})

describe('wipAgeBuckets', () => {
  it('splits cumulative older_than counts into exclusive buckets', () => {
    assert.deepEqual(
      wipAgeBuckets({ open: 10, open_older_than_7d: 6, open_older_than_30d: 2 }),
      { fresh: 4, mid: 4, old: 2 },
    )
  })
})
