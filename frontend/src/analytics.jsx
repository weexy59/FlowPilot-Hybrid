import { Activity, CheckCircle2, ClipboardCheck, Clock3, FlaskConical, Hourglass, TriangleAlert } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Link } from 'react-router-dom'
import { useData } from './api'
import { Badge, Button, DataState, Empty, Header, Panel, Ring, Stat, Table, TextLink, duration, titleCase } from './components'
import { Trend } from './dashboard'

function Bars({ items, color = '#98758f' }) {
  if (!items?.length) return <Empty title="No data yet"/>
  return <div className="chart" role="img" aria-label="Category totals"><ResponsiveContainer width="100%" height={200}>
    <BarChart data={items} layout="vertical" margin={{ left: 2, right: 15 }}><CartesianGrid horizontal={false} strokeDasharray="4 5" stroke="#d9cbd2"/>
      <XAxis type="number" allowDecimals={false} axisLine={false} tickLine={false} tick={{ fontSize: 11, fill: '#61535b' }}/>
      <YAxis type="category" dataKey="name" width={95} axisLine={false} tickLine={false} tick={{ fontSize: 11, fill: '#61535b' }}/>
      <Tooltip contentStyle={{ background: '#fcf6ee', border: '1px solid #dfd0d1', borderRadius: 12 }}/><Bar dataKey="count" name="Count" fill={color} radius={[0, 6, 6, 0]} isAnimationActive={false}/>
    </BarChart>
  </ResponsiveContainer></div>
}
const asBars = values => Object.entries(values || {}).map(([name, count]) => ({ name: titleCase(name), count }))
export function Analytics() {
  const state = useData('/analytics/overview', 12000)
  const workflows = useData('/analytics/workflows', 12000)
  const runs = useData('/analytics/executions', 12000)
  const row = state.data
  const approved = row?.decisions.APPROVED || 0
  const rejected = row?.decisions.REJECTED || 0
  return <>
    <Header title="Workflow analytics" subtitle="Review workflow activity, turnaround and bottlenecks." actions={<Button as={Link} to="/intelligence" variant="secondary" icon={FlaskConical}>Application intelligence</Button>}/>
    <DataState state={state}>{row && <>
      {row.sample && <span className="badge badge-mauve sample-badge">Sample analytics · fewer than 20 executions</span>}
      <div className="stats-grid"><Stat label="Total executions" value={row.executions} icon={Activity}/>
        <Stat label="Completed" value={row.execution_statuses.COMPLETED || 0} icon={CheckCircle2} tone="green"/>
        <Stat label="Failed" value={row.execution_statuses.FAILED || 0} icon={TriangleAlert} tone="blush"/>
        <Stat label="Pending approvals" value={row.pending_approvals} icon={Hourglass} tone="yellow"/></div>
      <div className="content-columns">
        <div className="stack">
          <Panel title="Execution trends" className="card-lilac"><DataState state={runs}><Trend items={runs.data?.items} height={225}/></DataState></Panel>
          <Panel title="Workflow usage"><DataState state={workflows} empty={!workflows.data?.items.length} title="No workflows yet">
            <Table headers={['Workflow', 'Runs', 'Failures', 'Failure rate']}>{workflows.data?.items.map(item =>
              <tr key={item.id}><td><TextLink to={`/editor/${item.id}`}>{item.name}</TextLink></td><td>{item.count}</td><td>{item.failed}</td>
                <td>{item.count ? `${Math.round(item.failed * 100 / item.count)}%` : '—'}</td></tr>)}</Table>
          </DataState></Panel>
        </div>
        <div className="stack">
          <Panel title="Decision breakdown" className="card-rose"><div className="execution-metrics"><Ring percent={approved + rejected ? Math.round(100 * approved / (approved + rejected)) : 0} label="Approved"/>
            <div className="legend"><div><i className="tone-green"/><span>Approved</span><strong>{approved}</strong></div><div><i className="tone-coral"/><span>Rejected</span><strong>{rejected}</strong></div></div></div></Panel>
          <Panel title="Average turnaround"><div className="stack compact"><Stat label="Execution duration" value={duration(row.average_duration_seconds)} icon={Clock3}/>
            <Stat label="Approval stage" value={duration(row.average_approval_seconds)} icon={ClipboardCheck} tone="green"/></div></Panel>
          <Panel title="Approval bottlenecks" className="card-lilac"><DataState state={runs} empty={!runs.data?.stages.length} title="No recorded approval timings">
            {runs.data?.stages.map(item => <div className="decision-row" key={item.name}><strong>{item.name}</strong><span>{duration(item.average_seconds)}</span></div>)}</DataState></Panel>
        </div>
      </div>
    </>}</DataState>
  </>
}

export function IntelligenceAnalytics() {
  const state = useData('/intelligence/analytics', 12000)
  const metrics = useData('/intelligence/model-metrics')
  const versions = useData('/intelligence/model-versions')
  const row = state.data
  const performance = metrics.data?.model?.metrics.test
  const percent = value => value == null ? '—' : `${Math.round(value * 1000) / 10}%`
  return <>
    <Header title="Application intelligence" subtitle="Track completeness, predicted priority and applications flagged for review."
      back={{ to: '/analytics', label: 'Analytics' }}/>
    <DataState state={state}>{row && <>
      <div className="stats-grid"><Stat label="Analyzed" value={row.total} icon={FlaskConical}/>
        <Stat label="Critical / high priority" value={`${row.priorities.CRITICAL || 0} / ${row.priorities.HIGH || 0}`} icon={Activity} tone="blush"/>
        <Stat label="Incomplete" value={row.completeness.INCOMPLETE || 0} icon={Hourglass} tone="yellow"/>
        <Stat label="Flagged for review" value={row.review} icon={TriangleAlert} tone="green"/></div>
      <div className="content-columns columns-even">
        <Panel title="Priority distribution" className="card-lilac"><Bars items={asBars(row.priorities)}/></Panel>
        <Panel title="Form completeness" className="card-rose"><Bars items={asBars(row.completeness)} color="#6c998b"/></Panel>
        <Panel title="Priority trends" className="card-lilac"><Trend items={row.trends} keys={['CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'UNAVAILABLE']}/></Panel>
        <Panel title="Application categories" className="card-rose"><Bars items={asBars(row.categories)}/></Panel>
      </div>
    </>}</DataState>
    <Panel title="Model evaluation" className="model-panel" subtitle="Held-out synthetic test data">
      <DataState state={metrics}>{performance ? <>
        <p>{metrics.data.model.name} · {metrics.data.model.version} · Accuracy {percent(performance.accuracy)} · Macro F1 {percent(performance.macro_f1)}</p>
        <Table headers={['Priority', 'Precision', 'Recall', 'F1 score', 'Samples']}>{performance.class_order.map(value => {
          const item = performance.per_class[value]
          return <tr key={value}><td><Badge value={value}/></td><td>{percent(item.precision)}</td><td>{percent(item.recall)}</td><td>{percent(item['f1-score'])}</td><td>{item.support}</td></tr>
        })}</Table>
        <details className="field-settings"><summary>Confusion matrix and model versions</summary><div>
          <p>Rows are expected priorities and columns are predicted priorities.</p>
          <Table headers={['Expected', ...performance.class_order.map(titleCase)]}>{performance.confusion_matrix.map((counts, index) =>
            <tr key={index}><td>{titleCase(performance.class_order[index])}</td>{counts.map((count, i) => <td key={i}>{count}</td>)}</tr>)}</Table>
          {versions.data?.items.map(item => <p key={item.version}>{item.version} · {item.dataset} · {item.active ? 'Active' : 'Retired'}</p>)}</div></details>
      </> : <Empty title="No model evaluation available" text="Train the local priority model to generate an evaluation report."/>}</DataState>
    </Panel>
  </>
}
