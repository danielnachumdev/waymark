import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth'
import { api, type PasswordResetPreview } from '../api'
import { Logo } from '../components/AppLayout'
import { Alert } from '../components/Feedback'
import { FormSkeleton } from '../components/Skeleton'
import { LanguageSwitcher } from '../components/LanguageSwitcher'
import { useAction } from '../lib/useAction'
import './AuthPage.css'

export function ResetPasswordPage() {
  const { t } = useTranslation(['auth', 'common'])
  const [params] = useSearchParams()
  const token = params.get('token')?.trim() ?? ''
  const navigate = useNavigate()
  const { setUser, refresh } = useAuth()
  const [preview, setPreview] = useState<PasswordResetPreview | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const { busy, error, setError, run } = useAction()

  useEffect(() => {
    if (!token) {
      setLoadError(t('auth:missingResetToken'))
      return
    }
    void api
      .previewPasswordReset(token)
      .then((body) => setPreview(body))
      .catch((err: Error) => setLoadError(err.message))
  }, [token, t])

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!token) return
    if (password !== confirmPassword) {
      setError(t('auth:passwordMismatch'))
      return
    }
    void run(async () => {
      const user = await api.completePasswordReset({ token, password })
      setUser(user)
      await refresh()
      navigate('/', { replace: true })
    }, t('auth:resetFailed'))
  }

  return (
    <main className="auth-page">
      <div className="auth-card">
        <div className="auth-header">
          <Logo />
          <h1>{t('auth:resetTitle')}</h1>
          <p className="muted">{t('auth:resetSubtitle')}</p>
        </div>

        {loadError && <Alert>{loadError}</Alert>}
        {error && <Alert>{error}</Alert>}

        {!loadError && !preview && <FormSkeleton fields={2} />}

        {preview && (
          <form className="stack" onSubmit={onSubmit}>
            {preview.email && (
              <label className="field">
                <span>{t('auth:email')}</span>
                <input type="email" value={preview.email} readOnly />
              </label>
            )}
            <label className="field">
              <span>{t('auth:password')}</span>
              <input
                type="password"
                autoComplete="new-password"
                autoFocus
                required
                minLength={12}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={t('auth:passwordPlaceholderNew')}
              />
            </label>
            <label className="field">
              <span>{t('auth:confirmPassword')}</span>
              <input
                type="password"
                autoComplete="new-password"
                required
                minLength={12}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder={t('auth:passwordPlaceholderNew')}
              />
            </label>
            <button type="submit" className="btn primary block" disabled={busy}>
              {busy ? t('common:working') : t('auth:setNewPassword')}
            </button>
          </form>
        )}

        <p className="muted small" style={{ marginTop: '1rem' }}>
          {t('auth:alreadyHaveAccount')} <Link to="/login">{t('auth:signIn')}</Link>
        </p>

        <div className="auth-lang">
          <LanguageSwitcher />
        </div>
      </div>
    </main>
  )
}
