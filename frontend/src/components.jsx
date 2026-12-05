import { useEffect, useId, useRef } from 'react'
import { ArrowLeft, ArrowRight, Bell, CircleAlert, Check, ChevronLeft, ChevronRight, GitFork, Layers3, Search, Workflow, X } from 'lucide-react'
import { Link } from 'react-router-dom'

export const titleCase = value => value ? value.toLowerCase().replaceAll('_', ' ').replace(/^./, letter => letter.toUpperCase()) : '—'
export const shortDate = date => date ? new Date(date).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '—'
export const dateTime = date => date ? new Date(date).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '—'
export function duration(seconds) {
  if (seconds == null) return '—'
  if (seconds < 60) return `${seconds}s`
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ${seconds % 60}s`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`
  return `${Math.floor(seconds / 86400)}d ${Math.floor((seconds % 86400) / 3600)}h`
}
export function Brand() {
  return <Link to="/" className="brand"><span className="brand-mark"><Workflow size={20}/></span><span>FlowPilot</span></Link>
}
export function Avatar({ name, className = '' }) {
  return <span className={`avatar ${className}`} aria-hidden="true">{name?.split(' ').slice(0, 2).map(part => part[0]).join('') || 'FP'}</span>
}
export function Button({ as: Component = 'button', children, variant = 'primary', className = '', icon: Icon, ...props }) {
  return <Component className={`button button-${variant} ${className}`} {...(Component === 'button' ? { type: 'button' } : {})} {...props}>{Icon && <Icon size={16} aria-hidden="true"/>}{children}</Component>
}
export function IconButton({ icon: Icon, label, ...props }) {
  return <button type="button" className="icon-button" aria-label={label} title={label} {...props}><Icon size={17} aria-hidden="true"/></button>
}
export function Header({ title, subtitle, actions, back }) {
  return <header className="page-header">
    <div>{back && <Link className="back-link" to={back.to}><ArrowLeft size={15}/>{back.label}</Link>}<h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>
    {actions && <div className="actions">{actions}</div>}
  </header>
}
export function Panel({ title, icon: Icon, action, children, className = '', subtitle }) {
  return <section className={`panel ${className}`}>{title && <div className="panel-head">
    <div><h2>{Icon && <Icon size={17} aria-hidden="true"/>}{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}
  </div>}{children}</section>
}
export function TextLink({ to, children }) {
  return <Link className="text-link" to={to}>{children}<ArrowRight size={14} aria-hidden="true"/></Link>
}
export function Badge({ value, text }) {
  const tone = ['PUBLISHED', 'COMPLETED', 'APPROVED', 'CONFIRMED', 'COMPLETE'].includes(value) ? 'green'
    : ['FAILED', 'REJECTED', 'CRITICAL', 'INCOMPLETE'].includes(value) ? 'coral'
      : ['PENDING', 'WAITING_FOR_APPROVAL', 'NEEDS_CORRECTION', 'WAITING_FOR_INPUT', 'HIGH', 'NEEDS_REVIEW'].includes(value) ? 'yellow'
        : ['RUNNING', 'WAITING_FOR_DELAY', 'MEDIUM'].includes(value) ? 'teal' : 'mauve'
  return <span className={`badge badge-${tone}`}><i/>{text || titleCase(value)}</span>
}
export function Stat({ label, value, icon: Icon, tone = 'mauve', detail }) {
  return <div className={`stat stat-${tone}`}><span className="tile-icon">{Icon && <Icon size={18}/>}</span><div><span>{label}</span><strong>{value ?? '—'}</strong>{detail && <small>{detail}</small>}</div></div>
}
export function Empty({ title = 'Nothing here yet', text, action, icon: Icon = Layers3 }) {
  return <div className="empty"><span className="tile-icon"><Icon size={22}/></span><strong>{title}</strong>{text && <p>{text}</p>}{action}</div>
}
export function Loading() {
  return <div className="skeletons" role="status" aria-label="Loading"><i/><i/><i/></div>
}
export function Feedback({ value }) {
  if (!value) return null
  const Icon = value.type === 'success' ? Check : CircleAlert
  return <div role={value.type === 'error' ? 'alert' : 'status'} className={`feedback ${value.type || 'info'}`}><Icon size={16}/><span>{value.text}</span></div>
}
export function DataState({ state, children, title, empty = false }) {
  if (state.loading) return <Loading/>
  if (state.error && !state.data) return <Feedback value={{ type: 'error', text: state.error }}/>
  return <>{state.error && <Feedback value={{ type: 'error', text: state.error }}/>}
    {empty ? <Empty title={title}/> : children}</>
}
export function SearchBar({ value, onChange, placeholder = 'Search workflows' }) {
  return <label className="search"><Search size={16}/><input type="search" aria-label={placeholder} placeholder={placeholder} value={value} onChange={event => onChange(event.target.value)}/></label>
}
export function Tabs({ values, active, onChange }) {
  return <div className="tabs" role="group" aria-label="Filter">{values.map(item =>
    <button type="button" key={item.value} aria-pressed={item.value === active} onClick={() => onChange(item.value)}>{item.label}</button>
  )}</div>
}
export function Pager({ data, onPage }) {
  if (!data || data.pages < 2) return null
  return <div className="pager"><IconButton icon={ChevronLeft} label="Previous page" disabled={data.page <= 1} onClick={() => onPage(data.page - 1)}/>
    <span>Page {data.page} of {data.pages}</span><IconButton icon={ChevronRight} label="Next page" disabled={data.page >= data.pages} onClick={() => onPage(data.page + 1)}/></div>
}
export function Field({ label, hint, error, children, ...props }) {
  const id = useId()
  const described = error || hint ? `${id}-description` : undefined
  return <div className="field"><label htmlFor={id}>{label}</label>
    {children ? children(id, described) : <input id={id} aria-describedby={described} aria-invalid={Boolean(error)} {...props}/>}
    {error || hint ? <small id={described} className={error ? 'field-error' : ''}>{error || hint}</small> : null}
  </div>
}
export function SelectField({ label, options, ...props }) {
  return <Field label={label}>{id => <select id={id} {...props}>{options.map(item =>
    typeof item === 'string' ? <option key={item}>{item}</option> : <option key={item.value} value={item.value}>{item.label}</option>
  )}</select>}</Field>
}
export function TextArea({ label, hint, ...props }) {
  return <Field label={label} hint={hint}>{(id, description) => <textarea id={id} aria-describedby={description} {...props}/>}</Field>
}
export function Dialog({ title, children, onClose, wide = false }) {
  const ref = useRef(null)
  const heading = useId()
  useEffect(() => {
    const dialog = ref.current
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return <dialog ref={ref} aria-labelledby={heading} className={wide ? 'dialog wide' : 'dialog'} onCancel={event => { event.preventDefault(); onClose() }}>
    <div className="panel-head"><h2 id={heading}>{title}</h2><IconButton icon={X} label="Close dialog" onClick={onClose}/></div>
    {children}
  </dialog>
}
export function Confirm({ title, children, label, busy, onClose, onConfirm, feedback }) {
  return <Dialog title={title} onClose={onClose}><p>{children}</p><Feedback value={feedback}/><div className="actions dialog-actions">
    <Button variant="secondary" onClick={onClose}>Keep it</Button><Button variant="danger" disabled={busy} onClick={onConfirm}>{label}</Button></div></Dialog>
}
export function Ring({ percent, label }) {
  const circle = 2 * Math.PI * 43
  return <div className="progress-ring" title={label}><svg viewBox="0 0 112 112" aria-hidden="true">
    <circle cx="56" cy="56" r="43" className="ring-track"/><circle cx="56" cy="56" r="43" className="ring-value"
      strokeDasharray={circle} strokeDashoffset={circle * (1 - percent / 100)}/>
  </svg><div><strong>{percent}%</strong><small>{label}</small></div></div>
}
export function RowIcon({ icon: Icon = GitFork, tone = 'mauve' }) {
  return <span className={`row-icon tone-${tone}`}><Icon size={17} aria-hidden="true"/></span>
}
export function NotificationItem({ item, onRead }) {
  return <div className={`notification-item ${item.is_read ? '' : 'unread'}`}>
    <RowIcon icon={Bell}/><div><strong>{item.title}</strong><p>{item.message}</p><small>{dateTime(item.created_at)}</small></div>
    <div className="actions">{item.execution_id && <TextLink to={`/executions/${item.execution_id}`}>Execution</TextLink>}
      {!item.is_read && onRead && <Button variant="secondary" onClick={() => onRead(item.id)}>Mark read</Button>}</div>
  </div>
}
export function Table({ headers, children }) {
  return <div className="table-scroll" tabIndex={0} role="region" aria-label="Data table"><table><thead><tr>{headers.map(label => <th key={label} scope="col">{label}</th>)}</tr></thead><tbody>{children}</tbody></table></div>
}
