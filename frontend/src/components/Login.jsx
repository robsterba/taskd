import { useState, useEffect } from 'react'
import { apiFetch, storeApiKey, clearStoredApiKey } from '../utils/api'
import './Login.css'

// The login screen covers three situations:
// - 'login': password sign-in (the normal multi-user mode)
// - 'key': the legacy single-user TASKD_API_KEY gate
// - 'setup': creating the first admin account (first run / upgrade)
export default function Login({ onSuccess }) {
  const [mode, setMode] = useState('login')
  const [setupRequired, setSetupRequired] = useState(false)
  const [username, setUsername] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [error, setError] = useState(null)
  const [checking, setChecking] = useState(false)

  useEffect(() => {
    apiFetch('/api/v1/auth/me')
      .then(res => res.json())
      .then(data => setSetupRequired(!!data.setup_required))
      .catch(() => {})
  }, [])

  const switchMode = (next) => {
    setMode(next)
    setError(null)
  }

  const handleLogin = async (e) => {
    e.preventDefault()
    if (!username.trim() || !password) return
    setChecking(true)
    setError(null)
    try {
      const res = await apiFetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: username.trim(), password })
      })
      if (res.ok) {
        onSuccess()
      } else if (res.status === 409) {
        setError('No accounts exist yet. Create the first account below.')
        switchMode('setup')
      } else if (res.status === 429) {
        setError('Too many attempts. Try again in a few minutes.')
      } else {
        setError('Invalid username or password')
      }
    } catch {
      setError('Could not reach taskd')
    } finally {
      setChecking(false)
    }
  }

  const handleApiKey = async (e) => {
    e.preventDefault()
    if (!apiKey.trim()) return
    setChecking(true)
    setError(null)
    storeApiKey(apiKey.trim())
    try {
      // The stored key rides along on every request; /auth/me tells us
      // whether it unlocked the server
      const res = await apiFetch('/api/v1/auth/me')
      const data = await res.json()
      if (data.authenticated || data.anonymous_admin) {
        onSuccess()
      } else {
        clearStoredApiKey()
        setError('Invalid API key')
      }
    } catch {
      clearStoredApiKey()
      setError('Could not reach taskd')
    } finally {
      setChecking(false)
    }
  }

  const handleSetup = async (e) => {
    e.preventDefault()
    if (!username.trim() || !password) return
    if (password !== confirm) {
      setError('Passwords do not match')
      return
    }
    setChecking(true)
    setError(null)
    try {
      const res = await apiFetch('/api/v1/auth/bootstrap', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: username.trim(),
          password,
          display_name: displayName.trim() || null
        })
      })
      if (res.ok) {
        onSuccess()
      } else if (res.status === 409) {
        setError('Setup was already completed. Sign in instead.')
        switchMode('login')
      } else {
        const data = await res.json().catch(() => ({}))
        setError(data.detail || 'Could not create the account')
      }
    } catch {
      setError('Could not reach taskd')
    } finally {
      setChecking(false)
    }
  }

  return (
    <div className="login-overlay">
      <form
        className="login-card card"
        onSubmit={mode === 'login' ? handleLogin : mode === 'key' ? handleApiKey : handleSetup}
      >
        <h2>taskd</h2>

        {mode === 'key' ? (
          <>
            <p className="login-hint">
              This server accepts an API key. Enter the value of its
              TASKD_API_KEY setting.
            </p>
            <input
              className="login-input"
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="API key"
              autoFocus
              aria-label="API key"
            />
          </>
        ) : (
          <>
            <p className="login-hint">
              {mode === 'setup'
                ? 'Create the first account. It becomes the administrator and takes over the existing tasks.'
                : 'Sign in with your taskd account.'}
            </p>
            <input
              className="login-input"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Username"
              autoFocus
              aria-label="Username"
              autoComplete="username"
            />
            {mode === 'setup' && (
              <input
                className="login-input"
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Display name (optional)"
                aria-label="Display name"
              />
            )}
            <input
              className="login-input"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === 'setup' ? 'Password (8+ characters)' : 'Password'}
              aria-label="Password"
              autoComplete={mode === 'setup' ? 'new-password' : 'current-password'}
            />
            {mode === 'setup' && (
              <input
                className="login-input"
                type="password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                placeholder="Confirm password"
                aria-label="Confirm password"
                autoComplete="new-password"
              />
            )}
          </>
        )}

        {error && <div className="login-error">{error}</div>}

        <button
          className="btn login-submit"
          type="submit"
          disabled={checking || (mode === 'key' ? !apiKey.trim() : !username.trim() || !password)}
        >
          {checking
            ? 'Checking…'
            : mode === 'key'
              ? 'Unlock'
              : mode === 'setup'
                ? 'Create account'
                : 'Sign in'}
        </button>

        <div className="login-links">
          {mode !== 'login' && (
            <button type="button" className="login-link" onClick={() => switchMode('login')}>
              Sign in with a password
            </button>
          )}
          {mode !== 'key' && (
            <button type="button" className="login-link" onClick={() => switchMode('key')}>
              Use an API key
            </button>
          )}
          {setupRequired && mode !== 'setup' && (
            <button type="button" className="login-link" onClick={() => switchMode('setup')}>
              Create the first account
            </button>
          )}
        </div>
      </form>
    </div>
  )
}
