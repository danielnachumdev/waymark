import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { RecurrenceWeekday, TaskRecurrence } from '../api'
import {
  draftFromRecurrence,
  previewDates,
  recurrenceFromDraft,
  type RecurrenceDraft,
} from '../lib/recurrencePreview'
import { usePreferences } from '../preferences'
import { formatDateTime } from '../lib/format'
import { Icon } from './Icon'
import './RuleEditor.css'
import './RecurrenceEditor.css'

const WEEKDAYS: RecurrenceWeekday[] = ['MO', 'TU', 'WE', 'TH', 'FR', 'SA', 'SU']

type Props = {
  value: TaskRecurrence | null
  summary?: string | null
  dueAt: string | null
  disabled?: boolean
  busy?: boolean
  onSave: (next: Omit<TaskRecurrence, 'occurrences_done'> | null) => void
}

export function RecurrenceEditor({
  value,
  summary = null,
  dueAt,
  disabled = false,
  busy = false,
  onSave,
}: Props) {
  const { t } = useTranslation('detail')
  const { dateFormat, timeFormat } = usePreferences()
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<RecurrenceDraft>(() => draftFromRecurrence(value))

  useEffect(() => {
    if (!open) setDraft(draftFromRecurrence(value))
  }, [value, open])

  const previews = useMemo(
    () => previewDates(draft, dueAt ? dueAt : null, 4),
    [draft, dueAt],
  )

  function patch<K extends keyof RecurrenceDraft>(key: K, next: RecurrenceDraft[K]) {
    setDraft((prev) => ({ ...prev, [key]: next }))
  }

  function toggleWeekday(day: RecurrenceWeekday) {
    setDraft((prev) => {
      const has = prev.by_weekday.includes(day)
      const by_weekday = has
        ? prev.by_weekday.filter((d) => d !== day)
        : [...prev.by_weekday, day]
      return { ...prev, by_weekday: by_weekday.length ? by_weekday : [day] }
    })
  }

  function saveRule() {
    if (!dueAt) return
    if (draft.endsType === 'until' && !draft.until) return
    onSave(recurrenceFromDraft(draft))
    setOpen(false)
  }

  function clearRule() {
    onSave(null)
    setOpen(false)
  }

  return (
    <div className="rule-editor">
      <div className="field">
        <span>{t('recurrence.label')}</span>
        <button
          type="button"
          className={value ? 'rule-trigger' : 'rule-trigger empty'}
          disabled={disabled || busy}
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
        >
          <Icon name="repeat" size={14} />
          <span>
            {value
              ? summary || t('recurrence.active')
              : t('recurrence.none')}
          </span>
          {value?.mode === 'completion' ? (
            <span className="tag accent">{t('recurrence.modeCompletionShort')}</span>
          ) : null}
        </button>
      </div>
      {open ? (
        <div className="rule-sheet" role="group" aria-label={t('recurrence.sheetTitle')}>
          {!dueAt ? (
            <p className="rule-warn">{t('recurrence.needsDue')}</p>
          ) : null}
          <label className="field">
            <span>{t('recurrence.freq')}</span>
            <select
              value={draft.freq}
              disabled={!dueAt || disabled}
              onChange={(e) =>
                patch('freq', e.target.value as RecurrenceDraft['freq'])
              }
            >
              <option value="daily">{t('recurrence.freqDaily')}</option>
              <option value="weekly">{t('recurrence.freqWeekly')}</option>
              <option value="monthly">{t('recurrence.freqMonthly')}</option>
              <option value="yearly">{t('recurrence.freqYearly')}</option>
            </select>
          </label>
          <label className="field">
            <span>{t('recurrence.interval')}</span>
            <input
              type="number"
              min={1}
              max={365}
              value={draft.interval}
              disabled={!dueAt || disabled}
              onChange={(e) => patch('interval', Number(e.target.value) || 1)}
            />
          </label>
          {draft.freq === 'weekly' ? (
            <div className="field">
              <span>{t('recurrence.weekdays')}</span>
              <div className="recurrence-weekdays">
                {WEEKDAYS.map((day) => (
                  <button
                    key={day}
                    type="button"
                    className={
                      draft.by_weekday.includes(day)
                        ? 'chip recurrence-day active'
                        : 'chip recurrence-day'
                    }
                    disabled={!dueAt || disabled}
                    onClick={() => toggleWeekday(day)}
                    aria-pressed={draft.by_weekday.includes(day)}
                  >
                    {t(`recurrence.day.${day}`)}
                  </button>
                ))}
              </div>
            </div>
          ) : null}
          {draft.freq === 'monthly' ? (
            <label className="field">
              <span>{t('recurrence.monthday')}</span>
              <input
                type="number"
                min={1}
                max={31}
                value={draft.by_monthday ?? ''}
                placeholder={t('recurrence.monthdayPlaceholder')}
                disabled={!dueAt || disabled}
                onChange={(e) =>
                  patch(
                    'by_monthday',
                    e.target.value ? Number(e.target.value) : null,
                  )
                }
              />
            </label>
          ) : null}
          <label className="field">
            <span>{t('recurrence.mode')}</span>
            <select
              value={draft.mode}
              disabled={!dueAt || disabled}
              onChange={(e) =>
                patch('mode', e.target.value as RecurrenceDraft['mode'])
              }
            >
              <option value="schedule">{t('recurrence.modeSchedule')}</option>
              <option value="completion">{t('recurrence.modeCompletion')}</option>
            </select>
          </label>
          <label className="field">
            <span>{t('recurrence.ends')}</span>
            <select
              value={draft.endsType}
              disabled={!dueAt || disabled}
              onChange={(e) =>
                patch('endsType', e.target.value as RecurrenceDraft['endsType'])
              }
            >
              <option value="never">{t('recurrence.endsNever')}</option>
              <option value="until">{t('recurrence.endsUntil')}</option>
              <option value="count">{t('recurrence.endsCount')}</option>
            </select>
          </label>
          {draft.endsType === 'until' ? (
            <label className="field">
              <span>{t('recurrence.untilDate')}</span>
              <input
                type="date"
                value={draft.until}
                disabled={!dueAt || disabled}
                onChange={(e) => patch('until', e.target.value)}
              />
            </label>
          ) : null}
          {draft.endsType === 'count' ? (
            <label className="field">
              <span>{t('recurrence.count')}</span>
              <input
                type="number"
                min={1}
                max={9999}
                value={draft.count}
                disabled={!dueAt || disabled}
                onChange={(e) => patch('count', Number(e.target.value) || 1)}
              />
            </label>
          ) : null}
          {previews.length > 0 ? (
            <div className="recurrence-preview">
              <span>{t('recurrence.preview')}</span>
              <ul>
                {previews.map((d) => (
                  <li key={d.toISOString()}>
                    {formatDateTime(d.toISOString(), { dateFormat, timeFormat })}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          <div className="rule-actions">
            {value ? (
              <button
                type="button"
                className="btn ghost"
                disabled={disabled || busy}
                onClick={clearRule}
              >
                {t('recurrence.clear')}
              </button>
            ) : null}
            <button
              type="button"
              className="btn ghost"
              disabled={busy}
              onClick={() => setOpen(false)}
            >
              {t('recurrence.cancel')}
            </button>
            <button
              type="button"
              className="btn primary"
              disabled={!dueAt || disabled || busy}
              onClick={saveRule}
            >
              {t('recurrence.save')}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  )
}

export function RecurrenceBadge({
  summary,
}: {
  summary: string | null | undefined
}) {
  const { t } = useTranslation('detail')
  if (!summary) return null
  return (
    <span className="tag accent meta-pill" title={summary}>
      <Icon name="repeat" size={12} />
      <span>{summary || t('recurrence.label')}</span>
    </span>
  )
}
