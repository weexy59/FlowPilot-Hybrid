import { Check, ClipboardCheck, Sparkles, X } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, useAction, useAuth, useData } from './api'
import { ApplicationAnswers, DecisionHistory } from './applications'
import { Avatar, Badge, Button, DataState, Feedback, Header, Pager, Panel, SelectField, Table, Tabs, TextArea, TextLink, dateTime, titleCase } from './components'

const priorityOrder = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 }
export function Approvals({ history = false }) {
  const { user } = useAuth()
  const admin = user.role === 'ADMIN'
  const [filter, setFilter] = useState(history ? 'REVIEWED' : 'PENDING')
  const [priority, setPriority] = useState('')
  const [page, setPage] = useState(1)
  const state = useData(`/approvals?decision=${filter}&priority=${priority}&page=${page}`, 6500)
  const rows = state.data?.items || []
  const tabs = (history ? ['REVIEWED', 'APPROVED', 'REJECTED'] : admin ? ['PENDING', 'APPROVED', 'REJECTED', ''] : ['PENDING'])
    .map(value => ({ value, label: value === 'REVIEWED' ? 'All reviewed' : value ? titleCase(value) : 'All approvals' }))
  return <>
    <Header title={history ? 'Approval history' : admin ? 'Approvals' : 'Pending approvals'} subtitle="Review assigned applications and record decisions."/>
    <div className="filter-bar"><Tabs values={tabs} active={filter} onChange={value => { setFilter(value); setPage(1) }}/>
      {!history && <SelectField label="Review priority" value={priority} options={[{ value: '', label: 'All priorities' }, ...Object.keys(priorityOrder).map(value => ({ value, label: titleCase(value) })),
        { value: 'INCOMPLETE', label: 'Incomplete' }, { value: 'REVIEW', label: 'Requires manual review' }]} onChange={event => { setPriority(event.target.value); setPage(1) }}/>}</div>
    <Panel className="card-rose"><DataState state={state} empty={!rows.length} title="No matching approvals">
      <Table headers={['Requester', 'Workflow', 'Received', 'Completeness', 'ML priority', 'Decision', 'Details']}>
        {rows.map(row => <tr key={row.id}><td><div className="person-cell"><Avatar name={row.student}/><span><strong>{row.student}</strong><small>{row.department || '—'}</small></span></div></td>
          <td><strong>{row.workflow}</strong><small>{row.assigned_to}</small></td><td>{dateTime(row.created_at)}</td>
          <td>{row.analysis && <>{row.analysis.completeness_score}%<small>{titleCase(row.analysis.completeness_status)}</small></>}</td>
          <td>{row.analysis?.predicted_priority ? <Badge value={row.analysis.predicted_priority}/> : 'Unavailable'}
            {row.human_priority && <small>Human priority · {titleCase(row.human_priority)}</small>}
            {row.analysis?.requires_review && <small>Manual review</small>}</td>
          <td><Badge value={row.decision}/></td><td><TextLink to={`/approvals/${row.id}`}>Open</TextLink></td></tr>)}
      </Table></DataState></Panel><Pager data={state.data} onPage={setPage}/>
  </>
}

export function IntelligenceSummary({ analysis }) {
  if (!analysis) return <p className="muted">No analysis is available for this application yet.</p>
  return <>
    <div className="intel-summary">
      <div><small>Completeness</small><strong>{analysis.completeness_score}%</strong><Badge value={analysis.completeness_status}/></div>
      <div><small>ML prediction</small><strong>{titleCase(analysis.predicted_priority) === '—' ? 'Unavailable' : titleCase(analysis.predicted_priority)}</strong>
        {analysis.prediction_confidence != null && <small>{Math.round(analysis.prediction_confidence * 100)}% estimated confidence</small>}</div>
      <div><small>Rule-based priority</small><strong>{analysis.priority_score}/100</strong><Badge value={analysis.rule_priority}/></div>
    </div>
    <p><strong>{analysis.recommended_action}</strong></p>
    {analysis.explanation.length > 0 && <ul className="issue-list">{analysis.explanation.map(reason => <li key={reason}>{reason}</li>)}</ul>}
    {!!analysis.missing_fields?.length && <p>Missing fields · {analysis.missing_fields.join(', ')}</p>}
    {!!analysis.missing_documents?.length && <p>Missing documents · {analysis.missing_documents.join(', ')}</p>}
    {!!Object.keys(analysis.invalid_fields || {}).length && <ul className="issue-list">{Object.entries(analysis.invalid_fields).map(([key, value]) => <li key={key}>{key} · {value}</li>)}</ul>}
    {analysis.anomaly_flags.length > 0 && <ul className="issue-list">{analysis.anomaly_flags.map((flag, index) => <li key={index}>{flag.message}</li>)}</ul>}
    <small className="muted">{analysis.model_version ? `${analysis.model_version} · Synthetic training · ` : ''}{dateTime(analysis.created_at)}</small>
  </>
}

function ReviewNotes({ applicationId }) {
  const state = useData(`/ml/applications/${applicationId}/review`)
  const action = useAction()
  const [reviewed, setReviewed] = useState(false)
  const [override, setOverride] = useState('')
  const [notes, setNotes] = useState('')
  async function save(event) {
    event.preventDefault()
    const result = await action.run(() => api.post(`/ml/applications/${applicationId}/review`, {
      flags_reviewed: reviewed, priority_override: override || null, notes,
    }), 'Human review note saved.')
    if (result) { setNotes(''); setReviewed(false); setOverride(''); state.reload() }
  }
  return <Panel title="Human review notes" subtitle="Record corrections, flag review and your priority independently of the model." className="card-rose">
    <form className="form-stack" onSubmit={save}>
      <label className="check"><input type="checkbox" checked={reviewed} onChange={event => setReviewed(event.target.checked)}/>Mark current flags reviewed</label>
      <SelectField label="Human priority override" value={override} options={[
        {value:'',label:'Leave the prediction unchanged'}, ...Object.keys(priorityOrder).map(value => ({value,label:titleCase(value)}))]}
        onChange={event => setOverride(event.target.value)}/>
      <TextArea label="Review notes and corrections" value={notes} onChange={event => setNotes(event.target.value)} rows={3} maxLength={1500}/>
      <Button type="submit" disabled={action.busy || !(reviewed || override || notes.trim())}>Save review note</Button>
    </form>
    <Feedback value={action.feedback}/>
    <DataState state={state}>{state.data?.items.map(item => <div className="decision-row" key={item.id}>
      <div><strong>{item.priority_override ? `Human priority · ${titleCase(item.priority_override)}` : item.flags_reviewed ? 'Flags reviewed' : 'Review note'}</strong>
        {item.notes && <p>{item.notes}</p>}<small>{dateTime(item.created_at)}</small></div>
    </div>)}</DataState>
  </Panel>
}

export function ApprovalDetail() {
  const { id } = useParams()
  const state = useData(`/approvals/${id}`)
  const action = useAction()
  const analysisAction = useAction()
  const [diagnostic, setDiagnostic] = useState(null)
  const [remarks, setRemarks] = useState('')
  const row = state.data?.approval
  async function decide(verb) {
    if (verb === 'reject' && row.require_rejection_reason && !remarks.trim()) {
      action.setFeedback({ type: 'error', text: 'Enter a reason before rejecting.' }); return
    }
    const result = await action.run(() => api.post(`/approvals/${id}/${verb}`, { remarks }), 'Decision recorded. The workflow has resumed.')
    if (result) state.reload()
  }
  async function inspect(endpoint, label) {
    const result = await analysisAction.run(() => api.post(`/ml/${endpoint}`, { application_id: row.application_id }))
    if (result) setDiagnostic({ title: label, data: result.analysis })
  }
  async function refreshAnalysis() {
    const result = await analysisAction.run(() => api.post('/ml/analyze-application', { application_id: row.application_id }), 'A new analysis version has been saved.')
    if (result) state.reload()
  }
  return <>
    <Header title={row?.workflow || 'Approval details'} subtitle={row ? `${row.student} · Submitted ${dateTime(row.application.submitted_at)}` : undefined}
      back={{ to: '/approvals', label: 'Approvals' }} actions={row && <Badge value={row.decision}/>}/>
    <DataState state={state}>{row && <div className="content-columns">
      <div className="stack">
        <Panel title="Submitted information" className="card-rose" subtitle={row.instructions}><ApplicationAnswers application={row.application}/><div className="panel-footer"><TextLink to={`/executions/${row.execution_id}`}>View execution</TextLink></div></Panel>
        <Panel title="Application intelligence" icon={Sparkles} className="card-lilac" action={<Button variant="secondary" disabled={analysisAction.busy} onClick={refreshAnalysis}>Reanalyze</Button>}>
          <IntelligenceSummary analysis={row.analysis}/><Feedback value={analysisAction.feedback}/>
          <details className="field-settings"><summary>Inspect saved signals</summary><div className="actions">
            {[['predict-priority','Priority'],['check-completeness','Completeness'],['detect-anomalies','Anomalies']].map(([endpoint,label]) =>
              <Button key={endpoint} variant="secondary" disabled={analysisAction.busy} onClick={() => inspect(endpoint,label)}>{label}</Button>)}
          </div>{diagnostic && <div><strong>{diagnostic.title}</strong><dl className="answer-grid">
            {Object.entries(diagnostic.data).map(([key,value]) => <div key={key}><dt>{titleCase(key)}</dt><dd>{Array.isArray(value)
              ? value.map(item => typeof item === 'object' ? item.message : item).join(' · ') || '—'
              : value && typeof value === 'object' ? Object.entries(value).map(([k,v]) => `${k}: ${v}`).join(' · ') || '—'
              : value == null ? '—' : String(value)}</dd></div>)}</dl></div>}</details>
        </Panel>
      </div>
      <div className="stack">
        <Panel title="Approval decision" icon={ClipboardCheck} className="card-rose" subtitle={`Assigned to ${row.assigned_to}`}>
          {row.can_decide ? <><TextArea label="Remarks" value={remarks} rows={5} maxLength={2000} hint={row.require_rejection_reason ? 'A reason is required when rejecting this request.' : 'Optional notes for the requester.'} onChange={event => setRemarks(event.target.value)}/>
            <div className="actions panel-footer">{row.decisions.includes('APPROVED') && <Button icon={Check} disabled={action.busy} onClick={() => decide('approve')}>Approve</Button>}
              {row.decisions.includes('REJECTED') && <Button icon={X} variant="danger" disabled={action.busy} onClick={() => decide('reject')}>Reject</Button>}</div></>
            : <><Badge value={row.decision}/>{row.remarks && <p>{row.remarks}</p>}</>}<Feedback value={action.feedback}/></Panel>
        <ReviewNotes key={row.application_id} applicationId={row.application_id}/>
        <Panel title="Previous stages"><DecisionHistory items={row.application.history}/></Panel>
      </div>
    </div>}</DataState>
  </>
}
