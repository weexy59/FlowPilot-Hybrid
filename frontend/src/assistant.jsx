import { Dialog } from './components'
import { AssistantConsole } from './hybrid'

export function WorkflowAssistant({ graph, onClose }) {
  return <Dialog title="Workflow assistant" onClose={onClose} wide>
    <p>Ask about a step, the result of a rejection or ways to simplify this workflow.</p>
    <AssistantConsole graph={graph}/>
  </Dialog>
}
