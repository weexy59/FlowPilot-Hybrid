import { Plus, Sparkles, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { api, useAction, useData } from './api'
import { Button, Empty, Feedback, Field, SelectField, TextArea, titleCase } from './components'

export const operators = ['equals','not_equals','greater_than','less_than','greater_or_equal','less_or_equal','contains','is_empty','is_not_empty']
export const formTypes = ['text', 'textarea', 'number', 'email', 'date', 'select', 'radio', 'checkbox', 'file']
const labeled = values => values.map(value => ({ value, label: titleCase(value) }))
export const newField = name => ({ name, label: 'New field', type: 'text', required: false, options: [], min: null, max: null, max_length: 2000 })

function Check({ label, checked, onChange }) {
  return <label className="check"><input type="checkbox" checked={checked} onChange={event => onChange(event.target.checked)}/>{label}</label>
}
function CommaList({ label, value, onChange, hint }) {
  return <Field label={label} hint={hint} defaultValue={value.join(', ')}
    onBlur={event => onChange(event.target.value.split(',').map(item => item.trim()).filter(Boolean))}/>
}
function ChoiceRules({ config, change }) {
  const ruleField = { event: 'event', club: 'club', admission: 'course' }[config.policy?.category]
  const options = config.fields?.find(field => field.name === ruleField)?.options || []
  if (!options.length) return null
  const rules = config.policy.choice_rules || {}
  return <details className="field-settings"><summary>Rules by {ruleField}</summary><div className="form-stack">
    {options.map(option => <fieldset className="radio-group" key={option}><legend>{option}</legend>
      {(ruleField === 'event' ? [['capacity','Seat capacity'], ['minimum_semester','Minimum semester']]
        : ruleField === 'club' ? [['minimum_semester','Minimum semester']] : [['minimum_marks','Minimum marks percent']]).map(([key,label]) =>
        <Field key={key} label={`${option} ${label.toLowerCase()}`} type="number" min={key === 'minimum_marks' ? 0 : 1}
          placeholder="Use default rule" value={rules[option]?.[key] ?? ''}
          onChange={event => change('policy', { ...config.policy, choice_rules: {
            ...rules, [option]: { ...rules[option], [key]: event.target.value === '' ? null : Number(event.target.value) },
          }})}/>
      )}
    </fieldset>)}
  </div></details>
}
function FormSettings({ config, change, disabled, nodeId }) {
  const fields = config.fields || []
  function update(index, patch) {
    change('fields', fields.map((field, i) => i === index ? { ...field, ...patch } : field))
  }
  return <>
    <Field label="Form title" value={config.title || ''} onChange={e => change('title', e.target.value)}/>
    <TextArea label="Form description" rows={2} value={config.description || ''} onChange={e => change('description', e.target.value)}/>
    <Field label="Workflow category" value={config.category || ''} onChange={e => change('category', e.target.value)}/>
    <Check label="Allow incomplete submissions for correction" checked={Boolean(config.allow_corrections)} onChange={value => change('allow_corrections', value)}/>
    {config.policy && <details className="field-settings"><summary>Category rules</summary><div className="form-stack">
      {([
        ['capacity', 'Event capacity', 1, 100000],
        ['minimum_semester', 'Minimum semester', 1, 12],
        ['minimum_marks', 'Minimum marks percent', 0, 100],
        ['escalation_threshold', 'Escalation threshold', 0, 1000000000],
      ]).filter(([key]) => config.policy[key] != null).map(([key, label, min, max]) =>
        <Field key={key} label={label} type="number" min={min} max={max} value={config.policy[key] ?? ''}
          onChange={event => change('policy', { ...config.policy, [key]: Number(event.target.value) })}/>)}
      <Field label="Application deadline" type="date" value={config.policy.deadline || ''}
        onChange={event => change('policy', { ...config.policy, deadline: event.target.value || null })}/>
      <CommaList label="Duplicate matching field keys" value={config.policy.duplicate_fields || []}
        onChange={value => change('policy', { ...config.policy, duplicate_fields: value })}/>
      <ChoiceRules config={config} change={change}/>
      {config.policy.category === 'leave' && <small>Leave duration is calculated from the start and end dates.</small>}
    </div></details>}
    <div className="node-field-heading"><strong>Form fields</strong><Button variant="secondary" icon={Plus} disabled={disabled} onClick={() => {
      let index = fields.length + 1
      while (fields.some(field => field.name === `field_${index}`)) index += 1
      change('fields', [...fields, newField(`field_${index}`)])
    }}>Add field</Button></div>
    {fields.map((field, index) => <details key={`${nodeId}-${index}`} className="field-settings" open={fields.length === 1 || undefined}>
      <summary>{field.label || 'Untitled field'}</summary>
      <div className="form-stack">
        <Field label="Field label" value={field.label} onChange={e => update(index, { label: e.target.value })}/>
        <Field label="Field key" hint="Use letters, numbers and underscores." value={field.name} onChange={e => update(index, { name: e.target.value })}/>
        <SelectField label="Field type" value={field.type} options={labeled(formTypes)} onChange={e => update(index, { type: e.target.value })}/>
        <Check label="Required field" checked={Boolean(field.required)} onChange={value => update(index, { required: value })}/>
        {['radio', 'select'].includes(field.type) && <CommaList label="Options" value={field.options || []} onChange={value => update(index, { options: value })}/>}
        {field.type === 'number' && <>{['min', 'max'].map(key => <Field key={key} label={key === 'min' ? 'Minimum' : 'Maximum'} type="number" value={field[key] ?? ''} onChange={e => update(index, { [key]: e.target.value === '' ? null : Number(e.target.value) })}/>)}</>}
        {['text', 'textarea', 'email'].includes(field.type) && <Field label="Maximum characters" type="number" min={1} max={10000} value={field.max_length ?? 2000} onChange={e => update(index, { max_length: Number(e.target.value) })}/>}
        <Button variant="secondary" icon={Trash2} onClick={() => change('fields', fields.filter((_, i) => i !== index))}>Remove field</Button>
      </div>
    </details>)}
    <CommaList label="Date ranges" value={(config.date_ranges || []).map(pair => pair.join(':'))}
      hint="Use start_key:end_key, separated by commas." onChange={values => change('date_ranges', values.map(item => item.split(':').map(value => value.trim())))}/>
    <CommaList label="Urgency field keys" value={config.urgency_fields || []} hint="Comma-separated list of text fields to analyze." onChange={value => change('urgency_fields', value)}/>
  </>
}
function Scalar({ value, onChange, label }) {
  const type = value === null || value === undefined ? 'empty' : typeof value
  return <>
    <SelectField label={`${label} type`} options={labeled(['string', 'number', 'boolean', 'empty'])} value={type} onChange={e => onChange(({ string: '', number: 0, boolean: false, empty: null })[e.target.value])}/>
    {type === 'boolean' && <SelectField label={label} value={String(value)} options={['false', 'true']} onChange={e => onChange(e.target.value === 'true')}/>}
    {(type === 'string' || type === 'number') && <Field label={label} value={value} type={type === 'number' ? 'number' : 'text'} onChange={e => onChange(type === 'number' ? Number(e.target.value) : e.target.value)}/>}
  </>
}
function ApprovalSettings({ config, change }) {
  const users = useData('/users')
  const role = config.assigned_role || 'FACULTY'
  return <>
    <SelectField label="Assigned role" options={[...labeled(['FACULTY', 'ADMIN']), { value: 'HOD', label: 'Head of Department' }]} value={role}
      onChange={e => change({ assigned_role: e.target.value, assigned_user: null, department: null })}/>
    <SelectField label="Assigned user" value={config.assigned_user || ''} options={[{ value: '', label: 'Any eligible reviewer' }, ...(users.data?.items || [])
      .filter(user => user.active && user.role === role).map(user => ({ value: user.id, label: user.name }))]}
      onChange={e => change({ assigned_user: e.target.value || null })}/>
    <Field label="Assigned department or group" hint={role === 'HOD' ? 'Leave blank to use the requester’s department.' : undefined}
      value={config.department || ''} onChange={e => change({ department: e.target.value || null })}/>
    <TextArea label="Instructions" value={config.instructions || ''} rows={3} onChange={e => change({ instructions: e.target.value })}/>
    {['APPROVED', 'REJECTED'].map(option => <Check key={option} label={`Allow ${option === 'APPROVED' ? 'approval' : 'rejection'}`}
      checked={(config.decisions || []).includes(option)} onChange={checked => {
        const decisions = config.decisions || []
        change({ decisions: checked ? [...decisions, option] : decisions.filter(value => value !== option) })
      }}/>)}
    <Check label="Require a rejection reason" checked={config.require_rejection_reason ?? true} onChange={value => change({ require_rejection_reason: value })}/>
  </>
}
function NotificationSettings({ config, change, variables }) {
  const action = useAction()
  const [prompt, setPrompt] = useState('')
  async function draft() {
    const result = await action.run(() => api.post('/ai/draft-notification', { prompt }))
    if (result) change({ title: result.title, message: result.message })
  }
  const preview = (config.message || '').replace(/\{\{\s*([\w.]+)\s*\}\}/g, (_, key) => key === 'status' ? 'APPROVED' : `[${key.split('.').at(-1)}]`)
  return <>
    <SelectField label="Recipient" options={labeled(['requester','faculty','admin'])} value={config.recipient || 'requester'} onChange={e => change({ recipient: e.target.value })}/>
    <Field label="Notification title" value={config.title || ''} onChange={e => change({ title: e.target.value })}/>
    <TextArea label="Message template" rows={4} value={config.message || ''} onChange={e => change({ message: e.target.value })}
      hint={`Variables: ${variables.map(key => `{{${key}}}`).join(', ')}`}/>
    <div className="preview-block"><small>Preview</small><p>{preview || 'Enter a message to preview it.'}</p></div>
    <details className="field-settings"><summary>Draft notification with AI</summary><div className="form-stack">
      <TextArea label="Notification instructions" rows={3} value={prompt} onChange={e => setPrompt(e.target.value)}/>
      <Button variant="secondary" icon={Sparkles} disabled={!prompt.trim() || action.busy} onClick={draft}>{action.busy ? 'Drafting…' : 'Draft message'}</Button>
      <Feedback value={action.feedback}/>
    </div></details>
  </>
}
export function NodeSettings({ node, update, remove, disabled, variables }) {
  if (!node) return <Empty title="No node selected" text="Select a node to edit its properties."/>
  const config = node.config
  function change(key, value) {
    update({ config: { ...config, ...(typeof key === 'string' ? { [key]: value } : key) } })
  }
  return <fieldset className="properties-fields form-stack" disabled={disabled} key={node.id}>
    <Field label="Node name" value={node.label} onChange={e => update({ label: e.target.value })}/>
    <div className="node-coordinates"><small>{titleCase(node.type)}</small><code>{node.id}</code></div>
    {node.type === 'FORM' && <FormSettings config={config} change={change} disabled={disabled} nodeId={node.id}/>}
    {node.type === 'APPROVAL' && <ApprovalSettings config={config} change={change}/>}
    {node.type === 'CONDITION' && <>
      <Field label="Context variable" value={config.variable || ''} onChange={e => change('variable', e.target.value)} hint={variables.join(', ')}/>
      <SelectField label="Operator" options={labeled(operators)} value={config.operator || 'equals'} onChange={e => change('operator', e.target.value)}/>
      {!['is_empty', 'is_not_empty'].includes(config.operator) && <Scalar label="Comparison value" value={config.value} onChange={value => change('value', value)}/>}
      <small>Connect the True and False handles on the canvas.</small>
    </>}
    {node.type === 'ACTION' && <>
      <SelectField label="Action" options={labeled(['set_status', 'set_record', 'event_registration'])} value={config.action || 'set_status'} onChange={e => change({ action: e.target.value, value: e.target.value === 'set_status' ? 'APPROVED' : e.target.value === 'event_registration' ? null : '', key: null })}/>
      {config.action === 'set_record' ? <><Field label="Application record key" value={config.key || ''} onChange={e => change('key', e.target.value)}/><Scalar label="Value" value={config.value} onChange={value => change('value', value)}/></>
        : config.action === 'event_registration' ? <p className="muted">Allocate one seat or waitlist the requester based on the event policy and previous registration.</p>
        : <SelectField label="Application status" value={config.value || 'APPROVED'} options={labeled(['PENDING','APPROVED','REJECTED','CONFIRMED','WAITLISTED','INELIGIBLE','DUPLICATE'])} onChange={e => change('value', e.target.value)}/>}
    </>}
    {node.type === 'NOTIFICATION' && <NotificationSettings config={config} change={change} variables={variables}/>}
    {node.type === 'DELAY' && <Field label="Delay in seconds" type="number" min={1} max={2592000} value={config.seconds ?? 60} onChange={e => change('seconds', Number(e.target.value))} hint="Runs resume after this duration when the worker next polls."/>}
    {node.type === 'END' && <><SelectField label="Final application status" options={labeled(['COMPLETED','APPROVED','REJECTED','CONFIRMED','WAITLISTED','INELIGIBLE','DUPLICATE'])} value={config.status || 'COMPLETED'} onChange={e => change('status', e.target.value)}/>
      <TextArea label="Completion message" rows={3} value={config.message || ''} onChange={e => change('message', e.target.value)}/></>}
    {node.type === 'APPLICATION_ANALYSIS' && <p className="muted">Use analysis results in downstream conditions. Priority recommendations support human review.</p>}
    <Button variant="secondary" icon={Trash2} onClick={remove}>Delete node</Button>
  </fieldset>
}
