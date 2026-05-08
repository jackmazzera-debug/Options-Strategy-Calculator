import { useState } from 'react';
import { Position, Settings } from '../types';
import { fetchQuote, fetchDividend } from '../utils/api';
import { DateInput, NumericInput } from '../components/FormattedInputs';

interface Props {
  position: Position;
  setPosition: (p: Position) => void;
  settings: Settings;
  setSettings: (s: Settings) => void;
}

export default function PositionsTab({ position, setPosition, settings, setSettings }: Props) {
  const [loading, setLoading] = useState(false);
  const [warnings, setWarnings] = useState<string[]>([]);

  const handleFetch = async () => {
    if (!position.ticker) return;
    setLoading(true);
    setWarnings([]);
    const w: string[] = [];
    try {
      const quote = await fetchQuote(position.ticker);
      if (quote.warnings?.length) w.push(...quote.warnings);
      const div = await fetchDividend(position.ticker);
      if (div.warnings?.length) w.push(...div.warnings);

      setPosition({
        ...position,
        spot_price: quote.spot ?? position.spot_price,
        dividend_yield: div.dividend_yield ?? position.dividend_yield,
      });
    } catch (e: any) {
      w.push(`Fetch failed: ${e.message || 'Unknown error'}`);
    }
    setWarnings(w);
    setLoading(false);
  };

  const update = (field: string, value: any) => {
    setPosition({ ...position, [field]: value });
  };

  const inputCls = "w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:ring-2 focus:ring-blue-500 focus:border-blue-500";

  const formatDate = (iso: string): string => {
    if (!iso) return '—';
    const parts = iso.split('-');
    if (parts.length === 3) return `${parts[1]}/${parts[2]}/${parts[0]}`;
    return iso;
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
        <h2 className="text-lg font-semibold text-slate-800 mb-4">Position Details</h2>

        {warnings.length > 0 && (
          <div className="mb-4 p-3 bg-amber-50 border border-amber-200 rounded-lg">
            {warnings.map((w, i) => (
              <p key={i} className="text-sm text-amber-700">{w}</p>
            ))}
          </div>
        )}

        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Client Name (optional)</label>
            <input
              type="text"
              value={position.client_name || ''}
              onChange={(e) => update('client_name', e.target.value)}
              className={inputCls}
              placeholder="Not stored beyond session"
            />
          </div>

          <div className="flex gap-3 items-end">
            <div className="flex-1">
              <label className="block text-sm font-medium text-slate-700 mb-1">Ticker</label>
              <input
                type="text"
                value={position.ticker}
                onChange={(e) => update('ticker', e.target.value.toUpperCase())}
                className={inputCls}
                placeholder="AAPL"
              />
            </div>
            <button
              onClick={handleFetch}
              disabled={loading || !position.ticker}
              className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {loading ? 'Fetching...' : 'Fetch Data'}
            </button>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Shares</label>
              <NumericInput
                value={position.shares || undefined}
                onChange={(v) => update('shares', v || 0)}
                className={inputCls}
                integer
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Cost Basis / Share</label>
              <NumericInput
                value={position.cost_basis || undefined}
                onChange={(v) => update('cost_basis', v || 0)}
                className={inputCls}
                decimals={2}
                prefix="$"
              />
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Purchase Date</label>
            <DateInput
              value={position.purchase_date}
              onChange={(v) => update('purchase_date', v)}
              className={inputCls}
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Current Price (override)</label>
              <NumericInput
                value={position.spot_price}
                onChange={(v) => update('spot_price', v)}
                className={inputCls}
                decimals={2}
                prefix="$"
                placeholder="Auto-fetched"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Div Yield (override)</label>
              <NumericInput
                value={position.dividend_yield}
                onChange={(v) => update('dividend_yield', v)}
                className={inputCls}
                decimals={4}
                placeholder="Auto-fetched"
              />
            </div>
          </div>

          <div className="border-t border-slate-200 pt-4 mt-4">
            <h3 className="text-sm font-semibold text-slate-700 mb-3">Tax Rates</h3>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">STCG Rate (%)</label>
                <NumericInput
                  value={settings.tax_stcg ? settings.tax_stcg * 100 : undefined}
                  onChange={(v) => setSettings({ ...settings, tax_stcg: (v || 0) / 100 })}
                  className={inputCls}
                  decimals={1}
                  placeholder="37"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">LTCG Rate (%)</label>
                <NumericInput
                  value={settings.tax_ltcg ? settings.tax_ltcg * 100 : undefined}
                  onChange={(v) => setSettings({ ...settings, tax_ltcg: (v || 0) / 100 })}
                  className={inputCls}
                  decimals={1}
                  placeholder="20"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">State Tax (%)</label>
                <NumericInput
                  value={settings.tax_state ? settings.tax_state * 100 : undefined}
                  onChange={(v) => setSettings({ ...settings, tax_state: (v || 0) / 100 })}
                  className={inputCls}
                  decimals={1}
                  placeholder="5"
                />
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
        <h2 className="text-lg font-semibold text-slate-800 mb-4">Position Summary</h2>
        <div className="space-y-3">
          <SummaryRow label="Ticker" value={position.ticker || '—'} />
          <SummaryRow label="Shares" value={position.shares ? position.shares.toLocaleString() : '—'} />
          <SummaryRow label="Cost Basis" value={position.cost_basis != null ? `$${position.cost_basis.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '—'} />
          <SummaryRow label="Current Price" value={position.spot_price ? `$${position.spot_price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '—'} />
          <SummaryRow label="Dividend Yield" value={position.dividend_yield ? `${(position.dividend_yield * 100).toFixed(2)}%` : '—'} />
          <SummaryRow label="Purchase Date" value={formatDate(position.purchase_date)} />
          {position.spot_price != null && position.cost_basis != null ? (
            <>
              <hr className="border-slate-200" />
              <SummaryRow
                label="Unrealized Gain"
                value={`$${((position.spot_price - position.cost_basis) * position.shares).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
                highlight={(position.spot_price - position.cost_basis) >= 0}
              />
              <SummaryRow
                label="Position Value"
                value={`$${(position.spot_price * position.shares).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
              />
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function SummaryRow({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) {
  return (
    <div className="flex justify-between items-center py-1">
      <span className="text-sm text-slate-500">{label}</span>
      <span className={`text-sm font-medium ${highlight === true ? 'text-emerald-600' : highlight === false ? 'text-red-600' : 'text-slate-800'}`}>
        {value}
      </span>
    </div>
  );
}
