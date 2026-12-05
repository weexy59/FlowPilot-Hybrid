import { Suspense, lazy } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom'
import { AccountError } from './route-errors'
import { AssistantPage, HybridDashboard } from './hybrid'
import { AuthProvider, useAuth } from './api'
import { AuthPage, Landing, Notifications, Profile, Users } from './account'
import { ApplicationDetail, ApplicationList, FormPage } from './applications'
import { ApprovalDetail, Approvals } from './approvals'
import { Loading } from './components'
import { Builder, Library, Templates } from './library'
import { ExecutionDetail, ExecutionList } from './monitor'
import { Shell } from './shell'
import './style.css'

const Dashboard = lazy(() => import('./dashboard').then(module => ({ default: module.Dashboard })))
const Analytics = lazy(() => import('./analytics').then(module => ({ default: module.Analytics })))
const IntelligenceAnalytics = lazy(() => import('./analytics').then(module => ({ default: module.IntelligenceAnalytics })))
const Editor = lazy(() => import('./editor').then(module => ({ default: module.Editor })))

function Protected({ roles }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="app-shell session-loading"><Loading/></div>
  if (!user) return <Navigate to="/login" replace/>
  if (roles && !roles.includes(user.role)) return <Navigate to="/overview" replace/>
  return <Outlet/>
}

function App() {
  return <BrowserRouter><AuthProvider><Suspense fallback={<Loading/>}><Routes>
    <Route path="/" element={<Landing/>}/>
    <Route path="/login" element={<AuthPage/>}/>
    <Route path="/register" element={<AuthPage register/>}/>
    <Route element={<Protected/>}>
      <Route element={<Shell/>}>
        <Route path="/overview" element={<Dashboard/>}/>
        <Route path="/assistant" element={<AssistantPage/>}/>
        <Route path="/notifications" element={<Notifications/>}/>
        <Route path="/profile" element={<Profile/>}/>
        <Route path="/executions/:id" element={<ExecutionDetail/>}/>
        <Route element={<Protected roles={['ADMIN', 'STUDENT']}/>}>
          <Route path="/workflows" element={<Library/>}/>
        </Route>
        <Route element={<Protected roles={['ADMIN','FACULTY']}/>}>
          <Route path="/approvals" element={<Approvals key="pending"/>}/>
          <Route path="/approval-history" element={<Approvals key="history" history/>}/>
          <Route path="/approvals/:id" element={<ApprovalDetail/>}/>
        </Route>
        <Route element={<Protected roles={['STUDENT']}/>}>
          <Route path="/forms/:id" element={<FormPage/>}/>
          <Route path="/applications" element={<ApplicationList key="applications"/>}/>
          <Route path="/application-history" element={<ApplicationList key="history" history/>}/>
          <Route path="/applications/:id" element={<ApplicationDetail/>}/>
        </Route>
        <Route element={<Protected roles={['ADMIN']}/>}>
          <Route path="/builder" element={<Builder/>}/>
          <Route path="/editor" element={<Editor/>}/>
          <Route path="/editor/:id" element={<Editor/>}/>
          <Route path="/templates" element={<Templates/>}/>
          <Route path="/executions" element={<ExecutionList/>}/>
          <Route path="/analytics" element={<Analytics/>}/>
          <Route path="/hybrid" element={<HybridDashboard/>}/>
          <Route path="/intelligence" element={<IntelligenceAnalytics/>}/>
          <Route path="/users" element={<Users/>}/>
        </Route>
      </Route>
    </Route>
    <Route path="*" element={<AccountError/>}/>
  </Routes></Suspense></AuthProvider></BrowserRouter>
}
createRoot(document.getElementById('root')).render(<App/>)
