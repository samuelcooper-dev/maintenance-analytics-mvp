import { useState } from 'react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Menu, X } from 'lucide-react';
import DemoSync from './DemoSync';

export default function Nav({ basePath = '' }) {
  const { hasApiKey, isOwnerOrAdmin } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const linkClass = ({ isActive }) =>
    `px-4 py-3 text-sm font-medium border-b-2 transition-colors ${
      isActive
        ? 'border-indigo-500 text-white'
        : 'border-transparent text-slate-400 hover:text-slate-200'
    }`;

  const mobileLinkClass = ({ isActive }) =>
    `block px-4 py-3 text-sm font-medium transition-colors ${
      isActive
        ? 'bg-indigo-500/10 text-indigo-400 border-l-2 border-indigo-500'
        : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
    }`;

  return (
    <nav className="bg-slate-900/90 border-b border-slate-700/50 sticky top-[52px] z-10">
      <div className="px-6 flex items-center justify-between">
        {/* Mobile menu button */}
        <button
          onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
          className="md:hidden p-2 text-slate-400 hover:text-white transition-colors"
          aria-label="Toggle menu"
        >
          {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>

        {/* Desktop nav */}
        <div className="hidden md:flex">
          <NavLink to={`${basePath}/`} end className={linkClass}>Overview</NavLink>
          <NavLink to={`${basePath}/assets`} className={linkClass}>Asset Health</NavLink>
          <NavLink to={`${basePath}/pm-planner`} className={linkClass}>PM Planner</NavLink>
          {isOwnerOrAdmin && (
            <NavLink to={`${basePath}/settings`} className={linkClass}>Settings</NavLink>
          )}
          <NavLink to={`${basePath}/help`} className={linkClass}>Help</NavLink>
        </div>

        {hasApiKey && <DemoSync />}
      </div>

      {/* Mobile menu */}
      {mobileMenuOpen && (
        <div className="md:hidden border-t border-slate-700/50 bg-slate-900">
          <NavLink to={`${basePath}/`} end className={mobileLinkClass} onClick={() => setMobileMenuOpen(false)}>
            Overview
          </NavLink>
          <NavLink to={`${basePath}/assets`} className={mobileLinkClass} onClick={() => setMobileMenuOpen(false)}>
            Asset Health
          </NavLink>
          <NavLink to={`${basePath}/pm-planner`} className={mobileLinkClass} onClick={() => setMobileMenuOpen(false)}>
            PM Planner
          </NavLink>
          {isOwnerOrAdmin && (
            <NavLink to={`${basePath}/settings`} className={mobileLinkClass} onClick={() => setMobileMenuOpen(false)}>
              Settings
            </NavLink>
          )}
          <NavLink to={`${basePath}/help`} className={mobileLinkClass} onClick={() => setMobileMenuOpen(false)}>
            Help
          </NavLink>
        </div>
      )}
    </nav>
  );
}
