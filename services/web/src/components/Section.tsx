import { useId, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Icon, type IconName } from './Icon'
import './Section.css'

type Props = {
  icon: IconName
  title: string
  headingId?: string
  /** Element id for deep links / hash targets. */
  id?: string
  /** Optional status line under the title (hub summary). */
  meta?: ReactNode
  count?: number
  action?: ReactNode
  className?: string
  variant?: 'card' | 'plain'
  collapsible?: boolean
  defaultCollapsed?: boolean
  /** Controlled collapsed state; when set, `defaultCollapsed` is ignored. */
  collapsed?: boolean
  onCollapsedChange?: (collapsed: boolean) => void
  collapseLabel?: string
  expandLabel?: string
  collapsedSummary?: ReactNode
  children: ReactNode
}

export function Section({
  icon,
  title,
  headingId,
  id,
  meta,
  count,
  action,
  className,
  variant = 'card',
  collapsible = false,
  defaultCollapsed = false,
  collapsed: collapsedControlled,
  onCollapsedChange,
  collapseLabel,
  expandLabel,
  collapsedSummary,
  children,
}: Props) {
  const { t } = useTranslation('common')
  const [uncontrolledCollapsed, setUncontrolledCollapsed] = useState(defaultCollapsed)
  const controlled = collapsedControlled != null
  const collapsed = controlled ? collapsedControlled : uncontrolledCollapsed
  const bodyId = useId()
  const expanded = !collapsible || !collapsed

  function setCollapsed(next: boolean) {
    if (!controlled) setUncontrolledCollapsed(next)
    onCollapsedChange?.(next)
  }

  const root =
    variant === 'plain'
      ? ['section-plain', className].filter(Boolean).join(' ')
      : className
        ? `card ${className}`
        : 'card'

  return (
    <section className={root} id={id}>
      <header className="card-header">
        <div className="section-heading">
          <h2
            id={headingId}
            className={collapsible ? 'section-toggle-title' : undefined}
            onClick={collapsible ? () => setCollapsed(!collapsed) : undefined}
          >
            <Icon name={icon} />
            {title}
            {count != null && count > 0 && <span className="count">{count}</span>}
          </h2>
          {meta != null && <div className="section-meta muted small">{meta}</div>}
        </div>
        <span className="card-header-actions">
          {action}
          {collapsible && (
            <button
              type="button"
              className="icon-btn ghost expand"
              aria-label={
                expanded
                  ? (collapseLabel ?? t('collapseSection', { title }))
                  : (expandLabel ?? t('expandSection', { title }))
              }
              aria-expanded={expanded}
              aria-controls={bodyId}
              onClick={() => setCollapsed(!collapsed)}
            >
              <Icon name={expanded ? 'chevronDown' : 'chevronRight'} size={14} />
            </button>
          )}
        </span>
      </header>
      {collapsible && collapsed && collapsedSummary != null && meta == null && (
        <div className="card-collapsed-summary muted small">{collapsedSummary}</div>
      )}
      {expanded &&
        (collapsible ? (
          <div id={bodyId}>{children}</div>
        ) : (
          children
        ))}
    </section>
  )
}
