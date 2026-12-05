import { useEffect, useRef, useState } from 'react'
import { Activity, Bell, BookOpen, Boxes, ChevronDown, CircleUserRound, ClipboardCheck, FileText, GitBranch, History, LayoutDashboard, LogOut, Menu, Search, Settings, Sparkles, UsersRound, X, ChartNoAxesCombined } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { dashboardPath, useAuth, useData } from './api'
import { Avatar, Brand, IconButton, titleCase } from './components'

const admin = [
  ['Workspace', [['Overview', '/overview', LayoutDashboard], ['Workflows', '/workflows', Boxes], ['AI Builder', '/builder', Sparkles], ['Visual Editor', '/editor', GitBranch], ['Templates', '/templates', BookOpen]]],
  ['Operations', [['Executions', '/executions', Activity], ['Approvals', '/approvals', ClipboardCheck], ['Analytics', '/analytics', ChartNoAxesCombined], ['AI & ML Intelligence', '/hybrid', Sparkles], ['Notifications', '/notifications', Bell], ['Assistant', '/assistant', CircleUserRound]]],
  ['Administration', [['User Management', '/users', UsersRound], ['Settings', '/profile', Settings]]],
]
const faculty = [
  ['Workspace', [['Overview', '/overview', LayoutDashboard], ['Pending Approvals', '/approvals', ClipboardCheck], ['Approval History', '/approval-history', History]]],
  ['Account', [['Notifications', '/notifications', Bell], ['Assistant', '/assistant', CircleUserRound], ['Profile', '/profile', CircleUserRound]]],
]
const student = [
  ['Workspace', [['Overview', '/overview', LayoutDashboard], ['Available Workflows', '/workflows', Boxes], ['My Applications', '/applications', FileText], ['Application History', '/application-history', History]]],
  ['Account', [['Notifications', '/notifications', Bell], ['Assistant', '/assistant', CircleUserRound], ['Profile', '/profile', CircleUserRound]]],
]
const roleLabel = { ADMIN: 'Administrator', FACULTY: 'Faculty reviewer', HOD: 'Head of Department', STUDENT: 'Student requester' }

export function Shell() {
  const { user, logout } = useAuth()
  const [drawer, setDrawer] = useState(false)
  const sidebar = useRef(null)
  const [search, setSearch] = useState('')
  const location = useLocation()
  const navigate = useNavigate()
  const notifications = useData('/notifications?per_page=1', 12000)
  const reviewer = ['FACULTY', 'HOD'].includes(user.role)
  const links = user.role === 'ADMIN' ? admin : reviewer ? faculty : student
  const active = links.flatMap(group => group[1]).find(item => location.pathname === item[1] || location.pathname.startsWith(`${item[1]}/`))
  useEffect(() => setDrawer(false), [location.pathname])
  useEffect(() => {
    if (!drawer) return
    const previous = document.activeElement
    sidebar.current.querySelector('button[aria-label="Close menu"]')?.focus()
    function handleKey(event) {
      if (event.key === 'Escape') setDrawer(false)
      if (event.key !== 'Tab') return
      const controls = [...sidebar.current.querySelectorAll('a[href], button:not([disabled])')].filter(element => element.getClientRects().length)
      const first = controls[0]
      const last = controls.at(-1)
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus() }
      if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus() }
    }
    document.addEventListener('keydown', handleKey)
    return () => { document.removeEventListener('keydown', handleKey); previous?.focus() }
  }, [drawer])
  return <div className="app-shell">
    <a className="skip-link" href="#main">Skip to content</a>
    {drawer && <button type="button" className="drawer-shade" aria-label="Close navigation" onClick={() => setDrawer(false)}/>}
    <aside ref={sidebar} className={`sidebar ${drawer ? 'drawer-open' : ''}`} aria-label="Main navigation">
      <div className="sidebar-brand"><Brand/><span className="mobile-only"><IconButton icon={X} label="Close menu" onClick={() => setDrawer(false)}/></span></div>
      <Link className="user-profile" to="/profile"><Avatar name={user.name}/><span><strong>{user.name}</strong><small>{roleLabel[user.role]}</small></span><ChevronDown size={13}/></Link>
      <nav>{links.map(([label, items]) => <div className="nav-group" key={label}><p>{label}</p>{items.map(([name, url, Icon]) =>
        <NavLink key={url} to={url === '/overview' ? dashboardPath(user.role) : url} end={url === '/overview'}><Icon size={17}/>{name}</NavLink>
      )}</div>)}</nav>
      <div className="sidebar-foot"><button type="button" onClick={logout}><LogOut size={17}/> Sign out</button></div>
    </aside>
    <div className="workspace">
      <div className="topbar"><div className="breadcrumbs"><span className="mobile-only"><IconButton icon={Menu} label="Open navigation" onClick={() => setDrawer(true)}/></span>
        <span className="crumb-home">Workspace</span><span className="crumb-separator">/</span><strong>{active?.[0] || 'Details'}</strong></div>
        <div className="top-actions">
          {!reviewer && <form className="top-search search" onSubmit={event => { event.preventDefault(); navigate(`/workflows?q=${encodeURIComponent(search.trim())}`) }}>
            <Search size={16}/><input type="search" aria-label="Find a workflow" placeholder="Find a workflow..." value={search} onChange={event => setSearch(event.target.value)}/>
          </form>}
          <Link to="/notifications" className="icon-button notification-shortcut" aria-label={`Notifications, ${notifications.data?.unread || 0} unread`}><Bell size={17}/>{notifications.data?.unread > 0 && <i/>}</Link>
          <Link to="/profile" className="top-avatar" aria-label="Your profile"><Avatar name={user.name}/></Link>
        </div>
      </div>
      <main id="main" tabIndex={-1}><Outlet/></main>
    </div>
  </div>
}
