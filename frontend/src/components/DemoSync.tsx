import { useState } from 'react';
import { Play, RefreshCw, X } from 'lucide-react';
import api from '../services/api';

interface Step { name: string; detail: string; ms: number }
interface SyncResult {
  steps: Step[];
  risk: Record<'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW', number>;
  top: { asset_id: string; risk_level: string; probability: number }[];
}

const RISK_COLOR: Record<string, string> = {
  CRITICAL: 'text-red-400', HIGH: 'text-orange-400', MEDIUM: 'text-yellow-400', LOW: 'text-emerald-400',
};

export default function DemoSync() {
  const [open, setOpen] = useState(false);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<SyncResult | null>(null);
  const [error, setError] = useState('');

  const run = async () => {
    setOpen(true);
    setRunning(true);
    setResult(null);
    setError('');
    try {
      const res = await api.get<SyncResult>('/settings/demo-sync', { timeout: 90000 });
      setResult(res.data);
    } catch {
      setError('The demo sync could not run. Try again in a minute.');
    } finally {
      setRunning(false);
    }
  };

  return (
    <>
      <button
        onClick={run} disabled={running}
        className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium bg-slate-800 text-slate-300 hover:bg-indigo-700 hover:text-white disabled:opacity-60 transition-colors"
      >
        <Play className="w-3 h-3" />
        Run demo sync
      </button>

      {open && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 flex items-center justify-center p-4" onClick={() => setOpen(false)}>
          <div
            role="dialog" aria-label="Demo sync"
            className="w-full max-w-md max-h-[85vh] overflow-y-auto bg-slate-900 border border-slate-700/50 rounded-xl p-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 mb-4">
              <div>
                <h2 className="text-base font-semibold text-white">Demo sync</h2>
                <p className="text-xs text-slate-400 mt-0.5">The real sync pipeline against a mock FaciliWorks server. It uses freshly generated data, so results differ from the dashboard. Nothing is saved.</p>
              </div>
              <button onClick={() => setOpen(false)} aria-label="Close" className="text-slate-500 hover:text-white">
                <X className="w-4 h-4" />
              </button>
            </div>

            {running && (
              <div className="flex items-center gap-2 text-sm text-slate-400" aria-live="polite">
                <RefreshCw className="w-4 h-4 animate-spin text-indigo-400" />
                Fetching, mapping and scoring…
              </div>
            )}
            {error && <p className="text-sm text-red-400">{error}</p>}

            {result && (
              <>
                <ol className="space-y-2">
                  {result.steps.map((step, i) => (
                    <li key={step.name} className="flex gap-3 bg-slate-800/60 rounded-lg px-3 py-2">
                      <span className="text-xs font-semibold text-emerald-400">{i + 1}</span>
                      <div className="flex-1">
                        <p className="text-sm text-white">{step.name}</p>
                        <p className="text-xs text-slate-400">{step.detail}</p>
                      </div>
                      <span className="text-[11px] text-slate-500">{(step.ms / 1000).toFixed(1)}s</span>
                    </li>
                  ))}
                </ol>
                <div className="grid grid-cols-4 gap-2 mt-4 text-center">
                  {Object.entries(result.risk).map(([level, count]) => (
                    <div key={level} className="bg-slate-800/60 rounded-lg py-2">
                      <p className={`text-lg font-bold ${RISK_COLOR[level]}`}>{count}</p>
                      <p className="text-[10px] text-slate-500">{level}</p>
                    </div>
                  ))}
                </div>
                <p className="text-xs text-slate-500 mt-4 mb-1">Highest risk in this run</p>
                {result.top.map((asset) => (
                  <div key={asset.asset_id} className="flex justify-between text-xs py-1 border-b border-slate-800">
                    <span className="text-slate-300">{asset.asset_id}</span>
                    <span className={RISK_COLOR[asset.risk_level]}>{asset.risk_level} · {Math.round(asset.probability * 100)}%</span>
                  </div>
                ))}
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}
