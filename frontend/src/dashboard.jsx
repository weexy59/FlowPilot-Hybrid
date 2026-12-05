import { Activity, ArrowRight, Bell, BookOpen, Boxes, CheckCircle2, ClipboardCheck, Clock3, FilePlus2, FileText, GitBranch, Hourglass, Plus, Sparkles, TriangleAlert } from 'lucide-react'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Link } from 'react-router-dom'
import { useAuth, useData } from './api'
import { Avatar, Badge, Button, DataState, Empty, Header, NotificationItem, Panel, Ring, RowIcon, Stat, TextLink, shortDate, titleCase } from './components'

export function Trend({ items = [], keys = ['executions'], height = 175 }) {
  const colors = ['#8d627d', '#609185', '#c27b88', '#9073a2', '#b58642']
  if (!items.length) return <Empty icon={Activity} title="No activity to chart" text="Trends appear after a workflow is run."/>
  const legend = keys.length > 1
  return <><div className="chart" role="img" aria-label="Daily totals over time">
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={items.map(item => Object.fromEntries([...Object.entries(item), ...keys.map(key => [key, item[key] || 0])]))} margin={{ top: 12, right: 14, left: 0, bottom: 0 }}>
        <CartesianGrid strokeDasharray="4 5" vertical={false} stroke="#d9cbd2"/>
        <XAxis dataKey="date" tickFormatter={value => shortDate(value + 'T12:00:00')} axisLine={false} tickLine={false} tickMargin={10} tick={{ fontSize: 11, fill: '#61535b' }}/>
        <YAxis allowDecimals={false} width={23} axisLine={false} tickLine={false} tick={{ fontSize: 11, fill: '#61535b' }}/>
        <Tooltip labelFormatter={value => shortDate(value + 'T12:00:00')} contentStyle={{ background: '#fcf6ee', border: '1px solid #dfd0d1', borderRadius: 12 }}/>
        {keys.map((key, i) => <Area key={key} type="monotone" dataKey={key} name={titleCase(key)} stroke={colors[i % colors.length]}
          fill={colors[i % colors.length]} fillOpacity={.13} strokeWidth={2.5} dot={{ r: 3 }} isAnimationActive={false}/>)}
      </AreaChart>
    </ResponsiveContainer></div>
    {legend && <div className="chart-legend">{keys.map((key, i) => <span key={key}><i style={{ background: colors[i % colors.length] }}/>{titleCase(key)}</span>)}</div>}</>
}

function Greeting({ user, children, actions }) {
  const date = new Date().toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', timeZone: 'Asia/Kolkata' })
  return <div className="greeting"><div className="greeting-date"><Clock3 size={14}/>{date}</div><Header title={`Hello, ${user.name.split(' ')[0]}!`} subtitle={children} actions={actions}/></div>
}

const quickActions = [
  ['Create with AI', '/builder', Sparkles, 'mauve'],
  ['Create manually', '/editor', GitBranch, 'teal'],
  ['View executions', '/executions', Activity, 'green'],
  ['Browse templates', '/templates', BookOpen, 'yellow'],
]

function WorkflowRows({ items, admin }) {
  if (!items.length) return <Empty title="No workflows yet"/>
  return <div className="rows">{items.map(item =>
    <Link className="list-row" key={item.id} to={admin ? `/editor/${item.id}` : `/forms/${item.id}`}>
      <RowIcon icon={GitBranch} tone={item.status === 'PUBLISHED' ? 'mauve' : 'teal'}/>
      <span className="row-main"><strong>{item.name}</strong><small>{admin ? `${item.creator} · ${shortDate(item.updated_at)}` : item.description}</small></span>
      {admin ? <Badge value={item.status}/> : <ArrowRight size={16}/>}
    </Link>)}</div>
}

function ActivityRows({ items }) {
  const lookup = {
    WORKFLOW_CREATED: [GitBranch, 'mauve', 'Workflow created'],
    WORKFLOW_PUBLISHED: [CheckCircle2, 'green', 'Workflow published'],
    WORKFLOW_ARCHIVED: [Boxes, 'mauve', 'Workflow archived'],
    EXECUTION_STARTED: [FileText, 'teal', 'Application submitted'],
    APPROVAL_DECIDED: [ClipboardCheck, 'green', 'Approval decision recorded'],
    EXECUTION_COMPLETED: [CheckCircle2, 'green', 'Execution completed'],
    NODE_FAILED: [TriangleAlert, 'coral', 'Execution failed'],
  }
  if (!items.length) return <Empty title="No recent activity" icon={Activity}/>
  return <div className="rows activity-rows">{items.map(item => {
    const [Icon, tone, label] = lookup[item.action] || [Activity, 'mauve', titleCase(item.action)]
    const destination = item.execution_id ? `/executions/${item.execution_id}` : `/editor/${item.workflow_id}`
    return <Link to={destination} className="list-row" key={item.id}>
      <RowIcon icon={Icon} tone={tone}/><span className="row-main"><strong>{label}</strong><small>{item.label}</small></span>
      <time dateTime={item.timestamp}>{shortDate(item.timestamp)}</time>
    </Link>
  })}</div>
}

function ApprovalRows({ items }) {
  if (!items.length) return <Empty title="No approvals waiting" icon={ClipboardCheck}/>
  return <div className="rows">{items.map(item => <Link className="list-row" to={`/approvals/${item.id}`} key={item.id}>
    <Avatar name={item.student}/><span className="row-main"><strong>{item.student}</strong><small>{item.workflow}</small></span>
    {item.decision === 'PENDING' ? <small>{Math.max(1, Math.round((Date.now() - new Date(item.created_at)) / 60000)) < 60 ? `${Math.max(1, Math.round((Date.now() - new Date(item.created_at)) / 60000))}m waiting` : shortDate(item.created_at)}</small> : <Badge value={item.decision}/>}
  </Link>)}</div>
}

function AdminDashboard({ user }) {
  const stats = useData('/analytics/overview', 8000)
  const workflows = useData('/workflows?per_page=4', 8000)
  const pending = useData('/approvals/pending?per_page=3', 8000)
  const activity = useData('/analytics/activity', 8000)
  const trends = useData('/analytics/executions', 12000)
  const data = stats.data
  const states = data?.workflow_statuses || {}
  const numbers = data?.execution_statuses || {}
  return <>
    <Greeting user={user} actions={<Button as={Link} to="/builder" icon={Plus}>Create workflow</Button>}>Here’s what’s happening across your workflows today.</Greeting>
    <section className="stats-grid" aria-label="Workflow totals">
      <Stat label="Total workflows" value={data?.workflows} icon={Boxes}/>
      <Stat label="Published" value={data && (states.PUBLISHED || 0)} icon={CheckCircle2} tone="green"/>
      <Stat label="Draft workflows" value={data && (states.DRAFT || 0)} icon={FileText} tone="blush"/>
      <Stat label="Pending approvals" value={data?.pending_approvals} icon={Hourglass} tone="yellow"/>
    </section>
    <div className="dashboard-grid">
      <Panel title="Workflow performance" subtitle="Daily workflow executions" className="performance card-lilac" action={<TextLink to="/analytics">Analytics</TextLink>}>
        <DataState state={trends}><Trend items={trends.data?.items}/></DataState>
      </Panel>
      <Panel title="Execution overview" className="execution-overview card-rose" subtitle={data ? `${data.executions} total · ${states.ARCHIVED || 0} archived workflows` : 'All workflow runs'}>
        <DataState state={stats}>{data && <div className="execution-metrics"><Ring percent={data.executions ? Math.round((numbers.COMPLETED || 0) * 100 / data.executions) : 0} label="Completed"/>
          <div className="legend">
            {[['Running', numbers.RUNNING, 'teal'], ['Awaiting approval', numbers.WAITING_FOR_APPROVAL, 'yellow'], ['Completed', numbers.COMPLETED, 'green'], ['Failed', numbers.FAILED, 'coral']].map(([label, value, tone]) =>
              <div key={label}><i className={`tone-${tone}`}/><span>{label}</span><strong>{value || 0}</strong></div>)}
          </div></div>}</DataState>
      </Panel>
      <Panel title="Recent workflows" className="recent-workflows" action={<TextLink to="/workflows">View all</TextLink>}>
        <DataState state={workflows}><WorkflowRows admin items={workflows.data?.items || []}/></DataState>
      </Panel>
      <Panel title="Recent activity" className="recent-activity card-rose" action={<TextLink to="/executions">View log</TextLink>}>
        <DataState state={activity}><ActivityRows items={activity.data?.items.slice(0, 4) || []}/></DataState>
      </Panel>
      <Panel title="Quick actions" className="quick-actions card-lilac">
        <div className="quick-grid">{quickActions.map(([name, url, Icon, tone]) =>
          <Link key={url} to={url}><RowIcon icon={Icon} tone={tone}/><strong>{name}</strong><ArrowRight size={14}/></Link>
        )}</div>
      </Panel>
      <Panel title="Pending approvals" className="pending card-rose" action={<TextLink to="/approvals">Open queue</TextLink>}>
        <DataState state={pending}><ApprovalRows items={pending.data?.items || []}/></DataState>
      </Panel>
    </div>
  </>
}

function FacultyDashboard({ user }) {
  const pending = useData('/approvals/pending?per_page=5', 8000)
  const decisions = useData('/approvals?per_page=15', 8000)
  const queue = useData('/intelligence/priority-queue?review=true', 10000)
  const closed = decisions.data?.items.filter(row => row.decision !== 'PENDING') || []
  const departmentReview = user.role === 'HOD'
  return <>
    <Greeting user={user} actions={<Button as={Link} to="/approvals" icon={ClipboardCheck}>Review requests</Button>}>
      {departmentReview ? `Review escalated applications and faculty recommendations for ${user.department}.` : 'Manage assigned requests and review recent decisions.'}
    </Greeting>
    <section className="stats-grid three"><Stat label="Pending approvals" value={pending.data?.total} icon={Hourglass} tone="yellow"/>
      <Stat label="Recently reviewed" value={decisions.data ? closed.length : null} icon={CheckCircle2} tone="green"/>
      <Stat label="Needs attention" value={queue.data?.items.length} icon={TriangleAlert} tone="blush"/></section>
    <div className="dashboard-grid">
      <Panel title="Pending approvals" className="performance" action={<TextLink to="/approvals">View queue</TextLink>}>
        <DataState state={pending}><ApprovalRows items={pending.data?.items || []}/></DataState>
      </Panel>
      <Panel title="Recently reviewed" className="execution-overview card-rose" action={<TextLink to="/approval-history">History</TextLink>}>
        <DataState state={decisions}><ApprovalRows items={closed.slice(0, 5)}/></DataState>
      </Panel>
    </div>
  </>
}

function StudentDashboard({ user }) {
  const workflows = useData('/workflows?per_page=4', 12000)
  const applications = useData('/student/applications?per_page=5', 8000)
  const notices = useData('/notifications?per_page=3', 8000)
  const rows = applications.data?.items || []
  return <>
    <Greeting user={user} actions={<Button as={Link} to="/workflows" icon={FilePlus2}>New application</Button>}>Start a request or check how your applications are progressing.</Greeting>
    <section className="stats-grid"><Stat label="Submitted" value={applications.data?.total} icon={FileText}/>
      <Stat label="Pending" value={applications.data && (applications.data.counts?.PENDING || 0)} icon={Hourglass} tone="yellow"/>
      <Stat label="Approved" value={applications.data && (applications.data.counts?.APPROVED || 0)} icon={CheckCircle2} tone="green"/>
      <Stat label="Rejected" value={applications.data && (applications.data.counts?.REJECTED || 0)} icon={TriangleAlert} tone="blush"/></section>
    <div className="dashboard-grid">
      <Panel title="My applications" className="performance" action={<TextLink to="/applications">View all</TextLink>}>
        <DataState state={applications} empty={!rows.length} title="No applications yet"><div className="rows">{rows.slice(0, 5).map(row =>
          <Link className="list-row" to={`/applications/${row.id}`} key={row.id}><RowIcon icon={FileText}/><span className="row-main"><strong>{row.workflow}</strong><small>{shortDate(row.submitted_at)}</small></span><Badge value={row.status}/></Link>)}</div></DataState>
      </Panel>
      <Panel title="Available workflows" className="execution-overview card-rose" action={<TextLink to="/workflows">Browse</TextLink>}>
        <DataState state={workflows}><WorkflowRows items={workflows.data?.items || []}/></DataState>
      </Panel>
      <Panel title="Recent notifications" className="performance card-lilac" action={<TextLink to="/notifications">View all</TextLink>}>
        <DataState state={notices} empty={!notices.data?.items.length} title="No notifications yet">{notices.data?.items.map(item => <NotificationItem key={item.id} item={item}/>)}</DataState>
      </Panel>
    </div>
  </>
}

export function Dashboard() {
  const { user } = useAuth()
  if (user.role === 'ADMIN') return <AdminDashboard user={user}/>
  if (user.role === 'FACULTY' || user.role === 'HOD') return <FacultyDashboard user={user}/>
  return <StudentDashboard user={user}/>
}
