import { ArrowRight, Archive, BookOpen, Copy, FilePlus2, GitBranch, Plus, Sparkles } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { OptimizationDialog } from './hybrid'
import { api, useAction, useAuth, useData } from './api'
import { Badge, Button, Confirm, DataState, Empty, Feedback, Header, Pager, Panel, RowIcon, SearchBar, SelectField, Tabs, TextArea, TextLink, shortDate } from './components'

const filters = [
  { value: '', label: 'All workflows' }, { value: 'PUBLISHED', label: 'Published' },
  { value: 'DRAFT', label: 'Drafts' }, { value: 'ARCHIVED', label: 'Archived' },
]
const examples = [
  ['Student leave', 'Create a student leave approval workflow. Students enter their name, USN, department, leave reason, start date and end date. Send the request to faculty. On approval, update the status and notify the student. On rejection, record the reason and notify the student. Send leave longer than three days to the HOD after faculty approval.'],
  ['Purchase request', 'Collect a description, estimated cost and justification. Send the request to faculty to approve or reject. Record the outcome and notify the requester.'],
  ['Document verification', 'Ask for a contact email and a supporting PDF. Allow students to correct missing information. Assign the verification to a faculty reviewer, record their decision and notify the requester.'],
]
export function Library() {
  const { user } = useAuth()
  const admin = user.role === 'ADMIN'
  const [params] = useSearchParams()
  const query = params.get('q') || ''
  const [search, setSearch] = useState(query)
  const [filter, setFilter] = useState('')
  const [page, setPage] = useState(1)
  const [mine, setMine] = useState(false)
  const [archive, setArchive] = useState(null)
  useEffect(() => { setSearch(query); setPage(1) }, [query])
  const state = useData(`/workflows?page=${page}&status=${filter}&mine=${mine}&q=${encodeURIComponent(search)}`)
  const action = useAction()
  const navigate = useNavigate()
  const items = state.data?.items || []
  async function duplicate(id) {
    const result = await action.run(() => api.post(`/workflows/${id}/duplicate`))
    if (result) navigate(`/editor/${result.workflow.id}`)
  }
  async function archiveItem() {
    const result = await action.run(() => api.post(`/workflows/${archive.id}/archive`, { revision: archive.revision }))
    if (result) { setArchive(null); state.reload(); action.setFeedback({ type: 'success', text: 'Workflow archived.' }) }
  }
  return <>
    <Header title={admin ? 'Workflows' : 'Available workflows'} subtitle={admin ? 'Create, publish and manage your workflow definitions.' : 'Choose a workflow to start an application.'}
      actions={admin && <><Button as={Link} to="/templates" variant="secondary" icon={BookOpen}>Templates</Button><Button as={Link} to="/editor" icon={Plus}>New workflow</Button></>}/>
    <div className="filter-bar">{admin && <Tabs values={filters} active={filter} onChange={value => { setFilter(value); setPage(1) }}/>}
      {admin && <label className="check"><input type="checkbox" checked={mine} onChange={event => { setMine(event.target.checked); setPage(1) }}/>My workflows</label>}
      <SearchBar value={search} onChange={value => { setSearch(value); setPage(1) }}/></div>
    {!archive && <Feedback value={action.feedback}/>}
    <DataState state={state}>
      {items.length ? <div className="workflow-grid">{items.map(row => <Panel key={row.id} className="workflow-card">
        <div className="workflow-card-top"><RowIcon icon={GitBranch}/><Badge value={row.status} text={admin && row.status === 'PUBLISHED' && row.published_version_id !== row.version_id ? 'Published · draft edits' : undefined}/></div>
        <h2>{row.name}</h2><p>{row.description || 'No description added.'}</p>
        {admin && <div className="card-meta"><span>Version {row.version}</span><span>{row.creator}</span><span>{shortDate(row.updated_at)}</span></div>}
        <div className="card-footer">
          <Button as={Link} to={admin ? `/editor/${row.id}` : `/forms/${row.id}`} variant="secondary">{admin ? row.status === 'ARCHIVED' ? 'View workflow' : 'Open editor' : 'Start application'}<ArrowRight size={15}/></Button>
          {admin && <div className="actions"><button type="button" className="icon-button" title="Duplicate workflow" aria-label={`Duplicate ${row.name}`} disabled={action.busy} onClick={() => duplicate(row.id)}><Copy size={16}/></button>
            {row.status !== 'ARCHIVED' && <button type="button" className="icon-button" title="Archive workflow" aria-label={`Archive ${row.name}`} onClick={() => { action.setFeedback(null); setArchive(row) }}><Archive size={16}/></button>}</div>}
        </div>
      </Panel>)}</div> : <Panel><Empty title="No matching workflows" text={admin ? 'Adjust your filters or create a workflow.' : 'Available workflows will appear here.'}/></Panel>}
    </DataState>
    <Pager data={state.data} onPage={setPage}/>
    {archive && <Confirm title={`Archive ${archive.name}?`} label="Archive workflow" busy={action.busy}
      onClose={() => setArchive(null)} onConfirm={archiveItem} feedback={action.feedback}>New applications will close. In-progress executions can continue.</Confirm>}
  </>
}

export function Templates() {
  const state = useData('/templates')
  const action = useAction()
  const navigate = useNavigate()
  async function useTemplate(id) {
    const result = await action.run(() => api.post(`/templates/${id}/use`))
    if (result) navigate(`/editor/${result.workflow.id}`)
  }
  return <>
    <Header title="Workflow templates" subtitle="Start with an executable process and adapt it to your team."/>
    <Feedback value={action.feedback}/>
    <DataState state={state} empty={!state.data?.items.length} title="No templates available">
      <div className="workflow-grid">{state.data?.items.map(row => <Panel className="workflow-card card-rose" key={row.id}>
        <div className="workflow-card-top"><RowIcon icon={BookOpen}/><span className="badge badge-mauve">{row.category}</span></div>
        <h2>{row.name}</h2><p>{row.description}</p>
        <div className="card-footer"><Button variant="secondary" icon={FilePlus2} disabled={action.busy} onClick={() => useTemplate(row.id)}>Use template</Button></div>
      </Panel>)}</div>
    </DataState>
  </>
}

export function Builder() {
  const [prompt, setPrompt] = useState('')
  const [draft, setDraft] = useState(null)
  const [generation, setGeneration] = useState(null)
  const [classification, setClassification] = useState(null)
  const [category, setCategory] = useState('')
  const [opt, setOpt] = useState(false)
  const health = useData('/ml/health')
  const action = useAction()
  async function generate(event) {
    event.preventDefault()
    const result = await action.run(() => api.post('/ml/generate-workflow', { prompt, ...(category ? { category } : {}) }))
    if (result) { setGeneration(result); setDraft(result.workflow); setClassification(null) }
  }
  async function publish() {
    const result = await action.run(() => api.post(`/workflows/${draft.id}/publish`, { revision: draft.revision }), 'Workflow published.')
    if (result) setDraft(result.workflow)
  }
  return <>
    <Header title="AI workflow builder" subtitle="Describe a process in your own words. Review the generated steps before publishing." actions={<Button as={Link} to="/editor" variant="secondary" icon={GitBranch}>Build manually</Button>}/>
    <div className="content-columns">
      <Panel title="Describe your workflow" icon={Sparkles} className="card-rose">
        <form className="form-stack" onSubmit={generate}>
          <TextArea label="Process description" hint="Include who starts the workflow, what they submit, who reviews it and what happens after each decision."
            value={prompt} onChange={event => setPrompt(event.target.value)} rows={10} required maxLength={8000}
            placeholder="Create a student leave approval workflow..."/>
          {health.data && <SelectField label="Workflow category" value={category}
            options={[{value:'',label:'Detect automatically'}, ...health.data.categories.map(item => ({value:item.id,label:item.name}))]}
            onChange={event => setCategory(event.target.value)}/>}
          {classification && <p role="status">{classification.category_name || 'Choose a category to clarify the request.'}
            {classification.confidence != null && ` · ${Math.round(classification.confidence * 100)}% model confidence`}</p>}
          <div className="actions"><Button variant="secondary" disabled={action.busy || !prompt.trim()} onClick={async () => {
            const result = await action.run(() => api.post('/ml/classify-workflow', { prompt }))
            if (result) setClassification(result.classification)
          }}>Detect category</Button><Button type="submit" icon={Sparkles} disabled={action.busy || !prompt.trim()}>{action.busy ? 'Classifying and validating…' : draft ? 'Regenerate workflow' : 'Generate workflow'}</Button></div>
        </form><Feedback value={action.feedback}/>
      </Panel>
      <Panel title="Example prompts" className="card-lilac"><div className="rows">{examples.map(([label, value]) =>
        <button type="button" className="example-option" key={label} onClick={() => setPrompt(value)}><RowIcon icon={FilePlus2}/><span><strong>{label}</strong><small>{value.split('. ')[0]}.</small></span><ArrowRight size={16}/></button>
      )}</div></Panel>
    </div>
    {draft && <Panel title={draft.name} className="generated" action={<Badge value={draft.status}/>}>
      <p><strong>{generation?.source === 'gemini' ? 'Generated using Gemini fallback' : generation?.classification?.model_version
        ? 'Generated using FlowPilot Local ML' : 'Generated using FlowPilot local rules'}</strong>
        {generation?.classification?.category_name && ` · ${generation.classification.category_name}`}</p>
      {generation?.classification?.basis === 'explicit_terms' && <small className="muted">The description named this category directly.</small>}
      {generation?.classification?.basis === 'user_selection' && <small className="muted">Category selected by you.</small>}
      <p>{draft.description}</p>
      {generation?.requirements && <details><summary>Extracted requirements</summary>
        <p>{generation.requirements.fields.map(field => `${field.label}${field.required ? ' (required)' : ''}`).join(', ')}</p>
        <p>Reviewer {generation.requirements.role}{generation.requirements.group ? ` · ${generation.requirements.group}` : ''}</p>
        <p>{Object.entries(generation.requirements.policy).filter(([key]) => !['category','duplicate_fields'].includes(key))
          .map(([key, value]) => `${key.replaceAll('_', ' ')} ${value}`).join(' · ')}</p>
      </details>}
      <div className="node-summary">{draft.definition.nodes.map(node => <span key={node.id}>{node.label}</span>)}</div>
      <p className="muted">{draft.definition.nodes.length} nodes · {draft.definition.edges.length} connections · Graph validation passed</p>
      <div className="actions"><Button as={Link} to={`/editor/${draft.id}`} icon={GitBranch}>Review in visual editor</Button>
        <Button variant="secondary" onClick={() => setOpt(true)}>Optimize draft</Button>
        {draft.status === 'DRAFT' && <><Button variant="secondary" onClick={() => action.setFeedback({ type: 'success', text: 'This draft is already saved in your workflow library.' })}>Save draft</Button>
          <Button variant="secondary" onClick={publish} disabled={action.busy}>Publish workflow</Button></>}</div>
    </Panel>}
    {opt && draft && <OptimizationDialog graph={draft.definition} workflowId={draft.id} onClose={() => setOpt(false)}
      onApply={async definition => {
        const result = await action.run(() => api.put(`/workflows/${draft.id}`, { definition, revision: draft.revision }), 'Optimized draft saved.')
        if (result) { setDraft(result.workflow); setOpt(false) }
      }}/>}
  </>
}
