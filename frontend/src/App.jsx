import { useState, useEffect, useMemo } from 'react'
import { Routes, Route, useNavigate, useLocation } from 'react-router-dom'
import TaskList from './pages/TaskList'
import TaskDetail from './pages/TaskDetail'
import NotFound from './pages/NotFound'
import IntegrationView from './pages/IntegrationView'
import Outcomes from './pages/Outcomes'
import OutcomeDetail from './pages/OutcomeDetail'
import Settings from './components/Settings'
import Login from './components/Login'
import SetupModal from './components/SetupModal'
import Toast from './components/Toast'
import { apiFetch, UNAUTHORIZED_EVENT } from './utils/api'
import './App.css'
import './index.css'
import './pages/TaskList.css'
import './pages/TaskDetail.css'
import './pages/IntegrationView.css'
import './pages/Outcomes.css'
import './pages/OutcomeDetail.css'
import './pages/NotFound.css'
import './components/Login.css'
import './components/SetupModal.css'
import './components/Toast.css'

const SETTINGS_STORAGE_KEY = 'taskd:settings'
const DEFAULT_SETTINGS = {
  refreshInterval: 30,
  darkMode: 'dark',
  integrations: [
    { source: 'docker-update-checker', label: 'Container Updates', visible: true }
  ]
}

function App() {
  const [tasks, setTasks] = useState([])
  const [tags, setTags] = useState([])
  const [sources, setSources] = useState([])
  const [truncated, setTruncated] = useState(false)
  const [activeTab, setActiveTab] = useState('main')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [toasts, setToasts] = useState([])

  const showToast = (message, kind = 'success') => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
    setToasts(prev => [...prev, { id, message, kind }])
  }

  const dismissToast = (id) => {
    setToasts(prev => prev.filter(t => t.id !== id))
  }
  const [settings, setSettings] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(SETTINGS_STORAGE_KEY))
      return saved ? { ...DEFAULT_SETTINGS, ...saved } : DEFAULT_SETTINGS
    } catch {
      return DEFAULT_SETTINGS
    }
  })
  const [theme, setTheme] = useState(() => {
    // Check localStorage first, then system preference
    const savedTheme = localStorage.getItem('theme')
    if (savedTheme) return savedTheme

    // Check system preference for dark mode
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      return settings.darkMode
    }
    return 'light'
  })
  const [appVersion, setAppVersion] = useState('')
  const [needsAuth, setNeedsAuth] = useState(false)
  const [me, setMe] = useState({ checked: false })
  const [showSetup, setShowSetup] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()
  const onOutcomesRoute = location.pathname.startsWith('/outcomes')

  const API_BASE = '/api/v1'

  const fetchMe = async () => {
    try {
      const res = await apiFetch('/api/v1/auth/me')
      const data = await res.json()
      setMe({ ...data, checked: true })
    } catch {
      setMe({ checked: true })
    }
  }

  // Who am I? Decides whether the login screen, the first-run setup
  // prompt, or the app itself renders.
  useEffect(() => {
    fetchMe()
  }, [])

  const handleLogout = async () => {
    try {
      await apiFetch('/api/v1/auth/logout', { method: 'POST' })
    } catch {
      // Even if the call fails, drop to the login screen locally
    }
    setMe({ checked: true })
    setNeedsAuth(true)
  }

  const handleSetupDone = () => {
    setShowSetup(false)
    setNeedsAuth(false)
    fetchMe()
    fetchTasks()
    fetchTags()
    fetchSources()
  }

  // Show the login screen whenever the API rejects our credentials
  useEffect(() => {
    const onUnauthorized = () => setNeedsAuth(true)
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized)
  }, [])

  const handleLoginSuccess = () => {
    setNeedsAuth(false)
    setError(null)
    fetchMe()
    fetchTasks()
    fetchTags()
    fetchSources()
  }

  // Apply theme on mount and when theme changes
  useEffect(() => {
    const root = window.document.documentElement
    root.setAttribute('data-theme', theme)
    localStorage.setItem('theme', theme)
  }, [theme])

  // Persist settings on change
  useEffect(() => {
    localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settings))
  }, [settings])

  // Fetch app version on mount
  useEffect(() => {
    apiFetch(`${API_BASE}/version`)
      .then(res => res.json())
      .then(data => setAppVersion(data.version || ''))
      .catch(() => setAppVersion(''))
  }, [API_BASE])

  const toggleTheme = () => {
    // Light <-> the user's preferred dark variant (blue or AMOLED)
    setTheme(prev => prev === 'light' ? settings.darkMode : 'light')
  }

  const handleSettingsChange = (newSettings) => {
    const prevDarkMode = settings.darkMode
    setSettings(newSettings)

    // Apply a changed dark variant immediately when in dark mode
    if (theme !== 'light' && newSettings.darkMode !== prevDarkMode) {
      setTheme(newSettings.darkMode)
    }
  }

  const integrations = settings.integrations ?? DEFAULT_SETTINGS.integrations
  const visibleIntegrations = useMemo(
    () => integrations.filter(i => i.visible !== false && sources.includes(i.source)),
    [integrations, sources]
  )

  const fetchTasks = async () => {
    setLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams()
      if (activeTab === 'main') {
        // Keep integration tasks out of the main list
        integrations
          .filter(i => i.visible !== false && sources.includes(i.source))
          .forEach(i => params.append('exclude_source', i.source))
        // Pull the maximum the API allows: completed recurring
        // occurrences accumulate over the year and would otherwise
        // crowd active tasks out of the default 100-task window
        params.set('limit', '500')
      } else {
        params.set('source', activeTab)
        // Integration views render every task the integration created;
        // pull the maximum the API allows so busy setups are not cut off
        params.set('limit', '500')
      }
      const response = await apiFetch(`${API_BASE}/tasks?${params.toString()}`)
      if (!response.ok) {
        throw new Error('Failed to fetch tasks')
      }
      const data = await response.json()
      setTasks(data.tasks || [])
      setTruncated((data.total || 0) > (data.tasks || []).length)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const fetchSources = async () => {
    try {
      const response = await apiFetch(`${API_BASE}/tasks/sources`)
      if (!response.ok) {
        throw new Error('Failed to fetch task sources')
      }
      const data = await response.json()
      setSources(data.sources || [])
    } catch (err) {
      setError(err.message)
    }
  }

  const refreshData = async () => {
    await Promise.all([fetchTasks(), fetchSources()])
  }

  const fetchTags = async () => {
    try {
      const response = await apiFetch(`${API_BASE}/tags`)
      if (!response.ok) {
        throw new Error('Failed to fetch tags')
      }
      const data = await response.json()
      setTags(data || [])
    } catch (err) {
      setError(err.message)
    }
  }

  useEffect(() => {
    fetchSources()
    fetchTags()
  }, [])

  // Refetch when the active view changes or when the set of integration
  // sources changes (a new integration's tasks must leave the main list).
  // Keyed on the serialized values so a routine refresh that changes
  // nothing does not trigger an extra fetch.
  const sourcesKey = JSON.stringify(sources)
  const integrationsKey = JSON.stringify(integrations)
  useEffect(() => {
    fetchTasks()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, sourcesKey, integrationsKey])

  // If the active tab's integration disappears (hidden or all its tasks
  // removed), fall back to the main list
  useEffect(() => {
    if (activeTab !== 'main' && !visibleIntegrations.some(i => i.source === activeTab)) {
      setActiveTab('main')
    }
  }, [activeTab, visibleIntegrations])

  const createTask = async (taskData, source = 'gui') => {
    try {
      const response = await apiFetch(`${API_BASE}/tasks`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'source': source
        },
        body: JSON.stringify(taskData)
      })
      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.detail || 'Failed to create task')
      }
      const newTask = await response.json()
      await refreshData()
      return newTask
    } catch (err) {
      setError(err.message)
      throw err
    }
  }

  const updateTask = async (taskId, updateData) => {
    try {
      const response = await apiFetch(`${API_BASE}/tasks/${taskId}`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(updateData)
      })
      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.detail || 'Failed to update task')
      }
      // Completing a docker-update-checker task fires a Semaphore job;
      // the backend tells us which one via this header
      const trigger = response.headers.get('X-Semaphore-Trigger')
      if (trigger) {
        showToast(`Deployment triggered: ${trigger}`)
      }
      await refreshData()
      return await response.json()
    } catch (err) {
      setError(err.message)
      throw err
    }
  }

  const deleteTask = async (taskId) => {
    try {
      const response = await apiFetch(`${API_BASE}/tasks/${taskId}`, {
        method: 'DELETE'
      })
      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.detail || 'Failed to delete task')
      }
      await refreshData()
    } catch (err) {
      setError(err.message)
      throw err
    }
  }

  const completeTask = async (taskId) => {
    try {
      const response = await apiFetch(`${API_BASE}/tasks/${taskId}/complete`, {
        method: 'POST'
      })
      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.detail || 'Failed to complete task')
      }
      const trigger = response.headers.get('X-Semaphore-Trigger')
      if (trigger) {
        showToast(`Deployment triggered: ${trigger}`)
      }
      await refreshData()
      return await response.json()
    } catch (err) {
      setError(err.message)
      throw err
    }
  }

  // Unknown identity until /auth/me answers; then gate on it. Legacy
  // anonymous mode (anonymous_admin) runs without sign-in.
  const showLogin =
    needsAuth || (me.checked && !me.authenticated && !me.anonymous_admin)

  if (!me.checked) {
    return null
  }

  if (showLogin) {
    return <Login onSuccess={handleLoginSuccess} />
  }

  return (
    <div className="app">
      <Toast toasts={toasts} onDismiss={dismissToast} />
      {showSetup && (
        <SetupModal onClose={() => setShowSetup(false)} onSuccess={handleSetupDone} />
      )}
      <header className="app-header">
        <div className="header-left">
          <h1 onClick={() => navigate('/')}>taskd</h1>
          {appVersion && <span className="version-badge">v{appVersion}</span>}
        </div>
        <div className="header-actions">
          {me.setup_required && me.anonymous_admin && (
            <button className="setup-cta" onClick={() => setShowSetup(true)}>
              Enable accounts
            </button>
          )}
          {me.user && (
            <span
              className="user-chip"
              title={me.user.display_name || me.user.username}
            >
              {me.user.display_name || me.user.username}
              {me.user.is_admin && <span className="user-chip-role">admin</span>}
            </span>
          )}
          {me.user && (
            <button className="logout-button" onClick={handleLogout}>
              Log out
            </button>
          )}
          <Settings settings={settings} onChange={handleSettingsChange} sources={sources} me={me} />
          <button
            className="theme-toggle"
            onClick={toggleTheme}
            aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
          >
            <span className="theme-toggle-icon">
              {theme === 'light' ? (
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                  <circle cx="12" cy="12" r="5" />
                  <path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42" />
                </svg>
              ) : (
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
                </svg>
              )}
            </span>
          </button>
        </div>
        {error && <div className="error-banner">{error}</div>}
      </header>

      <nav className="view-tabs" aria-label="Task views">
        <button
          className={`view-tab ${activeTab === 'main' && !onOutcomesRoute ? 'active' : ''}`}
          onClick={() => {
            setActiveTab('main')
            navigate('/')
          }}
        >
          Tasks
        </button>
        {visibleIntegrations.map(integration => (
          <button
            key={integration.source}
            className={`view-tab ${activeTab === integration.source && !onOutcomesRoute ? 'active' : ''}`}
            onClick={() => {
              setActiveTab(integration.source)
              navigate('/')
            }}
          >
            {integration.label || integration.source}
          </button>
        ))}
        <button
          className={`view-tab ${onOutcomesRoute ? 'active' : ''}`}
          onClick={() => navigate('/outcomes')}
        >
          Outcomes
        </button>
      </nav>

      <main className="app-main">
        <Routes>
          <Route
            path="/"
            element={
              activeTab === 'main' ? (
                <TaskList
                  tasks={tasks}
                  tags={tags}
                  loading={loading}
                  onCreateTask={createTask}
                  onUpdateTask={updateTask}
                  onDeleteTask={deleteTask}
                  onCompleteTask={completeTask}
                  onRefresh={refreshData}
                  onViewTask={(task) => navigate(`/tasks/${task.id}`)}
                  refreshInterval={settings.refreshInterval}
                />
              ) : (
                <IntegrationView
                  source={activeTab}
                  label={visibleIntegrations.find(i => i.source === activeTab)?.label || activeTab}
                  tasks={tasks}
                  tags={tags}
                  loading={loading}
                  truncated={truncated}
                  onUpdateTask={updateTask}
                  onRefresh={refreshData}
                  onViewTask={(task) => navigate(`/tasks/${task.id}`)}
                  refreshInterval={settings.refreshInterval}
                />
              )
            }
          />
          <Route
            path="/tasks/:taskId"
            element={
              <TaskDetail
                tasks={tasks}
                tags={tags}
                onUpdateTask={updateTask}
                onDeleteTask={deleteTask}
                onCompleteTask={completeTask}
                onNavigateBack={() => navigate('/')}
              />
            }
          />
          <Route
            path="/outcomes"
            element={
              <Outcomes
                onViewOutcome={(id) => navigate(`/outcomes/${id}`)}
                showToast={showToast}
                onTasksChanged={refreshData}
              />
            }
          />
          <Route
            path="/outcomes/:outcomeId"
            element={
              <OutcomeDetail
                onNavigateBack={() => navigate('/outcomes')}
                onViewTask={(taskId) => navigate(`/tasks/${taskId}`)}
                onTasksChanged={refreshData}
                showToast={showToast}
              />
            }
          />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
    </div>
  )
}

export default App
