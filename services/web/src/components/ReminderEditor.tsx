import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { ReminderUnit, TaskReminder } from '../api'
import { Icon } from './Icon'
import './RuleEditor.css'
import './ReminderEditor.css'

const PRESETS: TaskReminder[] = [
  { amount: 0, unit: 'minutes' },
  { amount: 1, unit: 'days' },
  { amount: 1, unit: 'weeks' },
  { amount: 2, unit: 'weeks' },
  { amount: 1, unit: 'months' },
]

const UNITS: ReminderUnit[] = ['minutes', 'hours', 'days', 'weeks', 'months']

type Props = {
  value: TaskReminder[]
  summary?: string | null
  dueAt: string | null
  disabled?: boolean
  busy?: boolean
  onSave: (next: TaskReminder[] | null) => void
}

function keyOf(r: TaskReminder): string {
  return r.amount === 0 ? '0:minutes' : `${r.amount}:${r.unit}`
}

export function ReminderEditor({
  value,
  summary = null,
  dueAt,
  disabled = false,
  busy = false,
  onSave,
}: Props) {
  const { t } = useTranslation('detail')
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<TaskReminder[]>(() => [...value])
  const [customAmount, setCustomAmount] = useState(1)
  const [customUnit, setCustomUnit] = useState<ReminderUnit>('weeks')

  useEffect(() => {
    if (!open) setDraft([...value])
  }, [value, open])

  function has(r: TaskReminder): boolean {
    const k = keyOf(r)
    return draft.some((d) => keyOf(d) === k)
  }

  function togglePreset(r: TaskReminder) {
    const k = keyOf(r)
    setDraft((prev) =>
      prev.some((d) => keyOf(d) === k)
        ? prev.filter((d) => keyOf(d) !== k)
        : [...prev, r.amount === 0 ? { amount: 0, unit: 'minutes' } : r],
    )
  }

  function addCustom() {
    const next: TaskReminder =
      customAmount === 0
        ? { amount: 0, unit: 'minutes' }
        : { amount: Math.max(0, customAmount), unit: customUnit }
    if (has(next)) return
    setDraft((prev) => [...prev, next])
  }

  function removeAt(index: number) {
    setDraft((prev) => prev.filter((_, i) => i !== index))
  }

  function save() {
    if (!dueAt) return
    onSave(draft.length ? draft : null)
    setOpen(false)
  }

  function clearAll() {
    onSave(null)
    setOpen(false)
  }

  return (
    <div className="rule-editor">
      <div className="field">
        <span>{t('reminders.label')}</span>
        <button
          type="button"
          className={value.length ? 'rule-trigger' : 'rule-trigger empty'}
          disabled={disabled || busy}
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
        >
          <Icon name="bell" size={14} />
          <span>
            {value.length
              ? summary || t('reminders.active', { count: value.length })
              : t('reminders.none')}
          </span>
        </button>
      </div>
      {open ? (
        <div className="rule-sheet" role="group" aria-label={t('reminders.sheetTitle')}>
          {!dueAt ? <p className="rule-warn">{t('reminders.needsDue')}</p> : null}
          <p className="rule-hint">{t('reminders.hint')}</p>
          <div className="reminder-presets">
            {PRESETS.map((p) => (
              <button
                key={keyOf(p)}
                type="button"
                className={has(p) ? 'chip reminder-chip active' : 'chip reminder-chip'}
                disabled={!dueAt || disabled}
                aria-pressed={has(p)}
                onClick={() => togglePreset(p)}
              >
                {p.amount === 0
                  ? t('reminders.atDue')
                  : t(`reminders.preset.${p.amount}_${p.unit}`, {
                      defaultValue: t('reminders.customLabel', {
                        amount: p.amount,
                        unit: t(`reminders.unit.${p.unit}`),
                      }),
                    })}
              </button>
            ))}
          </div>
          <div className="field">
            <span>{t('reminders.custom')}</span>
            <div className="reminder-custom-row">
              <input
                type="number"
                min={0}
                max={999}
                value={customAmount}
                disabled={!dueAt || disabled}
                onChange={(e) => setCustomAmount(Number(e.target.value) || 0)}
                aria-label={t('reminders.amount')}
              />
              <select
                value={customUnit}
                disabled={!dueAt || disabled || customAmount === 0}
                onChange={(e) => setCustomUnit(e.target.value as ReminderUnit)}
                aria-label={t('reminders.unitLabel')}
              >
                {UNITS.map((u) => (
                  <option key={u} value={u}>
                    {t(`reminders.unit.${u}`)}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="btn ghost"
                disabled={!dueAt || disabled}
                onClick={addCustom}
              >
                {t('reminders.add')}
              </button>
            </div>
          </div>
          {draft.length > 0 ? (
            <ul className="reminder-list">
              {draft.map((r, i) => (
                <li key={`${keyOf(r)}-${i}`}>
                  <span>
                    {r.amount === 0
                      ? t('reminders.atDue')
                      : t('reminders.customLabel', {
                          amount: r.amount,
                          unit: t(`reminders.unit.${r.unit}`),
                        })}
                  </span>
                  <button
                    type="button"
                    className="icon-btn"
                    aria-label={t('reminders.remove')}
                    disabled={disabled}
                    onClick={() => removeAt(i)}
                  >
                    <Icon name="x" size={14} />
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
          <div className="rule-actions">
            {value.length > 0 ? (
              <button
                type="button"
                className="btn ghost"
                disabled={disabled || busy}
                onClick={clearAll}
              >
                {t('reminders.clear')}
              </button>
            ) : null}
            <button
              type="button"
              className="btn ghost"
              disabled={busy}
              onClick={() => setOpen(false)}
            >
              {t('reminders.cancel')}
            </button>
            <button
              type="button"
              className="btn primary"
              disabled={!dueAt || disabled || busy}
              onClick={save}
            >
              {t('reminders.save')}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  )
}

export function ReminderBadge({
  summary,
  count,
}: {
  summary?: string | null
  count?: number
}) {
  if (!count && !summary) return null
  return (
    <span className="tag accent meta-pill" title={summary ?? undefined}>
      <Icon name="bell" size={12} />
      <span>{summary || count}</span>
    </span>
  )
}
