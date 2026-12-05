import { Activity, Check, Circle, Clock3, RotateCw, Sparkles, X } from 'lucide-react'
import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, useAction, useAuth, useData } from './api'
import { Badge, Button, Confirm, DataState, Feedback, Header, Pager, Panel, RowIcon, SelectField, Table, TextLink, dateTime, titleCase } from './components'

const statuses = ['RUNNING', 'WAITING_FOR_APPROVAL', 'WAITING_FOR_INPUT', 'WAITING_FOR_DELAY', 'COMPLETED', 'FAILED', 'CANCELLED']
export function ExecutionList() {
  const [filter, setFilter] = useState('')
  const [page, setPage] = useState(1)
  const state = useData(`/executions?page=${page}&status=${filter}`, 5000)
  const rows = state.data?.items || []
  return <>
    <Header title="Workflow executions" subtitle="Track running, waiting and completed workflows." actions={<Button variant="secondary" icon={RotateCw} onClick={state.reload}>Refresh</Button>}/>
    <div className="filter-bar"><SelectField label="Execution status" value={filter} options={[{ value: '', label: 'All statuses' }, ...statuses.map(value => ({ value, label: titleCase(value) }))]} onChange={event => { setFilter(event.target.value); setPage(1) }}/></div>
    <Panel className="card-rose"><DataState state={state} empty={!rows.length} title="No executions match this filter">
      <Table headers={['Workflow', 'Requester', 'Current step', 'Status', 'Started', 'Execution']}>
        {rows.map(row => <tr key={row.id}><td><strong>{row.workflow}</strong><small>Version {row.version}</small></td>
          <td>{row.requester}</td><td>{row.current_node}</td><td><Badge value={row.status}/></td><td>{dateTime(row.started_at)}</td>
          <td><TextLink to={`/executions/${row.id}`}>{row.id.slice(0, 8)}</TextLink></td></tr>)}
      </Table>
    </DataState></Panel><Pager data={state.data} onPage={setPage}/>
  </>
}

export function ExecutionDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const state = useData(`/executions/${id}`, 4000)
  const [page, setPage] = useState(1)
  const allLogs = useData(`/executions/${id}/logs?per_page=100&page=${page}`, 4000)
  const progress = useData(`/executions/${id}/progress`, 4000)
  const action = useAction()
  const explanationAction = useAction()
  const [explanation, setExplanation] = useState('')
  const [confirm, setConfirm] = useState(false)
  const row = state.data?.execution
  const logs = allLogs.data?.items || []
  const complete = new Set(progress.data?.completed || [])
  const waiting = row && row.status.startsWith('WAITING')
  async function mutate(verb) {
    const result = await action.run(() => api.post(`/executions/${id}/${verb}`), verb === 'retry' ? 'Retry attempted. The execution status has been refreshed.' : 'Execution cancelled.')
    if (result) { setConfirm(false); state.reload(); allLogs.reload(); progress.reload() }
  }
  return <>
    <Header title={row?.workflow || 'Execution details'} subtitle={row ? `Execution ${row.id} · Version ${row.version}` : undefined}
      back={user.role === 'ADMIN' ? { to: '/executions', label: 'Executions' } : undefined}
      actions={row && <><Badge value={row.status}/>{user.role === 'ADMIN' && <>
        {row.status === 'FAILED' && <Button icon={RotateCw} disabled={action.busy} onClick={() => mutate('retry')}>Retry step</Button>}
        {(waiting || row.status === 'FAILED') && <Button variant="secondary" onClick={() => { action.setFeedback(null); setConfirm(true) }}>Cancel execution</Button>}</>}</>}/>
    {!confirm && <Feedback value={action.feedback}/>}
    <DataState state={state}>{row && <>
      {row.error && <><Feedback value={{ type: 'error', text: row.error }}/>
        {user.role === 'ADMIN' && <div className="panel-footer">
          <Button variant="secondary" icon={Sparkles} disabled={explanationAction.busy} onClick={async () => {
            const result = await explanationAction.run(() => api.post(`/executions/${id}/explain-error`))
            if (result) setExplanation(result.answer)
          }}>{explanationAction.busy ? 'Checking error…' : 'Explain error'}</Button>
          <Feedback value={explanationAction.feedback}/>
          {explanation && <Panel title="Recovery explanation" className="card-rose"><p>{explanation}</p></Panel>}
        </div>}
      </>}
      <div className="content-columns">
        <Panel title="Execution log" className="card-rose" icon={Activity}>
          <DataState state={allLogs} empty={!logs.length} title="No execution events yet"><ol className="timeline">
            {logs.map(item => <li key={item.id}><RowIcon icon={item.result === 'ERROR' ? X : item.action === 'NODE_COMPLETED' ? Check : Circle}
              tone={item.result === 'ERROR' ? 'coral' : 'mauve'}/>
              <div><strong>{titleCase(item.action)}</strong><p>{item.details.label || item.details.message || item.details.decision || item.details.branch || item.node_id}</p><small>{dateTime(item.timestamp)}</small></div></li>)}
          </ol></DataState><Pager data={allLogs.data} onPage={setPage}/>
        </Panel>
        <div className="stack">
          <Panel title="Execution details" icon={Clock3}><dl className="answer-grid">
            {[['Requester', row.requester], ['Current step', row.current_node], ['Started', dateTime(row.started_at)], ['Completed', dateTime(row.completed_at)],
              ...(row.resume_at ? [['Resume after', dateTime(row.resume_at)]] : [])].map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}
          </dl></Panel>
          <Panel title="Node progress" className="card-lilac"><div className="rows">{row.nodes.map(node => {
            const current = row.current_node_id === node.id
            const status = complete.has(node.id) ? 'COMPLETED' : current ? row.status : row.status === 'COMPLETED' ? 'SKIPPED' : 'NOT_STARTED'
            return <div className="decision-row" key={node.id}><strong>{node.label}</strong><Badge value={status}/></div>
          })}</div></Panel>
        </div>
      </div>
    </>}</DataState>
    {confirm && <Confirm title="Cancel this execution?" label="Cancel execution" busy={action.busy} onClose={() => setConfirm(false)}
      onConfirm={() => mutate('cancel')} feedback={action.feedback}>The workflow will stop and any pending approval will be closed.</Confirm>}
  </>
}
