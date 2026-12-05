import { useState } from 'react'
import { Activity, BrainCircuit, Cpu, GitBranch, MessageCircle, Sparkles, Timer, TriangleAlert } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api, useAction, useData } from './api'
import { Badge, Button, DataState, Dialog, Feedback, Header, Pager, Panel, SelectField, Stat, Table, TextArea, dateTime, titleCase } from './components'

const percent = value => value == null ? '—' : `${(value * 100).toFixed(1)}%`
const engineName = value => value === 'groq' ? 'Groq fallback' : value === 'local' ? 'Local intelligence' : titleCase(value)
const modelNames = {workflow_category: 'Workflow category', workflow_intent: 'Workflow intent', priority: 'Application priority', anomaly: 'Anomaly detection'}

export function AssistantConsole({ graph }) {
  const [question, setQuestion] = useState('')
  const [response, setResponse] = useState(null)
  const [turns, setTurns] = useState([])
  const action = useAction()
  async function ask(event) {
    event.preventDefault()
    const result = await action.run(() => graph
      ? api.post('/ai/workflow-assistant', { question, definition: graph, history: turns.filter(turn => turn.source === 'groq').slice(-4).map(({question, answer}) => ({question, answer})) })
      : api.post('/ml/assistant', { question }))
    if (result) { setResponse(result); setTurns(previous => [...previous, { question, answer: result.answer, source: result.source }]) }
    else setResponse(null)
  }
  const records = response?.records || []
  const fields = [...new Set(records.flatMap(record => Object.keys(record)))].filter(key => key !== 'application_id')
  return <>
    <form className="form-stack" onSubmit={ask}>
      <TextArea label="Question" value={question} onChange={event => setQuestion(event.target.value)} maxLength={2000} rows={3}
        placeholder={graph ? 'What happens when the request is rejected?' : 'Which incomplete applications require immediate attention?'}/>
      <div className="actions"><Button type="submit" icon={MessageCircle} disabled={action.busy || !question.trim()}>{action.busy ? 'Checking…' : 'Ask assistant'}</Button></div>
    </form>
    <Feedback value={action.feedback}/>
    {turns.length > 1 && <details className="field-settings"><summary>Earlier questions</summary><div className="assistant-messages">
      {turns.slice(0, -1).map((turn, index) => <div key={index}><strong>{turn.question}</strong><p>{turn.answer}</p></div>)}
    </div></details>}
    {response && <div className="assistant-messages" aria-live="polite"><div>
      <strong>{engineName(response.source)}</strong><p>{response.answer}</p>
      {response.basis && <small>{titleCase(response.basis)}</small>}
      {records.length > 0 && fields.length > 0 && <Table headers={fields.map(titleCase)}>
        {records.map((record, index) => <tr key={record.application_id || index}>{fields.map(key => <td key={key}>
          {record[key] == null ? '—' : typeof record[key] === 'object' ? JSON.stringify(record[key]) : String(record[key])}
        </td>)}</tr>)}
      </Table>}
      {records.some(record => record.application_id) && <details><summary>Application tracking IDs</summary>
        {records.filter(record => record.application_id).map(record => <p key={record.application_id}><code>{record.application_id}</code></p>)}</details>}
    </div></div>}
  </>
}

export function AssistantPage() {
  return <><Header title="FlowPilot assistant" subtitle="Ask about workflow records and saved analysis available to your account."/>
    <div className="content-columns"><Panel title="Ask a question" className="card-rose"><AssistantConsole/></Panel>
      <Panel title="Examples" className="card-lilac"><ul className="issue-list">
        <li>How many applications are pending?</li><li>Which applications are incomplete?</li>
        <li>Why was tracking ID [your ID] marked high priority?</li>
        <li>Which events have reached capacity? (administrator)</li>
      </ul></Panel></div></>
}

export function OptimizationDialog({ graph, workflowId, onClose, onApply, readOnly }) {
  const [review, setReview] = useState(null)
  const action = useAction()
  async function inspect() {
    const result = await action.run(() => api.post('/ml/optimize-workflow', { definition: graph, workflow_id: workflowId }))
    if (result) setReview(result)
  }
  return <Dialog title="Workflow optimization" onClose={onClose} wide>
    <p>Check this draft for graph issues, redundant stages, missing notifications and review bottlenecks.</p>
    <Button variant="secondary" icon={BrainCircuit} onClick={inspect} disabled={action.busy}>{action.busy ? 'Checking…' : 'Analyze workflow'}</Button>
    <Feedback value={action.feedback}/>
    {review && <div className="simulation-result">
      {review.issues.length ? <ul className="issue-list">{review.issues.map((item, index) => <li key={index}><strong>{titleCase(item.code)}</strong> {item.message}</li>)}</ul>
        : <p>No structural issues found.</p>}
      {review.proposal && <>
        <p>Validated proposal · {review.proposal.nodes.length} nodes · {review.proposal.edges.length} connections</p>
        {review.proposal.nodes.filter(node => !graph.nodes.some(existing => existing.id === node.id)).map(node => <p key={node.id}>Add {node.label}</p>)}
        <Button disabled={readOnly} onClick={() => onApply(review.proposal)}>Apply to editor draft</Button>
      </>}
    </div>}
  </Dialog>
}

function ModelReport({ report }) {
  const test = report.test || {}
  const average = test.per_class?.['macro avg'] || {}
  const classes = test.class_order || Object.keys(test.per_class || {}).filter(key => !['accuracy','macro avg','weighted avg'].includes(key))
  return <details className="field-settings"><summary>Per-class performance and confusion matrix</summary><div>
    <p>{report.training_samples || '—'} training samples · {report.test_samples || '—'} held-out samples · {dateTime(report.trained_at)}</p>
    <Table headers={['Class', 'Precision', 'Recall', 'F1', 'Support']}>{classes.map(key => {
      const row = test.per_class?.[key]
      return <tr key={key}><td>{titleCase(key)}</td><td>{percent(row?.precision)}</td><td>{percent(row?.recall)}</td><td>{percent(row?.['f1-score'])}</td><td>{row?.support ?? '—'}</td></tr>
    })}</Table>
    {test.confusion_matrix && <Table headers={['Expected', ...classes.map(titleCase)]}>{test.confusion_matrix.map((values, index) => <tr key={index}>
      <td>{titleCase(classes[index])}</td>{values.map((value, col) => <td key={col}>{value}</td>)}</tr>)}</Table>}
  </div></details>
}

export function HybridDashboard() {
  const health = useData('/ml/health')
  const metrics = useData('/ml/model-metrics')
  const statistics = useData('/ml/statistics')
  const application = useData('/intelligence/analytics')
  const workflowIssues = useData('/ml/workflow-issues')
  const [page, setPage] = useState(1)
  const [engine, setEngine] = useState('')
  const history = useData(`/ml/history?page=${page}&engine=${engine}`, 7500)
  const training = useAction()
  const data = statistics.data
  const insight = application.data
  async function retrain() {
    const result = await training.run(() => api.post('/ml/retrain'), 'Local models trained and registered.')
    if (result) { metrics.reload(); health.reload(); statistics.reload(); history.reload() }
  }
  return <>
    <Header title="AI & ML Intelligence Dashboard" subtitle="Monitor local models, fallback requests and application signals." actions={
      <><Button as={Link} to="/assistant" variant="secondary" icon={MessageCircle}>Assistant</Button>
        <Button as={Link} to="/intelligence" variant="secondary" icon={Activity}>Application analytics</Button></>}/>
    <DataState state={health}>{health.data && <Panel title="Processing configuration" className="card-rose">
      <p><strong>{titleCase(health.data.mode)}</strong> · {health.data.groq_configured ? 'Groq fallback configured' : 'Groq unavailable or disabled'}</p>
      <div className="node-summary">{Object.entries(health.data.models).map(([key, model]) =>
        <Badge key={key} value={model.available ? 'AVAILABLE' : 'FAILED'} text={`${modelNames[key]} · ${model.available ? 'Ready' : 'Unavailable'}`}/>)}</div>
      <details><summary>Supported workflow categories</summary><p>{health.data.categories.map(item => item.name).join(' · ')}</p></details>
    </Panel>}</DataState>
    <section className="stats-grid panel-footer">
      <Stat label="Local requests" value={data?.engines.local ?? (data ? 0 : null)} icon={Cpu} detail={data && `${data.local_percentage}% of all requests`}/>
      <Stat label="Groq requests" value={data?.engines.groq ?? (data ? 0 : null)} icon={Sparkles} detail={data && `${data.fallback_percentage}% used fallback`} tone="green"/>
      <Stat label="Workflows generated" value={data && Object.values(data.generated).reduce((total, count) => total + count, 0)} icon={GitBranch} tone="yellow"/>
      <Stat label="Failed requests" value={data && (data.status_counts.failed || 0)} icon={TriangleAlert} tone="blush"/>
    </section>
    <div className="content-columns columns-even">
      <Panel title="Processing overview" icon={Timer} className="card-lilac"><DataState state={statistics}>{data && <>
        <p>Average local time <strong>{data.average_ms.local ?? '—'} ms</strong> · Average Groq time <strong>{data.average_ms.groq ?? '—'} ms</strong></p>
        <p>Generated locally <strong>{data.generated.local || 0}</strong> · Generated with Groq <strong>{data.generated.groq || 0}</strong></p>
        <p>Optimization checks <strong>{data.optimization_requests}</strong> · Requests needing clarification <strong>{data.status_counts.clarification || 0}</strong></p>
        <ul className="issue-list">{Object.entries(data.workflow_categories).map(([key, value]) => <li key={key}>{titleCase(key)} · {value}</li>)}</ul>
      </>}</DataState></Panel>
      <Panel title="Application intelligence" className="card-rose"><DataState state={application}>{insight && <>
        <p>Analyzed <strong>{insight.total}</strong> · Needs review <strong>{insight.review}</strong> · Incomplete <strong>{insight.completeness.INCOMPLETE || 0}</strong></p>
        <p>Applications with anomalies <strong>{insight.anomalous || 0}</strong> · Duplicate warnings <strong>{insight.duplicates || 0}</strong></p>
        <ul className="issue-list">{Object.entries(insight.priorities).map(([key, value]) => <li key={key}>{titleCase(key)} · {value}</li>)}</ul>
      </>}</DataState></Panel>
    </div>
    <Panel title="Workflow recommendations" className="panel-footer card-lilac" subtitle="Checks on up to ten recently updated workflows">
      <DataState state={workflowIssues} empty={!workflowIssues.data?.items.length} title="No issues in the checked workflows">
        {workflowIssues.data?.items.map(item => <details className="field-settings" key={item.id}>
          <summary>{item.name} · {item.issues.length} {item.issues.length === 1 ? 'issue' : 'issues'}</summary>
          <div><ul className="issue-list">{item.issues.map((issue,index) => <li key={index}>{issue.message}</li>)}</ul>
            <Button as={Link} to={`/editor/${item.id}`} variant="secondary">Open in editor</Button></div>
        </details>)}
      </DataState>
    </Panel>
    <Panel title="Model performance" subtitle="Held-out synthetic datasets" className="panel-footer" action={
      <Button variant="secondary" icon={BrainCircuit} disabled={training.busy} onClick={retrain}>{training.busy ? 'Training…' : 'Retrain local models'}</Button>}>
      <Feedback value={training.feedback}/>
      <DataState state={metrics}>{metrics.data && <>
        <Table headers={['Model', 'Version', 'Samples', 'Accuracy', 'Precision', 'Recall', 'Macro F1']}>
          {Object.entries(metrics.data.models).map(([key, model]) => <tr key={key}><td><strong>{modelNames[key]}</strong><small>{model?.algorithm || model?.model_name || 'Unavailable'}</small></td>
            <td>{model?.version || model?.model_version || '—'}</td><td>{model?.samples ?? '—'}</td><td>{percent(model?.test?.accuracy)}</td>
            <td>{percent(model?.test?.precision ?? model?.test?.per_class?.['macro avg']?.precision)}</td>
            <td>{percent(model?.test?.recall ?? model?.test?.per_class?.['macro avg']?.recall)}</td><td>{percent(model?.test?.macro_f1)}</td></tr>)}
        </Table>
        {Object.entries(metrics.data.models).map(([key, report]) => report && <div key={key} className="panel-footer"><strong>{modelNames[key]}</strong><ModelReport report={report}/></div>)}
        <details className="field-settings"><summary>Training history</summary><div>{metrics.data.training_history.length ? <ul className="issue-list">
          {metrics.data.training_history.map(run => <li key={run.id}>{dateTime(run.created_at)} · {titleCase(run.status)} · {run.models.map(name => modelNames[name]).join(', ')}</li>)}
        </ul> : <p>No training runs registered in this database.</p>}</div></details>
      </>}</DataState>
    </Panel>
    <Panel title="Processing history" className="panel-footer" action={<SelectField label="Engine" value={engine} options={[
      {value:'',label:'All engines'}, {value:'local',label:'Local intelligence'}, {value:'groq',label:'Groq'}]}
      onChange={event => { setEngine(event.target.value); setPage(1) }}/>}>
      <DataState state={history} empty={!history.data?.items.length} title="No requests recorded yet">
        <Table headers={['Request ID', 'Type', 'Engine', 'Model version', 'Time', 'Confidence', 'Timestamp', 'Status']}>
          {history.data?.items.map(row => <tr key={row.id}><td><code title={row.id}>{row.id.slice(0,8)}</code></td><td>{titleCase(row.type)}</td>
            <td>{engineName(row.engine)}</td><td>{row.model_version || '—'}</td><td>{row.duration_ms} ms</td><td>{percent(row.confidence)}</td>
            <td>{dateTime(row.timestamp)}</td><td><Badge value={row.status.toUpperCase()}/></td></tr>)}
        </Table><Pager data={history.data} onPage={setPage}/>
      </DataState>
    </Panel>
  </>
}
