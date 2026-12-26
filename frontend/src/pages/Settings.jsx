import { useEffect, useState } from 'react';
import { Bell, CheckCircle2, Link } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

const RULE_LABELS = {
  any_critical: 'Critical asset detected',
  critical_count: 'Critical asset count',
  high_count: 'High risk spike',
  risk_score: 'Risk score threshold',
  no_wo_days: 'No maintenance in 90+ days',
  savings_opportunity: 'Savings opportunity over $10k',
};

const CARD = 'bg-slate-900 border border-slate-700/50 rounded-xl p-5 mb-4';

export default function Settings() {
  const { locationId, hasApiKey } = useAuth();
  const [alerts, setAlerts] = useState(null);

  useEffect(() => {
    if (!locationId) return;
    api.get('/alerts/preview', { params: { location_id: locationId } })
      .then((res) => setAlerts(res.data.alerts))
      .catch(() => setAlerts([]));
  }, [locationId]);

  return (
    <div className="h-full overflow-y-auto px-6 py-6">
      <div className="max-w-2xl mx-auto">
        <h1 className="text-xl font-semibold text-white mb-1">Settings</h1>
        <p className="text-sm text-slate-400 mb-5">The demo is read-only.</p>

        <section className={CARD}>
          <div className="flex items-center gap-2 mb-3">
            <Link className="w-4 h-4 text-indigo-400" />
            <h2 className="text-base font-semibold text-white">FaciliWorks</h2>
            {hasApiKey && (
              <span className="ml-auto flex items-center gap-1 text-xs text-emerald-400">
                <CheckCircle2 className="w-3.5 h-3.5" /> Connected to mock server
              </span>
            )}
          </div>
          <p className="text-sm text-slate-400">
            TrueSignal pulls assets, corrective work and preventive work over the FaciliWorks REST API,
            then scores each asset. Use <span className="text-slate-200">Run demo sync</span> above to watch it.
          </p>
        </section>

        <section className={CARD}>
          <div className="flex items-center gap-2 mb-1">
            <Bell className="w-4 h-4 text-amber-400" />
            <h2 className="text-base font-semibold text-white">Alerts</h2>
          </div>
          <p className="text-sm text-slate-400 mb-3">Rules that would fire today. The demo sends nothing.</p>
          {alerts === null && <p className="text-sm text-slate-500">Checking rules…</p>}
          {alerts?.length === 0 && <p className="text-sm text-slate-500">No rules are triggered.</p>}
          {alerts?.map((alert) => (
            <div key={alert.rule_key} className="bg-slate-800/60 rounded-lg px-3 py-2 mb-2">
              <p className="text-[11px] text-slate-500">{RULE_LABELS[alert.rule_key] ?? alert.rule_key}</p>
              <p className="text-sm text-white">{alert.title}</p>
              <p className="text-xs text-slate-400">{alert.description}</p>
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
