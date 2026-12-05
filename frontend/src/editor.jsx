import { useState } from 'react'
import { Background, Controls, Handle, MarkerType, MiniMap, Position, ReactFlow, ReactFlowProvider, applyEdgeChanges, applyNodeChanges, useReactFlow } from '@xyflow/react'
import { Bell, BookOpen, Check, ClipboardCheck, Clock3, FileText, Flag, FlaskConical, GitBranch, GitFork, History, MessageCircle, Play, Plus, Redo2, Rows3, Save, Sparkles, Undo2, Workflow, Zap } from 'lucide-react'
import { useNavigate, useParams } from 'react-router-dom'
import { api, useAction, useData } from './api'
import { WorkflowAssistant } from './assistant'
import { OptimizationDialog } from './hybrid'
import { readFile } from './applications'
import { Badge, Button, DataState, Dialog, Feedback, Field, Header, IconButton, RowIcon, SearchBar, SelectField, TextArea, titleCase } from './components'
import { NodeSettings, newField } from './node-settings'
import '@xyflow/react/dist/style.css'

const definitions = {
  START: ['Start', Play, 'green', {}],
  FORM: ['Intake form', FileText, 'teal', { title: 'Application', fields: [{ ...newField('name'), label: 'Name', required: true }] }],
  APPLICATION_ANALYSIS: ['Application analysis', FlaskConical, 'teal', {}],
  APPROVAL: ['Approval', ClipboardCheck, 'mauve', { assigned_role: 'FACULTY', decisions: ['APPROVED','REJECTED'], require_rejection_reason: true }],
  CONDITION: ['Condition', GitFork, 'yellow', { variable: 'decision', operator: 'equals', value: 'APPROVED' }],
  ACTION: ['Database action', Zap, 'blue', { action: 'set_status', value: 'APPROVED' }],
  NOTIFICATION: ['Notification', Bell, 'coral', { title: 'Application update', recipient: 'requester', message: 'Your application is {{status}}.' }],
  DELAY: ['Delay', Clock3, 'mauve', { seconds: 60 }],
  END: ['End', Flag, 'green', { status: 'COMPLETED', message: 'Workflow completed.' }],
}

function emptyGraph() {
  return { name: 'Untitled workflow', description: '', nodes: [
    { id: 'start', type: 'START', label: 'Start', position: { x: 0, y: 0 }, config: {} },
  ], edges: [] }
}
const unique = prefix => `${prefix}_${crypto.randomUUID().replaceAll('-', '_')}`
function branches(node) {
  if (node.type === 'END') return []
  if (node.type === 'CONDITION') return ['true', 'false']
  if (node.type === 'APPROVAL') return (node.config.decisions || ['APPROVED', 'REJECTED']).map(item => item.toLowerCase())
  return ['next']
}
function CustomNode({ data, selected }) {
  const node = data.node
  const [name, Icon, tone] = definitions[node.type]
  const config = node.config
  const output = branches(node)
  const vertical = data.direction === 'vertical'
  const summary = { FORM: `${config.fields?.length || 0} form fields`, APPROVAL: `Assigned to ${titleCase(config.assigned_role)}`,
    CONDITION: config.variable, ACTION: titleCase(config.action), DELAY: `${config.seconds} seconds`,
    NOTIFICATION: `To ${config.recipient || 'requester'}` }[node.type]
  return <div className={`flow-node flow-${tone} ${selected ? 'selected' : ''}`}>
    {node.type !== 'START' && <Handle type="target" position={vertical ? Position.Top : Position.Left} aria-label="Input handle"/>}
    <div className="flow-node-heading"><span className="flow-node-icon"><Icon size={17}/></span><span><small>{name}</small><strong>{node.label}</strong></span></div>
    {summary && <p>{summary}</p>}
    {output.map((name, i) => <Handle key={name} id={name} type="source" position={vertical ? Position.Bottom : Position.Right}
      style={{ [vertical ? 'left' : 'top']: output.length === 1 ? '50%' : `${34 + 36 * i}%` }} title={titleCase(name)} aria-label={`${titleCase(name)} output`}>
      {output.length > 1 && <span className={vertical ? "handle-vertical-label" : "handle-label"}>{titleCase(name)}</span>}</Handle>)}
  </div>
}
const nodeTypes = { workflow: CustomNode }
function toNode(node, direction, measured) {
  return { id: node.id, data: { node, direction }, type: 'workflow', position: node.position, measured }
}
function toEdge(edge) {
  return { ...edge, sourceHandle: edge.branch,
    markerEnd: { type: MarkerType.ArrowClosed, color: '#967487' }, style: { stroke: '#967487', strokeWidth: 1.6 } }
}
function VersionDialog({ workflow, onClose }) {
  const state = useData(`/workflows/${workflow.id}/versions?per_page=100`)
  const [first, setFirst] = useState('')
  const [second, setSecond] = useState('')
  const items = state.data?.items || []
  const left = items.find(row => row.id === first) || items[1] || items[0]
  const right = items.find(row => row.id === second) || items[0]
  return <Dialog title="Version history" onClose={onClose} wide><DataState state={state}>{left && right &&
    <><div className="two-fields">{[[left, setFirst, 'Base version'], [right, setSecond, 'Compare version']].map(([row, setter, label]) =>
      <SelectField key={label} label={label} value={row.id} options={items.map(item => ({ value: item.id, label: `Version ${item.number}${item.id === workflow.published_version_id ? ' · Published' : ''}` }))} onChange={event => setter(event.target.value)}/>)}</div>
      <div className="diff-grid">{['nodes', 'edges'].map(collection => {
        const before = Object.fromEntries(left.definition[collection].map(item => [item.id, item]))
        const after = Object.fromEntries(right.definition[collection].map(item => [item.id, item]))
        const groups = [['Added', Object.keys(after).filter(key => !before[key])], ['Removed', Object.keys(before).filter(key => !after[key])],
          ['Modified', Object.keys(after).filter(key => before[key] && JSON.stringify(after[key]) !== JSON.stringify(before[key]))]]
        return <div key={collection}><h3>{titleCase(collection)}</h3>{groups.map(([label, keys]) => <p key={label}><strong>{label}</strong> {keys.map(key => (after[key] || before[key]).label || key).join(', ') || '—'}</p>)}</div>
      })}</div></>}</DataState></Dialog>
}
function SimulationDialog({ graph, onClose }) {
  const action = useAction()
  const [answers, setAnswers] = useState('{}')
  const [files, setFiles] = useState({})
  const [decisions, setDecisions] = useState({})
  const [result, setResult] = useState(null)
  const fields = graph.nodes.find(node => node.type === 'FORM')?.config.fields || []
  async function simulate() {
    let input
    try { input = JSON.parse(answers) } catch { action.setFeedback({ type: 'error', text: 'Enter a valid JSON object for sample answers.' }); return }
    if (Object.values(files).some(file => file.size > 1024 * 1024)) {
      action.setFeedback({ type: 'error', text: 'Choose sample files of up to 1 MB.' })
      return
    }
    const response = await action.run(async () => {
      const attachments = await Promise.all(Object.entries(files).map(async ([key, file]) => [key, await readFile(file)]))
      return api.post('/workflows/simulate', { definition: graph, answers: input, decisions, files: Object.fromEntries(attachments) })
    })
    if (response) setResult(response)
  }
  return <Dialog title="Simulate workflow" onClose={onClose} wide>
    <p>Test the path against sample answers. Simulations leave application records and notifications untouched.</p>
    <div className="form-stack">
      <TextArea label="Sample answers (JSON)" rows={5} value={answers} onChange={event => setAnswers(event.target.value)}
        hint={`Form keys: ${fields.map(field => field.name).join(', ') || 'add a form node'}`}/>
      {fields.filter(field => field.type === 'file').map(field => <Field key={field.name} label={`Sample ${field.label}`} type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={event => {
        const file = event.target.files[0]
        setFiles(previous => {
          const next = { ...previous }
          if (file) next[field.name] = file
          else delete next[field.name]
          return next
        })
      }}/>)}
      {graph.nodes.filter(node => node.type === 'APPROVAL').map(node => <SelectField key={node.id} label={node.label} value={decisions[node.id] || ''}
        options={[{ value: '', label: 'Pause for review' }, ...(node.config.decisions || []).map(value => ({ value, label: titleCase(value) }))]}
        onChange={event => setDecisions({ ...decisions, [node.id]: event.target.value })}/>)}
      <div className="actions"><Button icon={Play} onClick={simulate} disabled={action.busy}>Run simulation</Button></div>
    </div><Feedback value={action.feedback}/>
    {result && <div className="simulation-result"><Badge value={result.status}/><ol>{result.trace.map(item =>
      <li key={item.id}>{item.label}{item.branch && item.branch !== 'next' ? ` · ${titleCase(item.branch)}` : ''}</li>)}</ol>
      {result.application_status && <p>Final application status <Badge value={result.application_status}/></p>}
      {result.records && Object.keys(result.records).length > 0 && <pre>{JSON.stringify(result.records, null, 2)}</pre>}
      {result.missing?.length > 0 && <p>Missing: {result.missing.join(', ')}</p>}</div>}
  </Dialog>
}
function ModifyDialog({ workflow, graph, onClose, accept }) {
  const action = useAction()
  const [prompt, setPrompt] = useState('')
  const [preview, setPreview] = useState(null)
  async function modify() {
    const result = await action.run(() => api.post('/ai/modify-workflow', { workflow_id: workflow.id, definition: graph, prompt }))
    if (result) setPreview(result)
  }
  return <Dialog title="Modify workflow with AI" onClose={onClose} wide>
    <div className="form-stack"><TextArea label="Requested change" value={prompt} onChange={event => setPrompt(event.target.value)} rows={4}
      placeholder="Add HOD approval if the leave duration exceeds three days."/>
      <div className="actions"><Button icon={Sparkles} disabled={!prompt.trim() || action.busy} onClick={modify}>{action.busy ? 'Generating preview…' : 'Preview changes'}</Button></div></div>
    <Feedback value={action.feedback}/>
    {preview && <div className="simulation-result">
      <p>Review the changes before saving a new draft version.</p>
      <div className="diff-grid">{Object.entries(preview.changes).map(([collection, groups]) => <div key={collection}><h3>{titleCase(collection)}</h3>
        {Object.entries(groups).map(([label, keys]) => <p key={label}><strong>{titleCase(label)}</strong> {keys.map(key => [...preview.definition[collection], ...graph[collection]].find(item => item.id === key)?.label || key).join(', ') || '—'}</p>)}</div>)}</div>
      <div className="actions"><Button variant="secondary" onClick={onClose}>Discard</Button><Button disabled={action.busy} onClick={() => action.run(() => accept(preview.definition))}>Accept and save draft</Button></div>
    </div>}
  </Dialog>
}

function TemplateDialog({ workflow, onClose }) {
  const action = useAction()
  const [name, setName] = useState(workflow.name)
  const [category, setCategory] = useState('General')
  return <Dialog title="Save as template" onClose={onClose}><form className="form-stack" onSubmit={async event => {
    event.preventDefault()
    const result = await action.run(() => api.post('/templates', { workflow_id: workflow.id, name, category }), 'Template saved.')
    if (result) onClose()
  }}><Field label="Template name" value={name} onChange={event => setName(event.target.value)} required/>
    <Field label="Category" value={category} onChange={event => setCategory(event.target.value)} required/>
    <Feedback value={action.feedback}/><Button type="submit" disabled={action.busy}>Save template</Button></form></Dialog>
}

function Canvas({ original }) {
  const [workflow, setWorkflow] = useState(original)
  const [graph, setGraph] = useState(() => original?.definition || emptyGraph())
  const [past, setPast] = useState([])
  const [future, setFuture] = useState([])
  const [selected, setSelected] = useState('')
  const [measurements, setMeasurements] = useState({})
  const [selectedEdge, setSelectedEdge] = useState('')
  const [query, setQuery] = useState('')
  const [dialog, setDialog] = useState('')
  const [validation, setValidation] = useState(null)
  const { screenToFlowPosition, fitView } = useReactFlow()
  const navigate = useNavigate()
  const action = useAction()
  const readOnly = workflow?.status === 'ARCHIVED'
  const dirty = !workflow || JSON.stringify(graph) !== JSON.stringify(workflow.definition)
  const node = graph.nodes.find(item => item.id === selected)
  const form = graph.nodes.find(item => item.type === 'FORM')?.config
  const variables = ['status', 'decision', 'remarks', 'duration_days', 'analysis.completeness_status', 'analysis.predicted_priority',
    'analysis.rule_priority', 'analysis.priority_score', 'policy.eligible', 'policy.amount', 'policy.remaining_capacity', 'policy.deadline_days', ...(form?.fields || []).map(field => `data.${field.name}`)]
  function checkpoint() {
    setPast(previous => [...previous.slice(-49), graph])
    setFuture([])
    setValidation(null)
  }
  function change(value) {
    checkpoint()
    setGraph(value)
  }
  function undo() {
    if (!past.length) return
    setFuture([graph, ...future]); setGraph(past.at(-1)); setPast(past.slice(0, -1)); setValidation(null)
  }
  function redo() {
    if (!future.length) return
    setPast([...past, graph]); setGraph(future[0]); setFuture(future.slice(1)); setValidation(null)
  }
  function add(type, position) {
    const [label, , , config] = definitions[type]
    const id = unique('node')
    const last = graph.nodes.at(-1)?.position || { x: -240, y: 0 }
    change({ ...graph, nodes: [...graph.nodes, { id, label, type, config: structuredClone(config),
      position: position || (graph.direction === 'vertical' ? { x: last.x, y: last.y + 95 } : { x: last.x + 240, y: last.y }) }] })
    setSelected(id)
    window.setTimeout(() => fitView({ padding: .2, duration: 140, maxZoom: 1 }), 60)
  }
  function remove(ids) {
    change({ ...graph, nodes: graph.nodes.filter(item => !ids.has(item.id)),
      edges: graph.edges.filter(edge => !ids.has(edge.source) && !ids.has(edge.target)) })
    setSelected('')
  }
  function nodeChanges(changes) {
    const dimensions = changes.filter(item => item.type === 'dimensions' && item.dimensions)
    if (dimensions.length) {
      setMeasurements(previous => {
        const next = { ...previous }
        let changed = false
        for (const item of dimensions) {
          const current = previous[item.id]
          if (current?.width === item.dimensions.width && current?.height === item.dimensions.height) continue
          next[item.id] = item.dimensions
          changed = true
        }
        return changed ? next : previous
      })
    }
    const selection = changes.find(item => item.type === 'select' && item.selected)
    if (selection) { setSelected(selection.id); setSelectedEdge('') }
    if (readOnly) return
    const removed = changes.filter(item => item.type === 'remove')
    if (removed.length) { remove(new Set(removed.map(item => item.id))); return }
    if (changes.some(item => item.type === 'position')) {
      setGraph(current => ({ ...current, nodes: applyNodeChanges(changes, current.nodes.map(item => toNode(item, current.direction)))
        .map(item => ({ ...item.data.node, position: item.position })) }))
    }
  }
  function edgeChanges(changes) {
    if (!readOnly && changes.some(item => item.type === 'remove')) {
      const changed = applyEdgeChanges(changes, graph.edges)
      change({ ...graph, edges: changed })
    }
  }
  function arrange(direction) {
    const pending = new Map(graph.nodes.map(item => [item.id, item]))
    const depth = new Map()
    const inbound = new Map()
    for (const edge of graph.edges) {
      if (!inbound.has(edge.target)) inbound.set(edge.target, [])
      inbound.get(edge.target).push(edge.source)
    }
    while (pending.size) {
      const ready = [...pending.keys()].filter(key => (inbound.get(key) || []).every(source => depth.has(source)))
      if (!ready.length) {
        action.setFeedback({ type: 'error', text: 'Resolve cyclic or missing connections before arranging nodes.' })
        return
      }
      for (const key of ready) {
        depth.set(key, Math.max(0, ...(inbound.get(key) || []).map(source => depth.get(source) + 1)))
        pending.delete(key)
      }
    }
    const lanes = new Map()
    for (const [key, level] of depth) {
      if (!lanes.has(level)) lanes.set(level, [])
      lanes.get(level).push(key)
    }
    change({ ...graph, direction, nodes: graph.nodes.map(item => {
      const level = depth.get(item.id)
      const lane = lanes.get(level)
      const offset = lane.indexOf(item.id) - (lane.length - 1) / 2
      const position = direction === 'vertical' ? { x: offset * 225, y: level * 95 } : { x: level * 235, y: offset * 120 }
      return { ...item, position }
    }) })
    window.setTimeout(() => fitView({ padding: .15, duration: 140, maxZoom: 1 }), 60)
  }
  function connect(connection) {
    const branch = connection.sourceHandle || 'next'
    if (readOnly || connection.source === connection.target || graph.edges.some(edge => edge.source === connection.source && edge.branch === branch)) return
    change({ ...graph, edges: [...graph.edges, { id: unique('edge'), source: connection.source, target: connection.target, branch }] })
  }
  async function persist(definition) {
    return workflow ? (await api.put(`/workflows/${workflow.id}`, { revision: workflow.revision, definition })).workflow
      : (await api.post('/workflows', { definition })).workflow
  }
  function adopt(saved) {
    setWorkflow(saved); setGraph(saved.definition)
    if (!workflow) navigate(`/editor/${saved.id}`, { replace: true })
  }
  async function save() {
    const saved = await action.run(() => persist(graph), 'Draft version saved.')
    if (saved) adopt(saved)
  }
  async function publish() {
    await action.run(async () => {
      const saved = dirty ? await persist(graph) : workflow
      if (dirty) adopt(saved)
      const result = await api.post(`/workflows/${saved.id}/publish`, { revision: saved.revision })
      adopt(result.workflow)
    }, 'Workflow published and available for new applications.')
  }
  return <>
    <Header title="Visual workflow editor" subtitle={workflow ? `${workflow.name} · Version ${workflow.version}` : 'Build a workflow with connected steps.'} back={{ to: '/workflows', label: 'Workflows' }}
      actions={workflow && <Badge value={workflow.status} text={workflow.status === 'PUBLISHED' && workflow.published_version_id !== workflow.version_id ? 'Published · draft edits' : undefined}/>}/>
    <div className="editor-toolbar">
      <div className="actions"><IconButton icon={Undo2} label="Undo" disabled={readOnly || !past.length} onClick={undo}/><IconButton icon={Redo2} label="Redo" disabled={readOnly || !future.length} onClick={redo}/>
        <Button variant="secondary" icon={Check} disabled={action.busy} onClick={async () => {
          const result = await action.run(() => api.post('/workflows/validate', { definition: graph }))
          if (result) setValidation(result)
        }}>Validate</Button>
        <Button variant="secondary" icon={Play} onClick={() => setDialog('simulate')}>Simulate</Button>
        <Button variant="secondary" icon={Sparkles} onClick={() => setDialog('optimization')}>Optimize</Button>
        <IconButton icon={MessageCircle} label="Workflow assistant" onClick={() => setDialog('assistant')}/>
        {workflow && <><IconButton icon={History} label="Version history" onClick={() => setDialog('versions')}/>
          {!dirty && <IconButton icon={BookOpen} label="Save as template" onClick={() => setDialog('template')}/>}</>}
        {workflow && !readOnly && <Button variant="secondary" icon={Sparkles} onClick={() => setDialog('modify')}>Modify with AI</Button>}
      </div>
      {!readOnly && <div className="actions"><span className="save-state">{dirty ? 'Unsaved changes' : 'Saved'}</span>
        <Button variant="secondary" icon={Save} onClick={save} disabled={action.busy || !dirty}>Save draft</Button>
        <Button icon={Check} onClick={publish} disabled={action.busy || (!dirty && workflow?.published_version_id === workflow?.version_id)}>Publish</Button></div>}
    </div>
    <Feedback value={action.feedback}/>
    {validation && <Feedback value={{ type: validation.valid ? 'success' : 'error', text: validation.valid
      ? ['Workflow is valid.', ...validation.suggestions].join(' ') : validation.errors.join(' ') }}/>}
    <div className="editor-grid">
      <aside className="editor-library">
        <h2>Node library</h2><SearchBar value={query} onChange={setQuery} placeholder="Find a node"/>
        <div className="node-library-list">{Object.entries(definitions).filter(([, [label]]) => label.toLowerCase().includes(query.toLowerCase())).map(([type, [label, Icon, tone]]) =>
          <button key={type} type="button" draggable={!readOnly} disabled={readOnly} onDragStart={event => {
            event.dataTransfer.setData('application/flowpilot-node', type); event.dataTransfer.effectAllowed = 'copy'
          }} onClick={() => add(type)}><RowIcon icon={Icon} tone={tone}/><span>{label}</span><Plus size={14}/></button>)}</div>
      </aside>
      <div className="canvas" onDragOver={event => { if (!readOnly) event.preventDefault() }} onDrop={event => {
        event.preventDefault()
        const type = event.dataTransfer.getData('application/flowpilot-node')
        if (!readOnly && Object.hasOwn(definitions, type)) add(type, screenToFlowPosition({ x: event.clientX, y: event.clientY }))
      }}>
        <ReactFlow nodes={graph.nodes.map(item => ({ ...toNode(item, graph.direction, measurements[item.id]), selected: selected === item.id }))}
          edges={graph.edges.map(item => ({ ...toEdge(item), selected: selectedEdge === item.id }))}
          nodeTypes={nodeTypes} onNodesChange={nodeChanges} onEdgesChange={edgeChanges} onConnect={connect}
          minZoom={.22} maxZoom={2} fitView fitViewOptions={{ padding: .15, maxZoom: 1 }}
          nodesConnectable={!readOnly} nodesDraggable={!readOnly} onNodeDragStart={checkpoint}
          onNodeClick={(_, item) => { setSelected(item.id); setSelectedEdge('') }}
          onNodeDoubleClick={(_, item) => fitView({ nodes: [item], duration: 140, maxZoom: 1.1 })}
          onEdgeClick={(_, edge) => { setSelectedEdge(edge.id); setSelected('') }}
          onPaneClick={() => { setSelected(''); setSelectedEdge('') }} deleteKeyCode={readOnly ? null : ['Delete', 'Backspace']}>
          <Background color="#d8c9c9" gap={19} size={1}/><Controls showInteractive={false}/><MiniMap pannable zoomable nodeColor="#b797ac" nodeStrokeColor="#8b6b81" maskColor="rgba(226,207,214,.34)" onNodeClick={(_, item) => fitView({ nodes: [item], duration: 140, maxZoom: 1.1 })}/>
        </ReactFlow>
      </div>
      <aside className="editor-properties">
        <h2>{selectedEdge ? 'Connection' : node ? 'Node properties' : 'Workflow settings'}</h2>
        {selectedEdge ? <div className="form-stack"><p>Branch: {titleCase(graph.edges.find(edge => edge.id === selectedEdge)?.branch)}</p>
          <Button variant="secondary" disabled={readOnly} onClick={() => { edgeChanges([{ type: 'remove', id: selectedEdge }]); setSelectedEdge('') }}>Delete connection</Button></div>
          : node ? <NodeSettings node={node} variables={variables} disabled={readOnly}
            update={patch => {
              const policy = patch.config?.policy
              const threshold = policy?.escalation_threshold
              const variable = policy?.category === 'leave' ? 'duration_days' : policy?.category === 'purchase' ? 'policy.amount' : null
              change({ ...graph, nodes: graph.nodes.map(item => {
                if (item.id === node.id) return { ...item, ...patch }
                if (node.type === 'FORM' && threshold != null && threshold !== node.config.policy?.escalation_threshold &&
                    item.type === 'CONDITION' && variable === item.config.variable)
                  return { ...item, config: { ...item.config, value: threshold } }
                return item
              }) })
            }}
            remove={() => remove(new Set([node.id]))}/>
            : <div className="form-stack"><Field label="Workflow name" disabled={readOnly} value={graph.name} maxLength={140} onChange={event => change({ ...graph, name: event.target.value })}/>
              <TextArea label="Description" rows={4} disabled={readOnly} value={graph.description} maxLength={2000} onChange={event => change({ ...graph, description: event.target.value })}/>
              <SelectField label="Arrange layout" disabled={readOnly} value={graph.direction || 'horizontal'}
                options={[{ value: 'horizontal', label: 'Left to right' }, { value: 'vertical', label: 'Top to bottom' }]}
                onChange={event => arrange(event.target.value)}/>
              <Button variant="secondary" icon={Rows3} disabled={readOnly} onClick={() => arrange(graph.direction || 'horizontal')}>Arrange nodes</Button>
              <p className="muted">Select a node or connection to edit it.</p></div>}
      </aside>
    </div>
    {dialog === 'optimization' && <OptimizationDialog graph={graph} workflowId={workflow?.id} readOnly={readOnly}
      onClose={() => setDialog('')} onApply={proposal => { change(proposal); setDialog(''); action.setFeedback({ type: 'success', text: 'Optimization applied to the editor draft. Review and save when ready.' }) }}/>}
    {dialog === 'assistant' && <WorkflowAssistant graph={graph} onClose={() => setDialog('')}/>}
    {dialog === 'versions' && <VersionDialog workflow={workflow} onClose={() => setDialog('')}/>}
    {dialog === 'simulate' && <SimulationDialog graph={graph} onClose={() => setDialog('')}/>}
    {dialog === 'template' && <TemplateDialog workflow={workflow} onClose={() => setDialog('')}/>}
    {dialog === 'modify' && <ModifyDialog graph={graph} workflow={workflow} onClose={() => setDialog('')} accept={async definition => {
      const saved = await persist(definition)
      checkpoint(); adopt(saved); setDialog('')
      action.setFeedback({ type: 'success', text: 'AI changes saved as a new draft version.' })
    }}/>}
  </>
}
export function Editor() {
  const { id } = useParams()
  const state = useData(id ? `/workflows/${id}` : null)
  return id ? <DataState state={state}>{state.data && <ReactFlowProvider key={id}><Canvas original={state.data.workflow}/></ReactFlowProvider>}</DataState>
    : <ReactFlowProvider><Canvas/></ReactFlowProvider>
}
