import { ArrowRight, Bell, Check, ClipboardCheck, Eye, EyeOff, GitBranch, GraduationCap, Landmark, LogOut, Play, Plus, ShieldCheck, Sparkles, Workflow } from 'lucide-react'
import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { api, dashboardPath, useAction, useAuth, useData } from './api'
import { Avatar, Badge, Brand, Button, DataState, Feedback, Field, Header, IconButton, Loading, NotificationItem, Pager, Panel, RowIcon, SelectField, Table } from './components'

const roles = [
  { value: 'ADMIN', label: 'Admin', icon: ShieldCheck, description: 'Manage workflows, accounts and system settings.' },
  { value: 'STUDENT', label: 'Student', icon: GraduationCap, description: 'Submit applications, track requests and see feedback.' },
  { value: 'FACULTY', label: 'Faculty', icon: ClipboardCheck, description: 'Review assigned applications and record recommendations.' },
  { value: 'HOD', label: 'HOD', icon: Landmark, description: 'Review faculty recommendations and make department decisions.' },
]
const roleNames = { ADMIN: 'Administrator', STUDENT: 'Student requester', FACULTY: 'Faculty reviewer', HOD: 'Head of Department' }

export function Landing() {
  const { user } = useAuth()
  return <div className="public-shell">
    <nav className="public-nav"><Brand/><div className="actions">
      <Button as={Link} to={user ? '/overview' : '/login'} variant="secondary">{user ? 'Workspace' : 'Log in'}</Button>
      {!user && <Button as={Link} to="/register" icon={ArrowRight}>Get started</Button>}
    </div></nav>
    <section className="landing-hero">
      <div><h1>Describe it.<br/>Build it.<br/><em>Automate it.</em></h1>
        <p>Turn everyday processes into workflows your team can run. Collect applications, route them for human review, and follow every decision in one place.</p>
        <div className="actions"><Button as={Link} to={user ? '/overview' : '/register'} icon={ArrowRight}>Get started</Button><Button as="a" href="#how-it-works" variant="secondary" icon={Play}>How it works</Button></div>
      </div>
      <div className="hero-preview" aria-label="Example of a leave approval workflow">
        <div className="preview-title"><span className="brand-mark"><Workflow size={19}/></span><div><strong>Student leave approval</strong><small>Example workflow</small></div><Badge value="PUBLISHED"/></div>
        <div className="preview-flow">
          {[[Sparkles, 'Describe the process', 'Intake fields and review steps', 'mauve'], [ClipboardCheck, 'Faculty review', 'Wait for an assigned reviewer', 'yellow'], [Bell, 'Notify the requester', 'Send the decision in FlowPilot', 'green']].map(([Icon, title, detail, tone]) =>
            <div className="preview-step" key={title}><RowIcon icon={Icon} tone={tone}/><span><strong>{title}</strong><small>{detail}</small></span><Check size={16}/></div>)}
        </div>
      </div>
    </section>
    <section id="how-it-works" className="landing-features"><h2>How it works</h2><div className="workflow-grid">
      {[[Sparkles, 'Describe the process', 'Groq turns plain-language instructions into a validated workflow draft.'],
        [GitBranch, 'Make it your own', 'Use the visual editor to change forms, approval steps, conditions and notifications.'],
        [ClipboardCheck, 'Run and track it', 'Publish the workflow, collect applications and follow each run as people make decisions.']].map(([Icon, title, text]) =>
        <Panel key={title} title={title} icon={Icon} className="card-rose"><p>{text}</p></Panel>)}
    </div></section>
    <footer className="public-footer"><Brand/><Link to="/login">Sign in to your workspace</Link></footer>
  </div>
}

export function AuthPage({ register = false }) {
  const { user, loading, login, sessionMessage } = useAuth()
  const action = useAction()
  const navigate = useNavigate()
  const [values, setValues] = useState({ name: '', email: '', password: '', department: '' })
  const [show, setShow] = useState(false)
  const [role, setRole] = useState('')
  if (loading) return <div className="session-loading"><Loading/></div>
  if (user) return <Navigate to={dashboardPath(user.role)} replace/>
  const change = key => event => setValues({ ...values, [key]: event.target.value })
  async function submit(event) {
    event.preventDefault()
    const account = await action.run(async () => {
      if (register) await api.post('/auth/register', values)
      return login({ email: values.email.trim(), password: values.password, role: register ? 'STUDENT' : role })
    })
    if (account) navigate(dashboardPath(account.role), { replace: true })
  }
  return <div className="public-shell auth-shell"><nav className="public-nav"><Brand/><Button as={Link} to="/" variant="secondary">Home</Button></nav>
    <div className="auth-grid">
      <div className="auth-intro"><span className="brand-mark"><Workflow size={28}/></span><h1>Your processes,<br/>in one workspace.</h1>
        <p>Submit requests, manage approvals and keep every workflow moving.</p></div>
      <Panel className="auth-panel" title={register ? 'Create a requester account' : 'Welcome back'} subtitle={register ? 'Register to submit and track applications.' : 'Sign in to your FlowPilot workspace.'}>
        <form className="form-stack" onSubmit={submit}>
          {!register && <fieldset className="login-roles" disabled={action.busy}>
            <legend>Login as</legend>
            <div className="login-role-grid">{roles.map(({ value, label, icon: Icon, description }) =>
              <label className="login-role" key={value}>
                <input type="radio" name="login-role" value={value} checked={role === value} required
                  aria-label={label} aria-describedby={`login-role-${value}`}
                  onChange={() => { setRole(value); action.setFeedback(null) }}/>
                <Icon size={19} aria-hidden="true"/><strong>{label}</strong>
                <small id={`login-role-${value}`}>{description}</small>
              </label>)}</div>
          </fieldset>}
          {register && <><Field label="Full name" value={values.name} onChange={change('name')} autoComplete="name" required maxLength={100}/>
            <Field label="Department (optional)" value={values.department} onChange={change('department')} maxLength={80}/></>}
          <Field label="Email address" type="email" value={values.email} onChange={change('email')} autoComplete="email" required maxLength={254}/>
          <Field label="Password" hint={register ? 'Use at least 10 characters.' : undefined}>{(id, described) =>
            <div className="password-field"><input id={id} aria-describedby={described} type={show ? 'text' : 'password'} value={values.password} onChange={change('password')}
              minLength={register ? 10 : undefined} maxLength={128} required autoComplete={register ? 'new-password' : 'current-password'}/>
              <IconButton icon={show ? EyeOff : Eye} label={show ? 'Hide password' : 'Show password'} onClick={() => setShow(!show)}/></div>}</Field>
          <Feedback value={action.feedback || (!register && sessionMessage ? { text: sessionMessage, type: 'error' } : null)}/>
          <Button type="submit" disabled={action.busy}>{action.busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}<ArrowRight size={16}/></Button>
        </form>
        <p className="auth-switch">{register ? 'Already have an account?' : 'New to FlowPilot?'} <Link to={register ? '/login' : '/register'}>{register ? 'Sign in' : 'Create an account'}</Link></p>
      </Panel>
    </div>
  </div>
}

export function Notifications() {
  const [page, setPage] = useState(1)
  const state = useData(`/notifications?page=${page}`, 6500)
  const action = useAction()
  async function read(id) {
    const result = await action.run(() => api.patch(`/notifications/${id}/read`))
    if (result) state.reload()
  }
  return <>
    <Header title="Notifications" subtitle={state.data ? `${state.data.unread} unread` : 'Updates for your workflows and applications.'}/>
    <Feedback value={action.feedback}/>
    <Panel className="card-rose"><DataState state={state} empty={!state.data?.items.length} title="You’re all caught up">
      {state.data?.items.map(item => <NotificationItem key={item.id} item={item} onRead={read}/>)}
    </DataState></Panel><Pager data={state.data} onPage={setPage}/>
  </>
}

export function Profile() {
  const { user, logout } = useAuth()
  return <><Header title={user.role === 'ADMIN' ? 'Settings' : 'Profile'} subtitle="View your FlowPilot account and access level."/>
    <Panel className="profile-panel card-rose"><div className="profile-title"><Avatar name={user.name}/><div><h2>{user.name}</h2><p>{user.email}</p></div></div>
      <dl className="answer-grid"><div><dt>Role</dt><dd>{roleNames[user.role]}</dd></div>
        <div><dt>Department</dt><dd>{user.department || '—'}</dd></div></dl>
      <Button icon={LogOut} variant="secondary" onClick={logout}>Sign out</Button>
    </Panel></>
}
export function Users() {
  const { user } = useAuth()
  const state = useData('/users')
  const action = useAction()
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState(null)
  const [values, setValues] = useState({ name: '', email: '', password: '', department: '', role: 'FACULTY' })
  const options = roles.map(({ value, label }) => ({ value, label }))
  const update = key => event => setValues({ ...values, [key]: event.target.value })
  async function save(event) {
    event.preventDefault()
    const result = await action.run(() => api.post('/users', values), 'Account created.')
    if (result) { setAdding(false); state.reload(); setValues({ name: '', email: '', password: '', department: '', role: 'FACULTY' }) }
  }
  async function patch(id, data) {
    const result = await action.run(() => api.patch(`/users/${id}`, data), 'Account updated.')
    if (result) state.reload()
    return result
  }
  return <>
    <Header title="User management" subtitle="Manage account roles and review assignments." actions={<Button icon={Plus} onClick={() => setAdding(!adding)}>{adding ? 'Close form' : 'Add user'}</Button>}/>
    <Feedback value={action.feedback}/>
    {adding && <Panel title="New account" className="form-page card-lilac"><form className="form-stack" onSubmit={save}><div className="two-fields">
      <Field label="Name" value={values.name} onChange={update('name')} required/><Field label="Email" type="email" value={values.email} onChange={update('email')} required/>
      <Field label="Temporary password" type="password" value={values.password} onChange={update('password')} minLength={10} required/>
      <Field label="Department" value={values.department} onChange={update('department')} maxLength={80} required={['FACULTY', 'HOD'].includes(values.role)}/>
      <SelectField label="Role" options={options} value={values.role} onChange={update('role')}/></div><Button type="submit" disabled={action.busy}>Create user</Button>
    </form></Panel>}
    {editing && <Panel title={`Edit ${editing.name}`} className="form-page card-lilac">
      <form className="form-stack" onSubmit={async event => {
        event.preventDefault()
        const { id, role, department } = editing
        if (await patch(id, { role, department })) setEditing(null)
      }}>
        <div className="two-fields">
          <SelectField label="Role" options={options} value={editing.role} onChange={event => setEditing({ ...editing, role: event.target.value })}/>
          <Field label="Department" value={editing.department} maxLength={80} onChange={event => setEditing({ ...editing, department: event.target.value })}/>
        </div>
        <div className="actions"><Button type="submit" disabled={action.busy}>Save changes</Button>
          <Button variant="secondary" type="button" onClick={() => setEditing(null)}>Cancel</Button></div>
      </form>
    </Panel>}
    <Panel><DataState state={state} empty={!state.data?.items.length}><Table headers={['Account', 'Department', 'Role', 'Status', 'Access']}>
      {state.data?.items.map(row => <tr key={row.id}><td><div className="person-cell"><Avatar name={row.name}/><span><strong>{row.name}</strong><small>{row.email}</small></span></div></td>
        <td>{row.department || '—'}</td><td>{roleNames[row.role]}</td>
        <td><Badge value={row.active ? 'PUBLISHED' : 'ARCHIVED'} text={row.active ? 'Active' : 'Disabled'}/></td>
        <td><div className="actions">
          <Button variant="secondary" disabled={action.busy || row.id === user.id} onClick={() => setEditing(row)}>Edit</Button>
          <Button variant="secondary" disabled={action.busy || row.id === user.id} onClick={() => patch(row.id, { active: !row.active })}>{row.active ? 'Disable' : 'Enable'}</Button>
        </div></td></tr>)}
    </Table></DataState></Panel>
  </>
}
