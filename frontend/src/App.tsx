import { Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import Landing from './pages/Landing'
import { Login, Register } from './pages/Auth'
import Dashboard from './pages/Dashboard'
import Loop from './pages/Loop'
import Assistant from './pages/Assistant'
import Impact from './pages/Impact'
export default function App() {
  return <Routes>
    <Route path="/" element={<Landing />} /><Route path="/login" element={<Login />} /><Route path="/register" element={<Register />} />
    <Route path="/app" element={<Layout />}>
      <Route index element={<Dashboard />} /><Route path="food" element={<Loop type="FOOD" />} /><Route path="flowers" element={<Loop type="FLOWER" />} />
      <Route path="assistant" element={<Assistant />} /><Route path="impact" element={<Impact />} />
    </Route>
    <Route path="*" element={<Landing />} />
  </Routes>
}
