import { Route, Routes } from 'react-router-dom'
import Layout from './components/Layout.jsx'
import ContractDetail from './pages/ContractDetail.jsx'
import Contracts from './pages/Contracts.jsx'
import Dashboard from './pages/Dashboard.jsx'
import NotFound from './pages/NotFound.jsx'
import Playbook from './pages/Playbook.jsx'
import ReviewHistory from './pages/ReviewHistory.jsx'
import Settings from './pages/Settings.jsx'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="contracts" element={<Contracts />} />
        <Route path="contracts/:id" element={<ContractDetail />} />
        <Route path="playbook" element={<Playbook />} />
        <Route path="review-history" element={<ReviewHistory />} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
