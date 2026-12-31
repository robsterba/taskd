import { useState, useEffect } from 'react'
import { apiFetch } from '../utils/api'
import { copyTextToClipboard } from '../utils/clipboard'

// Personal API tokens: for Home Assistant, n8n, scripts, and other
// tools that talk to taskd on the user's behalf. The raw token is
// shown exactly once at creation.
export default function TokensPanel() {
  const [tokens, setTokens] = useState([])
  const [name, setName] = useState('')
  const [newToken, setNewToken] = useState(null)
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)

  const loadTokens = async () => {
    try {
      const res = await apiFetch('/api/v1/auth/tokens')
      if (!res.ok) throw new Error()
      const data = await res.json()
      setTokens(data.tokens || [])
    } catch {
      setError('Could not load tokens')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { loadTokens() }, [])

  const createToken = async (e) => {
    e.preventDefault()
    if (!name.trim()) return
    setError(null)
    try {
      const res = await apiFetch('/api/v1/auth/tokens', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: name.trim() })
      })
      if (!res.ok) throw new Error()
      const data = await res.json()
      setNewToken({ id: data.id, token: data.token })
      setCopied(false)
      setName('')
      loadTokens()
    } catch {
      setError('Could not create token')
    }
  }

  const revokeToken = async (id) => {
    setError(null)
    try {
      const res = await apiFetch(`/api/v1/auth/tokens/${id}`, { method: 'DELETE' })
      if (!res.ok && res.status !== 404) throw new Error()
      loadTokens()
    } catch {
      setError('Could not revoke token')
    }
  }

  const copyNewToken = async () => {
    try {
      await copyTextToClipboard(newToken.token)
      setCopied(true)
    } catch {
      setError('Could not copy to clipboard — select and copy it manually')
    }
  }

  return (
    <div className="settings-group">
      <label>API tokens</label>

      {newToken && (
        <div className="token-reveal">
          <p className="token-reveal-hint">
            Copy this token now — it will not be shown again. Tools send it
            in the <code>X-API-Key</code> header.
          </p>
          <div className="token-reveal-row">
            <code className="token-value">{newToken.token}</code>
            <button type="button" className="btn" onClick={copyNewToken}>
              {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
        </div>
      )}

      {tokens.length === 0 && !loading && (
        <p className="settings-hint">No tokens yet.</p>
      )}
      {tokens.map(token => (
        <div key={token.id} className="token-row">
          <span className="token-name">{token.name}</span>
          <span className="token-used">
            {token.last_used_at
              ? `last used ${new Date(token.last_used_at).toLocaleDateString()}`
              : 'never used'}
          </span>
          <button
            type="button"
            className="token-revoke"
            onClick={() => revokeToken(token.id)}
          >
            Revoke
          </button>
        </div>
      ))}

      <form className="token-create" onSubmit={createToken}>
        <input
          type="text"
          value={name}
          placeholder="Token name (e.g. home assistant)"
          onChange={(e) => setName(e.target.value)}
          aria-label="Token name"
        />
        <button type="submit" disabled={!name.trim()}>Create token</button>
      </form>

      {error && <p className="settings-error">{error}</p>}
      <p className="settings-hint">
        Tokens identify integrations acting as you, like Home Assistant
        or n8n. Revoke any you no longer use.
      </p>
    </div>
  )
}
