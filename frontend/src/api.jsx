import axios from 'axios'
import { createContext, useCallback, useContext, useEffect, useState } from 'react'

export const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || '/api', timeout: 85000 })
api.interceptors.request.use(config => {
  const token = sessionStorage.getItem('flowpilot-token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})
api.interceptors.response.use(response => response.data, error => {
  if (error.response?.status === 401 && sessionStorage.getItem('flowpilot-token')) {
    sessionStorage.removeItem('flowpilot-token')
    window.dispatchEvent(new Event('flowpilot-session-ended'))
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
  const logout = useCallback(() => {
    sessionStorage.removeItem('flowpilot-token')
    setUser(null)
  }, [])
  useEffect(() => {
    if (sessionStorage.getItem('flowpilot-token')) {
      api.get('/auth/me').then(result => setUser(result.user)).catch(logout).finally(() => setLoading(false))
    }
    window.addEventListener('flowpilot-session-ended', logout)
    return () => window.removeEventListener('flowpilot-session-ended', logout)
  }, [logout])
  async function login(credentials) {
    const result = await api.post('/auth/login', credentials)
    sessionStorage.setItem('flowpilot-token', result.token)
    setUser(result.user)
  }
  return <Session.Provider value={{ user, loading, login, logout }}>{children}</Session.Provider>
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
