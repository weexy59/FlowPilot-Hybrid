import { ArrowRight, ClipboardCheck, Download, FileText, Send, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { api, message, useAction, useAuth, useData } from './api'
import { Badge, Button, DataState, Empty, Feedback, Field, Header, Pager, Panel, Table, TextLink, dateTime, shortDate } from './components'

export function readFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('The attachment could not be read.'))
    reader.onload = () => resolve({ name: file.name, data: reader.result.split(',')[1] })
    reader.readAsDataURL(file)
  })
}

export function DynamicForm({ config, onSubmit, initial = {}, correction = false }) {
  const [answers, setAnswers] = useState(() => Object.fromEntries(Object.entries(initial).filter(([, value]) => typeof value !== 'object')))
  const [files, setFiles] = useState({})
  const [fieldErrors, setFieldErrors] = useState({})
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const allowMissing = config.allow_corrections && !correction
  const leaveRange = config.policy?.category === 'leave' ? config.date_ranges?.[0] : null
  const leaveDays = leaveRange && answers[leaveRange[0]] && answers[leaveRange[1]]
    ? (Date.parse(answers[leaveRange[1]]) - Date.parse(answers[leaveRange[0]])) / 86400000 + 1 : null
  function update(key, value) {
    setAnswers(previous => ({ ...previous, [key]: value }))
    setFieldErrors(previous => ({ ...previous, [key]: '' }))
  }
  async function submit(event) {
    event.preventDefault()
    const errors = {}
    for (const field of config.fields) {
      const value = field.type === 'file' ? files[field.name] || initial[field.name] : answers[field.name]
      if (field.required && !allowMissing && (value === undefined || value === '' || value === false)) errors[field.name] = 'This field is required.'
      if (field.type === 'file' && files[field.name]?.size > 1024 * 1024) errors[field.name] = 'Choose a file of up to 1 MB.'
    }
    for (const [start, end] of config.date_ranges || []) {
      if (answers[start] && answers[end] && answers[end] < answers[start]) errors[end] = 'End date must be on or after the start date.'
    }
    setFieldErrors(errors)
    setError('')
    if (Object.keys(errors).length) return
    setBusy(true)
    try {
      const uploads = await Promise.all(Object.entries(files).map(async ([key, file]) => [key, await readFile(file)]))
      await onSubmit({ answers, files: Object.fromEntries(uploads) })
    } catch (failure) {
      setError(failure.response ? message(failure) : failure.message || message(failure))
      setFieldErrors(failure.response?.data?.field_errors || {})
    } finally { setBusy(false) }
  }
  return <form className="form-stack" onSubmit={submit}>
    {config.fields.map(field => {
      const key = field.name
      const label = field.label + (field.required ? ' *' : '')
      const value = answers[key] ?? ''
      const attr = { 'aria-invalid': Boolean(fieldErrors[key]), required: field.required && !allowMissing }
      if (field.type === 'radio') return <fieldset className="radio-group" key={key}><legend>{label}</legend>
        {field.options.map(option => <label className="check" key={option}><input type="radio" name={key} value={option} checked={value === option}
          onChange={() => update(key, option)} {...attr}/>{option}</label>)}{fieldErrors[key] && <small className="field-error">{fieldErrors[key]}</small>}</fieldset>
      if (field.type === 'checkbox') return <div key={key}><label className="check"><input type="checkbox" checked={Boolean(value)} onChange={event => update(key, event.target.checked)} {...attr}/>{label}</label>
        {fieldErrors[key] && <small className="field-error">{fieldErrors[key]}</small>}</div>
      return <Field key={key} label={label} error={fieldErrors[key]} hint={field.type === 'file' ? (initial[key]?.name ? `Current file: ${initial[key].name}` : 'PDF, PNG or JPEG, up to 1 MB.') : undefined}>
        {(id, described) => {
          const common = { id, 'aria-describedby': described, ...attr }
          if (field.type === 'textarea') return <textarea {...common} rows={4} value={value} maxLength={field.max_length} onChange={event => update(key, event.target.value)}/>
          if (field.type === 'select') return <select {...common} value={value} onChange={event => update(key, event.target.value)}><option value="">Choose an option</option>
            {field.options.map(option => <option key={option}>{option}</option>)}</select>
          if (field.type === 'file') return <input {...common} required={attr.required && !initial[key]?.name} type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={event => {
            const file = event.target.files[0]
            setFiles(previous => { const next = { ...previous }; if (file) next[key] = file; else delete next[key]; return next })
            setFieldErrors(previous => ({ ...previous, [key]: '' }))
          }}/>
          return <input {...common} type={field.type} value={value} step={field.type === 'number' ? 'any' : undefined}
            min={field.min ?? undefined} max={field.max ?? undefined} maxLength={field.max_length}
            onChange={event => update(key, event.target.value)}/>
        }}
      </Field>
    })}
    {leaveDays > 0 && <p role="status"><strong>Leave duration</strong> · {leaveDays} calendar {leaveDays === 1 ? 'day' : 'days'}</p>}
    <Feedback value={error ? { type: 'error', text: error } : null}/>
    <div className="actions"><Button type="submit" icon={Send} disabled={busy}>{busy ? 'Submitting…' : correction ? 'Resubmit application' : 'Submit application'}</Button>
      <Button as={Link} to={correction ? '/applications' : '/workflows'} variant="secondary">Cancel</Button></div>
  </form>
}

export function FormPage() {
  const { id } = useParams()
  const state = useData(`/forms/${id}`)
  const navigate = useNavigate()
  return <>
    <Header title={state.data?.form.title || 'New application'} subtitle={state.data?.form.description || 'Complete the fields below to start the workflow.'}
      back={{ to: '/workflows', label: 'Available workflows' }}/>
    <Panel className="form-page card-rose">
      <DataState state={state}>{state.data && <><p className="muted">Fields marked * are required.{state.data.form.allow_corrections ? ' If a required detail is missing, you can submit now and return to make corrections.' : ''}</p>
        <DynamicForm config={state.data.form} onSubmit={async data => {
          const result = await api.post('/forms/submit', { ...data, workflow_id: id, version_id: state.data.version_id })
          navigate(`/applications/${result.application.id}`, { state: { submitted: true } })
        }}/></>}</DataState>
    </Panel>
  </>
}

export function ApplicationList({ history = false }) {
  const [page, setPage] = useState(1)
  const state = useData(`/student/applications?page=${page}&history=${history}`, 7000)
  const rows = state.data?.items || []
  return <>
    <Header title={history ? 'Application history' : 'My applications'} subtitle="Track requests, see decisions and provide missing information."
      actions={<Button as={Link} to="/workflows" icon={FileText}>New application</Button>}/>
    <Panel><DataState state={state} empty={!rows.length} title="No applications yet">
      <Table headers={['Workflow', 'Tracking ID', 'Submitted', 'Status', 'Details']}>
        {rows.map(row => <tr key={row.id}><td><strong>{row.workflow}</strong></td><td><code>{row.id.slice(0, 8)}</code></td>
          <td>{shortDate(row.submitted_at)}</td><td><Badge value={row.status}/></td><td><TextLink to={`/applications/${row.id}`}>{row.status === 'NEEDS_CORRECTION' ? 'Update' : 'View'}</TextLink></td></tr>)}
      </Table>
    </DataState></Panel><Pager data={state.data} onPage={setPage}/>
  </>
}

export function ApplicationAnswers({ application }) {
  const action = useAction()
  async function download(key, name) {
    const file = await action.run(() => api.get(`/applications/${application.id}/files/${key}`, { responseType: 'blob' }))
    if (!file) return
    const url = URL.createObjectURL(file)
    const anchor = document.createElement('a')
    anchor.href = url; anchor.download = name; anchor.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return <><dl className="answer-grid">{application.form.fields.map(field => {
    const value = application.answers[field.name]
    return <div key={field.name}><dt>{field.label}</dt><dd>{value?.name
      ? <Button variant="secondary" icon={Download} disabled={action.busy} onClick={() => download(field.name, value.name)}>{value.name}</Button>
      : typeof value === 'boolean' ? value ? 'Yes' : 'No' : value ?? '—'}</dd></div>
  })}</dl><Feedback value={action.feedback}/></>
}
export function DecisionHistory({ items }) {
  return items.length ? <div className="rows">{items.map((row, index) => <div className="decision-row" key={`${row.stage}-${index}`}>
    <div><strong>{row.stage}</strong>{row.remarks && <p>{row.remarks}</p>}<small>{dateTime(row.decided_at)}</small></div><Badge value={row.decision}/>
  </div>)}</div> : <Empty title="No decisions yet" icon={ClipboardCheck}/>
}

export function ApplicationDetail() {
  const { id } = useParams()
  const location = useLocation()
  const state = useData(`/student/applications/${id}`, 6500)
  const [saved, setSaved] = useState(false)
  const history = useData(`/intelligence/application/${id}`, 10000)
  const row = state.data?.application
  return <>
    <Header title={row?.workflow || 'Application details'} subtitle={row ? `Tracking ID ${row.id}` : undefined} back={{ to: '/applications', label: 'My applications' }}
      actions={row && <Badge value={row.status}/>}/>
    <DataState state={state}>{row && <>
      {location.state?.submitted && !saved && <Feedback value={{ type: 'success', text: 'Application submitted. Use the tracking ID above to find it again.' }}/> }
      {saved && <Feedback value={{ type: 'success', text: 'Correction submitted.' }}/>}
      {row.status === 'NEEDS_CORRECTION' && <Panel title="Update your application" className="form-page card-rose" icon={TriangleAlert}>
        <p>Update the highlighted fields and submit the application for review.</p>
        <ul className="issue-list">{row.analysis?.missing_fields.map(key => <li key={key}>{row.form.fields.find(field => field.name === key)?.label || key} is required.</li>)}
          {Object.entries(row.analysis?.invalid_fields || {}).map(([key, error]) => <li key={key}>{row.form.fields.find(field => field.name === key)?.label || key} · {error}</li>)}</ul>
        <DynamicForm key={row.status} correction config={row.form} initial={row.answers} onSubmit={async data => {
          await api.post(`/student/applications/${id}/resubmit`, data); setSaved(true); state.reload(); history.reload()
        }}/>
      </Panel>}
      <div className="content-columns">
        <Panel title="Submitted information" className="card-rose" subtitle={dateTime(row.submitted_at)}><ApplicationAnswers application={row}/>
          <div className="panel-footer"><TextLink to={`/executions/${row.execution_id}`}>Track execution</TextLink></div>
        </Panel>
        <div className="stack"><Panel title="Decision history"><DecisionHistory items={row.history}/></Panel>
          {history.data?.items.length > 0 && <Panel title="Completeness history" className="card-lilac"><div className="rows">{history.data.items.map((item, index) =>
            <div className="decision-row" key={index}><div><strong>{item.completeness_score}% complete</strong><small>{dateTime(item.created_at)}</small></div><Badge value={item.completeness_status}/></div>)}</div></Panel>}</div>
      </div>
    </>}</DataState>
  </>
}
