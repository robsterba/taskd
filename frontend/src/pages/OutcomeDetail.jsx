import { useState, useEffect, useCallback } from 'react'
import { useParams } from 'react-router-dom'
import ReactMarkdown from 'react-markdown'
import { apiFetch } from '../utils/api'
import { priorityLabel, formatDueDate, isOverdue } from '../utils/format'
import './OutcomeDetail.css'

const API_BASE = '/api/v1'

const STATUS_OPTIONS = [
  { value: 'active', label: 'Active' },
  { value: 'paused', label: 'Paused' },
  { value: 'achieved', label: 'Achieved' },
  { value: 'abandoned', label: 'Abandoned' }
]

const CADENCE_ORDER = ['daily', 'weekly', 'monthly', 'yearly']
const CADENCE_LABEL = {
  daily: 'Daily',
  weekly: 'Weekly',
  monthly: 'Monthly',
  yearly: 'Yearly'
}

function OutcomeDetail({
  onNavigateBack,
  onViewTask,
  onTasksChanged,
  showToast
}) {
  const { outcomeId } = useParams()
  const [detail, setDetail] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  const fetchDetail = useCallback(async () => {
    try {
      const response = await apiFetch(`${API_BASE}/outcomes/${outcomeId}`)
      if (!response.ok) throw new Error('Failed to fetch outcome')
      setDetail(await response.json())
      setError(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [outcomeId])

  useEffect(() => {
    setLoading(true)
    setDetail(null)
    fetchDetail()
  }, [fetchDetail])

  const toggleTask = async (task) => {
    try {
      const response = await apiFetch(`${API_BASE}/tasks/${task.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          status: task.status === 'done' ? 'todo' : 'done'
        })
      })
      if (!response.ok) {
        const data = await response.json()
        showToast(data.detail || 'Failed to update task', 'error')
        return
      }
      await fetchDetail()
      onTasksChanged && onTasksChanged()
    } catch (err) {
      showToast(err.message, 'error')
    }
  }

  const changeStatus = async (status) => {
    setBusy(true)
    try {
      const response = await apiFetch(`${API_BASE}/outcomes/${outcomeId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status })
      })
      if (!response.ok) {
        const data = await response.json()
        showToast(data.detail || 'Failed to update outcome', 'error')
        return
      }
      await fetchDetail()
    } catch (err) {
      showToast(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const handleDelete = async () => {
    if (
      !window.confirm(
        `Delete the outcome "${detail?.name}"? Its tasks stay in your list, just unlinked.`
      )
    ) {
      return
    }
    try {
      const response = await apiFetch(`${API_BASE}/outcomes/${outcomeId}`, {
        method: 'DELETE'
      })
      if (!response.ok) {
        const data = await response.json()
        showToast(data.detail || 'Failed to delete outcome', 'error')
        return
      }
      showToast('Outcome deleted - its tasks were kept')
      onTasksChanged && onTasksChanged()
      onNavigateBack()
    } catch (err) {
      showToast(err.message, 'error')
    }
  }

  if (loading) {
    return (
      <div className="outcome-detail loading">
        <div className="spinner"></div>
        <span>Loading outcome...</span>
      </div>
    )
  }

  if (!detail) {
    return (
      <div className="outcome-detail">
        {error && <div className="error-banner">{error}</div>}
        <button onClick={onNavigateBack} className="back-button">← Back</button>
      </div>
    )
  }

  const habitsByCadence = CADENCE_ORDER.map(cadence => ({
    cadence,
    habits: detail.habits.filter(h => h.cadence === cadence)
  })).filter(g => g.habits.length > 0)

  const renderTaskRow = (task, kind) => (
    <div
      key={task.id}
      className={`od-row ${task.status === 'done' ? 'done' : ''}`}
      onClick={() => onViewTask(task.id)}
      title="Open details"
    >
      <input
        type="checkbox"
        className="task-checkbox"
        checked={task.status === 'done'}
        onClick={(e) => {
          e.stopPropagation()
          toggleTask(task)
        }}
        onChange={() => {}}
      />
      <span className="od-row-name">{task.name}</span>
      <span className="od-row-meta">
        {task.priority && task.priority !== 'medium' && (
          <span className={`priority-badge ${task.priority}`}>
            {priorityLabel(task.priority)}
          </span>
        )}
        {task.due_date && (
          <span className={`due-date ${isOverdue(task.due_date) ? 'overdue' : ''}`}>
            {formatDueDate(task.due_date)}
          </span>
        )}
        {kind === 'habit' && task.recurrence && task.recurrence.until && (
          <span className="od-until">
            until {formatDueDate(task.recurrence.until)}
          </span>
        )}
      </span>
      {kind === 'habit' && task.done_count > 0 && (
        <span
          className="od-done-count"
          title="Completed occurrences"
        >
          ×{task.done_count}
        </span>
      )}
    </div>
  )

  return (
    <div className="outcome-detail">
      <div className="od-header">
        <button onClick={onNavigateBack} className="back-button">← Back</button>
        <div className="od-title-block">
          <h1 className="od-name">{detail.name}</h1>
          <div className="od-meta">
            <select
              className={`od-status-select ${detail.status}`}
              value={detail.status}
              onChange={(e) => changeStatus(e.target.value)}
              disabled={busy}
            >
              {STATUS_OPTIONS.map(opt => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
            {detail.target_date && (
              <span className="od-target">
                Target {formatDueDate(detail.target_date)}
              </span>
            )}
            <button className="od-delete" onClick={handleDelete} disabled={busy}>
              Delete
            </button>
          </div>
        </div>
      </div>

      <div className="od-summary">
        <div className="od-progress-block">
          <div className="progress">
            <div
              className="progress-bar"
              style={{ width: `${detail.progress.percent}%` }}
            ></div>
          </div>
          <span className="od-progress-label">
            {detail.progress.done}/{detail.progress.total} done · {detail.progress.percent}%
            {detail.progress.overdue > 0 && (
              <span className="od-overdue-count"> · {detail.progress.overdue} overdue</span>
            )}
          </span>
        </div>
      </div>

      {detail.success_criteria.length > 0 && (
        <div className="od-section">
          <h2>Success criteria</h2>
          <ul className="od-criteria">
            {detail.success_criteria.map((c, i) => (
              <li key={i}>{c}</li>
            ))}
          </ul>
        </div>
      )}

      {detail.description && (
        <div className="od-section">
          <h2>Plan</h2>
          <div className="task-description markdown od-description">
            <ReactMarkdown>{detail.description}</ReactMarkdown>
          </div>
        </div>
      )}

      {habitsByCadence.map(group => (
        <div className="od-section" key={group.cadence}>
          <h2>{CADENCE_LABEL[group.cadence]} habits</h2>
          <div className="od-rows">
            {group.habits.map(h => renderTaskRow(h.task, 'habit'))}
          </div>
        </div>
      ))}

      {detail.milestones.length > 0 && (
        <div className="od-section">
          <h2>Milestones</h2>
          <div className="od-rows">
            {detail.milestones.map(t => renderTaskRow(t, 'milestone'))}
          </div>
        </div>
      )}

      {detail.tasks.length > 0 && (
        <div className="od-section">
          <h2>Tasks</h2>
          <div className="od-rows">
            {detail.tasks.map(t => renderTaskRow(t, 'task'))}
          </div>
        </div>
      )}

      {detail.resources.length > 0 && (
        <div className="od-section">
          <h2>Resources</h2>
          <dl className="kv-grid od-resources">
            {detail.resources.map((r, i) => (
              <div key={i} className="kv-row">
                <dt>{r.name}</dt>
                <dd>
                  {r.role}
                  {r.cost && <span className="od-resource-cost"> · {r.cost}</span>}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </div>
  )
}

export default OutcomeDetail
