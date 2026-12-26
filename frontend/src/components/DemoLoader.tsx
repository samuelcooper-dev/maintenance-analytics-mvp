import { useEffect, useState } from 'react';

// Messages by seconds elapsed. The server can take up to a minute to wake.
const STAGES: ReadonlyArray<readonly [number, string]> = [
  [0, 'Connecting to the server'],
  [5, 'Waking the server. A first visit can take up to a minute'],
  [20, 'Still starting up'],
  [40, 'Almost there'],
  [70, 'Taking longer than usual, still trying'],
];

/** Estimated progress: always advancing, fast at first, never reaching 100 on its own. */
export function progressAt(seconds: number): number {
  return (99 * seconds) / (seconds + 15);
}

export default function DemoLoader() {
  const [seconds, setSeconds] = useState<number>(0);

  useEffect(() => {
    const start = Date.now();
    const timer = window.setInterval(() => setSeconds((Date.now() - start) / 1000), 100);
    return () => window.clearInterval(timer);
  }, []);

  const message = STAGES.filter(([from]) => seconds >= from).pop()![1];
  const percent = progressAt(seconds);

  return (
    <div className="fixed inset-0 z-[100] bg-slate-950 flex flex-col items-center justify-center gap-5 px-6 text-center">
      <svg width="120" height="40" viewBox="0 0 120 40" fill="none" aria-hidden="true">
        <path
          d="M2 20H38L46 8L58 34L68 14L74 20H118"
          stroke="#34d399" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"
          pathLength={100} strokeDasharray="35 65"
        >
          <animate attributeName="stroke-dashoffset" from="100" to="0" dur="1.6s" repeatCount="indefinite" />
        </path>
      </svg>
      <div
        role="progressbar" aria-label="Loading demo"
        aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.floor(percent)}
        className="w-64 h-1.5 rounded-full bg-slate-800 overflow-hidden"
      >
        <div className="h-full rounded-full bg-indigo-500" style={{ width: `${percent}%` }} />
      </div>
      <p className="text-sm text-slate-400" aria-live="polite">{message}…</p>
    </div>
  );
}
