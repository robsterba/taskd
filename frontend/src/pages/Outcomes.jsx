import { useState, useEffect, useCallback } from 'react'
import { apiFetch } from '../utils/api'
import { copyTextToClipboard } from '../utils/clipboard'
import { formatDueDate } from '../utils/format'
import './Outcomes.css'

const API_BASE = '/api/v1'

const STATUS_LABEL = {
  active: 'Active',
  paused: 'Paused',
  achieved: 'Achieved',
  abandoned: 'Abandoned'
}

// Prompt handed to an AI assistant along with the template so it can
// author a new plan in the exact format taskd imports.
const buildAiPrompt = (template) => `You are helping me build an outcome plan for taskd, a self-hosted task tracker.

Read the YAML template below. It contains one filled example plan (a one-year Spanish fluency plan). Produce a new plan in exactly the same format for my goal:

<DESCRIBE YOUR GOAL HERE>

Rules:
- Output ONLY the YAML plan - no commentary, no code fences.
- Keep the sections: name, description, start_date, target_date, tags, resources, success_criteria, habits, milestones, tasks.
- Dates are absolute (YYYY-MM-DD) or offsets from start_date: {days: N}, {weeks: N}, {months: N}, {years: N}.
- habits carry the recurring work: cadence (daily/weekly/monthly/yearly), every (interval count), day (weekday name for weekly, day-of-month for monthly), optional start/end to bound them in time. For "N times per week" commitments use one weekly habit naming the target (e.g. "Podcast episodes - 2 this week").
- milestones are dated progress checkpoints; tasks are one-off work items.
- Size the plan to the goal - it can span weeks or years - but keep it actable: roughly 10-50 items, each checkable on a given day.

--- TEMPLATE ---
${template}`

function Outcomes({ onViewOutcome, showToast, onTasksChanged }) {
  const [outcomes, setOutcomes] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [templateText, setTemplateText] = useState('')

  // Import dialog state
  const [importOpen, setImportOpen] = useState(false)
  const [planText, setPlanText] = useState('')
  const [preview, setPreview] = useState(null)
  const [importError, setImportError] = useState(null)
  const [busy, setBusy] = useState(false)

  const fetchOutcomes = useCallback(async () => {
    try {
      const response = await apiFetch(`${API_BASE}/outcomes`)
      if (!response.ok) throw new Error('Failed to fetch outcomes')
      const data = await response.json()
      setOutcomes(data.outcomes || [])
      setError(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchOutcomes()
    // The template powers both the download and the AI prompt
    apiFetch(`${API_BASE}/outcomes/template`)
      .then(res => res.text())
      .then(setTemplateText)
      .catch(() => setTemplateText(''))
  }, [fetchOutcomes])

  const openImport = () => {
    setImportOpen(true)
    setPreview(null)
    setImportError(null)
  }

  const closeImport = () => {
    setImportOpen(false)
    setPlanText('')
    setPreview(null)
    setImportError(null)
  }

  const handleFile = async (file) => {
    if (!file) return
    const text = await file.text()
    setPlanText(text)
    setPreview(null)
    setImportError(null)
  }

  const handlePreview = async () => {
    if (!planText.trim()) return
    setBusy(true)
    setImportError(null)
    try {
      const response = await apiFetch(
        `${API_BASE}/outcomes/import?dry_run=true`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'text/yaml' },
          body: planText
        }
      )
      const data = await response.json()
      if (!response.ok) {
        setImportError(data.detail || 'Plan is not valid')
        setPreview(null)
      } else {
        setPreview(data)
      }
    } catch (err) {
      setImportError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const handleImport = async () => {
    if (!planText.trim()) return
    setBusy(true)
    setImportError(null)
    try {
      const response = await apiFetch(`${API_BASE}/outcomes/import`, {
        method: 'POST',
        headers: { 'Content-Type': 'text/yaml' },
        body: planText
      })
      const data = await response.json()
      if (!response.ok) {
        setImportError(data.detail || 'Import failed')
        return
      }
      closeImport()
      onTasksChanged && onTasksChanged()
      showToast(`Outcome imported: ${data.counts.total} tasks created`)
      onViewOutcome(data.outcome_id)
    } catch (err) {
      setImportError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const handleDownloadTemplate = async () => {
    const text = templateText || (await apiFetch(`${API_BASE}/outcomes/template`).then(r => r.text()))
    const blob = new Blob([text], { type: 'text/yaml' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'outcome-plan-template.yaml'
    a.click()
    URL.revokeObjectURL(url)
  }

  const handleCopyPrompt = async () => {
    if (!templateText) return
    const ok = await copyTextToClipboard(buildAiPrompt(templateText))
    if (ok) {
      showToast('AI prompt copied - paste it into your chatbot with your goal')
    } else {
      setError('Could not copy to clipboard')
    }
  }

  const renderImportDialog = () => {
    if (!importOpen) return null
    return (
      <div className="oc-dialog-overlay" onClick={(e) => e.target === e.currentTarget && closeImport()}>
        <div className="oc-dialog" role="dialog" aria-label="Import outcome plan">
          <h2>Import outcome plan</h2>
          <p className="oc-dialog-hint">
            Paste the plan your AI assistant produced (or upload the file).
            Preview shows exactly what will be created - nothing is saved
            until you import.
          </p>
          <textarea
            className="oc-plan-input"
            placeholder="Paste the YAML plan here..."
            value={planText}
            onChange={(e) => { setPlanText(e.target.value); setPreview(null) }}
            rows={10}
            spellCheck={false}
          />
          <div className="oc-dialog-actions-row">
            <label className="oc-file-label">
              Load from file
              <input
                type="file"
                accept=".yaml,.yml,.json,text/yaml,application/json"
                onChange={(e) => handleFile(e.target.files[0])}
              />
            </label>
            <button onClick={handleDownloadTemplate}>Download template</button>
          </div>

          {importError && (
            <div className="oc-import-error">
              <pre>{importError}</pre>
            </div>
          )}

          {preview && (
            <div className="oc-preview">
              <div className="oc-preview-head">
                <strong>{preview.outcome_name}</strong>
                <span className="oc-preview-target">
                  {preview.target_date ? `target ${formatDueDate(preview.target_date)}` : ''}
                </span>
              </div>
              <div className="oc-preview-counts">
                <span><strong>{preview.counts.habits}</strong> habits</span>
                <span><strong>{preview.counts.milestones}</strong> milestones</span>
                <span><strong>{preview.counts.tasks}</strong> tasks</span>
                {preview.counts.skipped > 0 && (
                  <span className="oc-skipped"><strong>{preview.counts.skipped}</strong> skipped</span>
                )}
                <span className="oc-total"><strong>{preview.counts.total}</strong> total</span>
              </div>
              {preview.warnings.length > 0 && (
                <ul className="oc-preview-warnings">
                  {preview.warnings.map((w, i) => <li key={i}>{w}</li>)}
                </ul>
              )}
              <div className="oc-preview-items">
                {preview.items.map((item, i) => (
                  <div key={i} className={`oc-preview-item ${item.status === 'skipped' ? 'skipped' : ''}`}>
                    <span className={`oc-kind-chip ${item.kind}`}>{item.kind}</span>
                    <span className="oc-item-name">{item.name}</span>
                    <span className="oc-item-due">
                      {item.due_date ? formatDueDate(item.due_date) : ''}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="oc-dialog-actions">
            <button onClick={closeImport} disabled={busy}>Cancel</button>
            <button onClick={handlePreview} disabled={busy || !planText.trim()}>
              {busy && !preview ? 'Checking...' : 'Preview'}
            </button>
            <button
              className="oc-primary"
              onClick={handleImport}
              disabled={busy || !planText.trim()}
            >
              {busy && preview ? 'Importing...' : 'Import'}
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="outcomes-page">
      <div className="oc-toolbar">
        <h1 className="oc-title">Outcomes</h1>
        <div className="oc-toolbar-actions">
          <button onClick={handleCopyPrompt} disabled={!templateText}>Copy AI prompt</button>
          <button onClick={handleDownloadTemplate}>Download template</button>
          <button className="oc-primary" onClick={openImport}>Import plan</button>
        </div>
      </div>
      <p className="oc-subtitle">
        Import an AI-authored plan and taskd turns it into daily, weekly, and
        monthly tasks you complete and track - small plans or year-long ones.
      </p>

      {error && <div className="error-banner">{error}</div>}

      {loading ? (
        <div className="loading">
          <div className="spinner"></div>
          <span>Loading outcomes...</span>
        </div>
      ) : outcomes.length === 0 ? (
        <div className="empty-state">
          <p>No outcomes yet.</p>
          <p>
            Download the template, hand it to your AI assistant with your goal,
            then import the plan it produces. The copyable prompt includes the
            template and the format rules.
          </p>
        </div>
      ) : (
        <div className="oc-cards">
          {outcomes.map(outcome => (
            <div
              key={outcome.id}
              className="oc-card"
              onClick={() => onViewOutcome(outcome.id)}
            >
              <div className="oc-card-head">
                <h3 className="oc-card-name">{outcome.name}</h3>
                <span className={`oc-status-badge ${outcome.status}`}>
                  {STATUS_LABEL[outcome.status] || outcome.status}
                </span>
              </div>
              <div className="oc-card-progress">
                <div className="progress">
                  <div className="progress-bar" style={{ width: `${outcome.progress.percent}%` }}></div>
                </div>
                <span className="oc-progress-label">
                  {outcome.progress.done}/{outcome.progress.total} done
                  {outcome.progress.overdue > 0 && (
                    <span className="oc-overdue-count"> · {outcome.progress.overdue} overdue</span>
                  )}
                </span>
              </div>
              {outcome.target_date && (
                <div className="oc-card-target">
                  Target {formatDueDate(outcome.target_date)}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {renderImportDialog()}
    </div>
  )
}

export default Outcomes
