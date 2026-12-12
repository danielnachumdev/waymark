import type {
  RecurrenceFreq,
  RecurrenceMode,
  RecurrenceWeekday,
  TaskRecurrence,
} from '../api'

const WEEKDAY_INDEX: Record<RecurrenceWeekday, number> = {
  MO: 0,
  TU: 1,
  WE: 2,
  TH: 3,
  FR: 4,
  SA: 5,
  SU: 6,
}

export type RecurrenceDraft = {
  freq: RecurrenceFreq
  interval: number
  by_weekday: RecurrenceWeekday[]
  by_monthday: number | null
  mode: RecurrenceMode
  endsType: 'never' | 'until' | 'count'
  until: string
  count: number
}

export function draftFromRecurrence(rule: TaskRecurrence | null): RecurrenceDraft {
  if (!rule) {
    return {
      freq: 'weekly',
      interval: 1,
      by_weekday: ['MO'],
      by_monthday: null,
      mode: 'schedule',
      endsType: 'never',
      until: '',
      count: 10,
    }
  }
  return {
    freq: rule.freq,
    interval: rule.interval,
    by_weekday: rule.by_weekday?.length ? [...rule.by_weekday] : ['MO'],
    by_monthday: rule.by_monthday,
    mode: rule.mode,
    endsType: rule.ends.type,
    until: rule.ends.type === 'until' ? rule.ends.until : '',
    count: rule.ends.type === 'count' ? rule.ends.count : 10,
  }
}

export function recurrenceFromDraft(draft: RecurrenceDraft): Omit<TaskRecurrence, 'occurrences_done'> {
  const ends =
    draft.endsType === 'until'
      ? { type: 'until' as const, until: draft.until }
      : draft.endsType === 'count'
        ? { type: 'count' as const, count: Math.max(1, draft.count) }
        : { type: 'never' as const }
  return {
    freq: draft.freq,
    interval: Math.max(1, draft.interval),
    by_weekday: draft.freq === 'weekly' ? draft.by_weekday : null,
    by_monthday: draft.freq === 'monthly' ? draft.by_monthday : null,
    mode: draft.mode,
    ends,
  }
}

function addMonths(d: Date, months: number, day: number): Date {
  const out = new Date(d)
  out.setMonth(out.getMonth() + months)
  const last = new Date(out.getFullYear(), out.getMonth() + 1, 0).getDate()
  out.setDate(Math.min(day, last))
  return out
}

function mondayIndex(d: Date): number {
  // Convert JS Sunday=0 to Monday-based: Mon=0 … Sun=6
  return (d.getDay() + 6) % 7
}

function nextWeekly(after: Date, days: RecurrenceWeekday[], interval: number): Date {
  const targets = new Set(days.map((d) => WEEKDAY_INDEX[d]))
  const afterMonday = new Date(after)
  afterMonday.setHours(0, 0, 0, 0)
  afterMonday.setDate(afterMonday.getDate() - mondayIndex(after))
  for (let offset = 1; offset <= 7 * interval + 8; offset++) {
    const cand = new Date(after)
    cand.setDate(cand.getDate() + offset)
    if (!targets.has(mondayIndex(cand))) continue
    const candMonday = new Date(cand)
    candMonday.setHours(0, 0, 0, 0)
    candMonday.setDate(candMonday.getDate() - mondayIndex(cand))
    const weeks = Math.floor(
      (candMonday.getTime() - afterMonday.getTime()) / (7 * 24 * 3600 * 1000),
    )
    if (weeks % interval !== 0) continue
    return cand
  }
  const fallback = new Date(after)
  fallback.setDate(fallback.getDate() + 7 * interval)
  return fallback
}

/** Preview upcoming dates for the editor (local timezone). */
export function previewDates(
  draft: RecurrenceDraft,
  startIso: string | null,
  limit = 4,
): Date[] {
  if (!startIso) return []
  const start = new Date(startIso)
  if (Number.isNaN(start.getTime())) return []
  const out: Date[] = [new Date(start)]
  let cursor = new Date(start)
  const until =
    draft.endsType === 'until' && draft.until
      ? new Date(draft.until + 'T23:59:59')
      : null
  const maxCount = draft.endsType === 'count' ? draft.count : limit
  while (out.length < limit && out.length < maxCount) {
    let next: Date
    if (draft.mode === 'completion' || draft.freq === 'daily') {
      next = new Date(cursor)
      if (draft.freq === 'daily') next.setDate(next.getDate() + draft.interval)
      else if (draft.freq === 'weekly') next.setDate(next.getDate() + 7 * draft.interval)
      else if (draft.freq === 'monthly') {
        next = addMonths(cursor, draft.interval, cursor.getDate())
      } else {
        next = new Date(cursor)
        next.setFullYear(next.getFullYear() + draft.interval)
      }
    } else if (draft.freq === 'weekly') {
      next = nextWeekly(cursor, draft.by_weekday, draft.interval)
    } else if (draft.freq === 'monthly') {
      next = addMonths(
        cursor,
        draft.interval,
        draft.by_monthday ?? cursor.getDate(),
      )
    } else {
      next = new Date(cursor)
      next.setFullYear(next.getFullYear() + draft.interval)
    }
    if (until && next > until) break
    out.push(next)
    cursor = next
  }
  return out
}
