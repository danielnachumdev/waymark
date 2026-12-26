import { useEffect, useId, useMemo, useRef, useState, type PointerEvent } from 'react'
import { useTranslation } from 'react-i18next'
import type { DayCount } from '../../api'
import {
  axisLabelIndexes,
  chartAxisLabel,
  chartBucketLabels,
  formatAxisTick,
  niceCountTicks,
  parseChartBucket,
} from '../../lib/progressCharts'
import './charts.css'

const CHART_HEIGHT = 148
const PAD_TOP = 10
const PAD_RIGHT = 8
const PAD_BOTTOM = 24
const MAX_DOTS = 31

type Row = DayCount & {
  label: string
  fullLabel: string
}

function nearestIndex(clientX: number, left: number, width: number, count: number, padLeft: number) {
  if (count <= 1) return 0
  const plotWidth = Math.max(1, width - padLeft - PAD_RIGHT)
  const x = clientX - left - padLeft
  const step = plotWidth / (count - 1)
  return Math.max(0, Math.min(count - 1, Math.round(x / step)))
}

/** Daily or hourly area chart with a magnitude axis and a hover/tap tooltip. */
export function Sparkline({
  points,
  emptyLabel,
  accent = 'var(--accent)',
}: {
  points: DayCount[]
  emptyLabel: string
  accent?: string
}) {
  const { i18n } = useTranslation()
  const locale = i18n.language
  const gradId = useId().replace(/:/g, '')
  const total = points.reduce((sum, point) => sum + point.count, 0)
  const plotRef = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(320)
  const [active, setActive] = useState<number | null>(null)

  useEffect(() => {
    const node = plotRef.current
    if (!node) return
    const update = () => {
      const next = node.clientWidth
      if (next > 0) setWidth(next)
    }
    update()
    const observer = new ResizeObserver(update)
    observer.observe(node)
    return () => observer.disconnect()
  }, [total])

  const rows = useMemo<Row[]>(
    () =>
      points.map((point) => ({
        ...point,
        ...chartBucketLabels(point.day, locale),
      })),
    [points, locale],
  )

  const ticks = niceCountTicks(Math.max(0, ...rows.map((row) => row.count)))
  const yTop = ticks[ticks.length - 1] ?? 1
  const yLabels = ticks.map((tick) => formatAxisTick(tick, locale))
  const padLeft = Math.max(28, 8 + Math.max(1, ...yLabels.map((label) => label.length)) * 7)

  const geometry = (() => {
    if (rows.length === 0) return null
    const plotWidth = Math.max(1, width - padLeft - PAD_RIGHT)
    const plotHeight = Math.max(1, CHART_HEIGHT - PAD_TOP - PAD_BOTTOM)
    const step = rows.length <= 1 ? 0 : plotWidth / (rows.length - 1)
    const baseline = PAD_TOP + plotHeight
    const coords = rows.map((row, index) => {
      const x = padLeft + (rows.length <= 1 ? plotWidth / 2 : index * step)
      const y = PAD_TOP + (1 - row.count / yTop) * plotHeight
      return { x, y, ...row }
    })
    const line = coords
      .map((coord, index) => `${index === 0 ? 'M' : 'L'}${coord.x.toFixed(1)} ${coord.y.toFixed(1)}`)
      .join(' ')
    const area = `${line} L${coords[coords.length - 1].x.toFixed(1)} ${baseline.toFixed(1)} L${coords[0].x.toFixed(1)} ${baseline.toFixed(1)} Z`
    const labelIndexes = new Set(axisLabelIndexes(rows.length, plotWidth))
    const first = parseChartBucket(rows[0].day)
    const last = parseChartBucket(rows[rows.length - 1].day)
    const hourSpan =
      Boolean(first?.hourly && last?.hourly) &&
      first?.at.toISOString().slice(0, 10) !== last?.at.toISOString().slice(0, 10)
    return { coords, line, area, baseline, plotHeight, labelIndexes, hourSpan }
  })()

  if (!geometry || total <= 0) {
    return <p className="progress-graph-empty">{emptyLabel}</p>
  }

  const activeRow = active == null ? null : geometry.coords[active]
  const showDots = rows.length <= MAX_DOTS
  const rtl = locale.startsWith('he')
  const countFormat = new Intl.NumberFormat(locale)

  function onPointer(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    setActive(nearestIndex(event.clientX, box.left, box.width, rows.length, padLeft))
  }

  return (
    <div className="sparkline-chart" dir="ltr" ref={plotRef}>
      <svg
        className="sparkline"
        width={width}
        height={CHART_HEIGHT}
        viewBox={`0 0 ${width} ${CHART_HEIGHT}`}
        role="img"
        aria-label={rows.map((row) => `${row.fullLabel}: ${row.count}`).join(', ')}
        onPointerMove={onPointer}
        onPointerDown={onPointer}
        onPointerLeave={() => setActive(null)}
      >
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={accent} stopOpacity="0.35" />
            <stop offset="100%" stopColor={accent} stopOpacity="0.02" />
          </linearGradient>
        </defs>
        {ticks.map((tick, index) => {
          const y = PAD_TOP + (1 - tick / yTop) * geometry.plotHeight
          return (
            <g key={tick}>
              <line
                className="sparkline-grid"
                x1={padLeft}
                x2={width - PAD_RIGHT}
                y1={y}
                y2={y}
              />
              <text
                className="sparkline-axis"
                x={padLeft - 6}
                y={y}
                textAnchor="end"
                dominantBaseline="middle"
              >
                {yLabels[index]}
              </text>
            </g>
          )
        })}
        <line
          className="sparkline-axis-line"
          x1={padLeft}
          x2={width - PAD_RIGHT}
          y1={geometry.baseline}
          y2={geometry.baseline}
        />
        <path d={geometry.area} fill={`url(#${gradId})`} />
        <path
          d={geometry.line}
          fill="none"
          stroke={accent}
          strokeWidth="2.25"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {geometry.coords.map((coord, index) =>
          showDots && coord.count > 0 ? (
            <circle
              key={coord.day}
              className="sparkline-point"
              cx={coord.x}
              cy={coord.y}
              r={active === index ? 4.5 : 3}
              fill={accent}
              stroke="var(--surface)"
              strokeWidth="1.5"
            />
          ) : null,
        )}
        {geometry.coords.map((coord, index) =>
          geometry.labelIndexes.has(index) ? (
            <text
              key={`${coord.day}-label`}
              className="sparkline-axis"
              x={coord.x}
              y={CHART_HEIGHT - 6}
              textAnchor={index === 0 ? 'start' : index === rows.length - 1 ? 'end' : 'middle'}
            >
              {chartAxisLabel(coord.day, locale, geometry.hourSpan)}
            </text>
          ) : null,
        )}
        {activeRow ? (
          <line
            className="sparkline-cursor"
            x1={activeRow.x}
            x2={activeRow.x}
            y1={PAD_TOP}
            y2={geometry.baseline}
          />
        ) : null}
      </svg>
      {activeRow ? (
        <div
          className="sparkline-tooltip"
          dir={rtl ? 'rtl' : 'ltr'}
          style={{
            left: Math.min(Math.max(activeRow.x, 72), width - 72),
            top: Math.max(8, activeRow.y - 12),
          }}
        >
          <p className="sparkline-tooltip-when">{activeRow.fullLabel}</p>
          <p className="sparkline-tooltip-count">{countFormat.format(activeRow.count)}</p>
        </div>
      ) : null}
    </div>
  )
}
