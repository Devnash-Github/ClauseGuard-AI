import { Menu } from 'lucide-react'
import { useState } from 'react'
import { Outlet } from 'react-router-dom'
import ConnectionStatus from './ConnectionStatus.jsx'
import Sidebar from './Sidebar.jsx'

export default function Layout() {
  const [navOpen, setNavOpen] = useState(false)

  return (
    <div className="min-h-screen lg:pl-64">
      <Sidebar open={navOpen} onClose={() => setNavOpen(false)} />
      <header className="sticky top-0 z-10 flex h-16 items-center border-b border-slate-200 bg-white px-4 sm:px-8">
        <button
          type="button"
          onClick={() => setNavOpen(true)}
          aria-label="Open navigation"
          aria-expanded={navOpen}
          aria-controls="sidebar"
          className="rounded-md p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
        >
          <Menu className="size-5" />
        </button>
        <div className="ml-auto">
          <ConnectionStatus />
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-8">
        <Outlet />
      </main>
    </div>
  )
}
