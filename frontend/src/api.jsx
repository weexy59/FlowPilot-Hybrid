import axios from 'axios'
import { createContext, useCallback, useContext, useEffect, useState } from 'react'

export const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || '/api', timeout: 85000 })
export const dashboardPath = role => `/overview/${role.toLowerCase()}`
api.interceptors.request.use(config => {
  const token = sessionStorage.getItem('flowpilot-token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})
api.interceptors.response.use(response => response.data, error => {
  const token = sessionStorage.getItem('flowpilot-token')
  if (error.response?.status === 401 && token && error.config?.url !== '/auth/login'
      && error.config?.headers?.Authorization === `Bearer ${token}`) {
    sessionStorage.removeItem('flowpilot-token')
    window.dispatchEvent(new CustomEvent('flowpilot-session-ended', { detail: error.response.data?.error }))
  }
  return Promise.reject(error)
})

export function message(error) {
  const body = error.response?.data
  return body?.error || body?.errors?.join(' ') || (error.response ? 'The request could not be completed.' : 'Could not reach FlowPilot. Check your connection and try again.')
}

const Session = createContext(null)
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(Boolean(sessionStorage.getItem('flowpilot-token')))
  const [sessionMessage, setSessionMessage] = useState('')
  const [sessionError, setSessionError] = useState('')
  const logout = useCallback(() => {
    sessionStorage.removeItem('flowpilot-token')
    setUser(null)
    setSessionError('')
    setSessionMessage('')
    setLoading(false)
  }, [])
  const restore = useCallback(async () => {
    const token = sessionStorage.getItem('flowpilot-token')
    if (!token) return
    setLoading(true)
    setSessionError('')
    try {
      const result = await api.get('/auth/me')
      if (sessionStorage.getItem('flowpilot-token') === token) setUser(result.user)
    } catch (error) {
      if (sessionStorage.getItem('flowpilot-token') === token) setSessionError(message(error))
    } finally {
      setLoading(false)
    }
  }, [])
  useEffect(() => {
    function sessionEnded(event) {
      logout()
      setSessionMessage(event.detail || 'Sign in to continue.')
    }
    window.addEventListener('flowpilot-session-ended', sessionEnded)
    restore()
    return () => window.removeEventListener('flowpilot-session-ended', sessionEnded)
  }, [logout, restore])
  async function login(credentials) {
    const result = await api.post('/auth/login', credentials)
    sessionStorage.setItem('flowpilot-token', result.token)
    setSessionMessage('')
    setSessionError('')
    setUser(result.user)
    return result.user
  }
  return <Session.Provider value={{ user, loading, login, logout, restore, sessionMessage, sessionError }}>{children}</Session.Provider>
}

export const useAuth = () => useContext(Session)

export function useData(url, interval = 0) {
  const [result, setResult] = useState({ url, data: null, error: '', loading: Boolean(url) })
  const [revision, setRevision] = useState(0)
  const reload = useCallback(() => setRevision(value => value + 1), [])
  useEffect(() => {
    if (!url) return
    let current = true
    let inFlight = false
    async function fetchData() {
      if (inFlight) return
      inFlight = true
      try {
        const data = await api.get(url)
        if (current) setResult({ url, data, error: '', loading: false })
      } catch (error) {
        if (current) setResult(previous => ({ url, data: previous.url === url ? previous.data : null, error: message(error), loading: false }))
      } finally {
        inFlight = false
      }
    }
    fetchData()
    const timer = interval ? window.setInterval(fetchData, interval) : null
    return () => {
      current = false
      if (timer) window.clearInterval(timer)
    }
  }, [url, revision, interval])
  return { ...(result.url === url ? result : { data: null, loading: Boolean(url), error: '' }), reload }
}

export function useAction() {
  const [busy, setBusy] = useState(false)
  const [feedback, setFeedback] = useState(null)
  async function run(action, success) {
    setBusy(true)
    setFeedback(null)
    try {
      const data = await action()
      if (success) setFeedback({ text: success, type: 'success' })
      return data
    } catch (error) {
      setFeedback({ text: message(error), type: 'error' })
      return null
    } finally {
      setBusy(false)
    }
  }
  return { busy, feedback, run, setFeedback }
}
