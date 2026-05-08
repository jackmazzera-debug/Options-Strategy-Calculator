import { useState, useEffect } from 'react';
import PositionsTab from './pages/PositionsTab';
import OptionsTab from './pages/OptionsTab';
import SettingsTab from './pages/SettingsTab';
import GuideTab from './pages/GuideTab';
import PasswordGate, { isAccessGranted } from './components/PasswordGate';
import { Position, Leg, Settings, DEFAULT_SETTINGS, ComputeResult } from './types';

const TABS = ['Positions', 'Options', 'Settings', 'Guide'] as const;
type Tab = (typeof TABS)[number];

export default function App() {
  const [access, setAccess] = useState(isAccessGranted);
  const [tab, setTab] = useState<Tab>('Positions');
  const [position, setPosition] = useState<Position>({
    ticker: '',
    shares: 0,
    purchase_date: '',
    cost_basis: 0,
  });
  const [legs, setLegs] = useState<Leg[]>([]);
  const [settings, setSettings] = useState<Settings>(DEFAULT_SETTINGS);
  const [computeResult, setComputeResult] = useState<ComputeResult | null>(null);

  useEffect(() => {
    const handleUnauth = () => setAccess(false);
    window.addEventListener('oa:unauthorized', handleUnauth);
    return () => window.removeEventListener('oa:unauthorized', handleUnauth);
  }, []);

  if (!access) {
    return <PasswordGate onGranted={() => setAccess(true)} />;
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="bg-slate-900 text-white shadow-lg">
        <div className="max-w-7xl mx-auto px-4 py-4 flex items-center justify-between">
          <h1 className="text-xl font-bold tracking-tight">Options Overlay Analyzer</h1>
          <nav className="flex gap-1">
            {TABS.map((t) => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${
                  tab === t
                    ? 'bg-blue-600 text-white'
                    : 'text-slate-300 hover:bg-slate-700 hover:text-white'
                }`}
              >
                {t}
              </button>
            ))}
          </nav>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 py-6">
        {tab === 'Positions' && (
          <PositionsTab position={position} setPosition={(p) => { setPosition(p); setComputeResult(null); }} settings={settings} setSettings={setSettings} />
        )}
        {tab === 'Options' && (
          <OptionsTab
            position={position}
            legs={legs}
            setLegs={setLegs}
            settings={settings}
            computeResult={computeResult}
            setComputeResult={setComputeResult}
          />
        )}
        {tab === 'Settings' && (
          <SettingsTab settings={settings} setSettings={setSettings} />
        )}
        {tab === 'Guide' && (
          <GuideTab />
        )}
      </main>
    </div>
  );
}
