import { Link } from 'react-router-dom'
import { Brand, Button, Empty } from './components'

export function AccountError() {
  return <div className="public-shell"><nav className="public-nav"><Brand/></nav><Empty title="Page unavailable"
    text="Check the address or return to FlowPilot." action={<Button as={Link} to="/">Go home</Button>}/></div>
}
