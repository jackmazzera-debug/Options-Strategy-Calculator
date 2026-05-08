import { Settings } from '../types';

interface Props {
  settings: Settings;
  setSettings: (s: Settings) => void;
}

export default function SettingsTab({ settings, setSettings }: Props) {
  const update = (field: string, value: any) => {
    setSettings({ ...settings, [field]: value });
  };

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
        <h2 className="text-lg font-semibold text-slate-800 mb-4">Warning Thresholds</h2>
        <div className="space-y-4">
          <SettingRow
            label="Constructive Sale Threshold"
            description="Downside protection % that triggers Section 1259 warning"
            value={Math.abs(settings.constructive_sale_threshold) * 100}
            onChange={(v) => update('constructive_sale_threshold', -(v / 100))}
            suffix="%"
          />
          <SettingRow
            label="QCC ITM Threshold"
            description="In-the-money % for Qualified Covered Call warning"
            value={settings.qcc_itm_threshold * 100}
            onChange={(v) => update('qcc_itm_threshold', v / 100)}
            suffix="%"
          />
          <SettingRow
            label="QCC DTE Threshold"
            description="Days to expiration for QCC warning"
            value={settings.qcc_dte_threshold}
            onChange={(v) => update('qcc_dte_threshold', v)}
            suffix="days"
          />
        </div>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
        <h2 className="text-lg font-semibold text-slate-800 mb-4">Timezone</h2>
        <div className="space-y-4">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="text-sm font-medium text-slate-700">PDF Timestamp Timezone</p>
              <p className="text-xs text-slate-400">Timezone used for generated timestamps in reports</p>
            </div>
            <select
              value={settings.timezone}
              onChange={(e) => update('timezone', e.target.value)}
              className="px-3 py-1.5 border border-slate-300 rounded text-sm bg-white"
            >
              <option value="Pacific/Honolulu">Hawaii (HT)</option>
              <option value="America/Anchorage">Alaska (AKT)</option>
              <option value="America/Los_Angeles">Pacific (PT)</option>
              <option value="America/Denver">Mountain (MT)</option>
              <option value="America/Chicago">Central (CT)</option>
              <option value="America/New_York">Eastern (ET)</option>
            </select>
          </div>
        </div>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
        <h2 className="text-lg font-semibold text-slate-800 mb-4">Rate Overrides</h2>
        <div className="space-y-4">
          <ToggleSetting
            label="Dividend Yield Override"
            enabled={settings.dividend_yield_override !== null}
            onToggle={(on) => update('dividend_yield_override', on ? 0.02 : null)}
          >
            {settings.dividend_yield_override !== null && (
              <input
                type="number"
                step="0.001"
                value={settings.dividend_yield_override * 100}
                onChange={(e) => update('dividend_yield_override', (parseFloat(e.target.value) || 0) / 100)}
                className="w-24 px-2 py-1 border border-slate-300 rounded text-sm"
              />
            )}
          </ToggleSetting>
        </div>
      </div>



    </div>
  );
}

function SettingRow({ label, description, value, onChange, suffix }: {
  label: string;
  description?: string;
  value: number;
  onChange: (v: number) => void;
  suffix: string;
}) {
  return (
    <div className="flex items-center justify-between gap-4">
      <div>
        <p className="text-sm font-medium text-slate-700">{label}</p>
        {description && <p className="text-xs text-slate-400">{description}</p>}
      </div>
      <div className="flex items-center gap-1">
        <input
          type="number"
          step="0.1"
          value={value}
          onChange={(e) => onChange(parseFloat(e.target.value) || 0)}
          className="w-20 px-2 py-1 border border-slate-300 rounded text-sm text-right"
        />
        <span className="text-xs text-slate-500">{suffix}</span>
      </div>
    </div>
  );
}

function ToggleSetting({ label, enabled, onToggle, children }: {
  label: string;
  enabled: boolean;
  onToggle: (on: boolean) => void;
  children?: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-4">
      <div className="flex items-center gap-3">
        <button
          onClick={() => onToggle(!enabled)}
          className={`w-10 h-5 rounded-full transition-colors ${enabled ? 'bg-blue-600' : 'bg-slate-300'}`}
        >
          <div className={`w-4 h-4 rounded-full bg-white shadow transform transition-transform mx-0.5 ${enabled ? 'translate-x-5' : 'translate-x-0'}`} />
        </button>
        <span className="text-sm font-medium text-slate-700">{label}</span>
      </div>
      {children}
    </div>
  );
}
