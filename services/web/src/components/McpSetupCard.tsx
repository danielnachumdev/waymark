import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Icon } from './Icon'
import { useToast } from '../lib/toast'
import './McpSetupCard.css'

const TOKEN_PLACEHOLDER = 'YOUR_API_TOKEN'

function mcpConfigSnippet(): string {
  return JSON.stringify(
    {
      mcpServers: {
        waymark: {
          url: `${window.location.origin}/mcp`,
          headers: {
            Authorization: `Bearer ${TOKEN_PLACEHOLDER}`,
          },
        },
      },
    },
    null,
    2,
  )
}

export function McpSetupCard() {
  const { t } = useTranslation(['integrations', 'common'])
  const toast = useToast()
  const [copied, setCopied] = useState(false)
  const snippet = mcpConfigSnippet()

  useEffect(() => {
    if (!copied) return
    const timer = window.setTimeout(() => setCopied(false), 2000)
    return () => window.clearTimeout(timer)
  }, [copied])

  async function copy() {
    await navigator.clipboard.writeText(snippet)
    setCopied(true)
    toast(t('tokens.mcpCopied'))
  }

  return (
    <section className="card mcp-setup">
      <header className="card-header">
        <h2>
          <Icon name="key" />
          {t('tokens.mcpTitle')}
        </h2>
        <button type="button" className="btn small" onClick={() => void copy()}>
          <Icon name={copied ? 'check' : 'copy'} />
          {copied ? t('common:copied') : t('common:copy')}
        </button>
      </header>
      <p className="muted small">{t('tokens.mcpBody')}</p>
      <pre className="mcp-setup-snippet mono" dir="ltr">
        {snippet}
      </pre>
      <p className="muted small">{t('tokens.mcpHint')}</p>
    </section>
  )
}
