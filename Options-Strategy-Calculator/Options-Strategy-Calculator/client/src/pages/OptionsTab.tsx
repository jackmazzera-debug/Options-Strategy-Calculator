import { useState, useCallback, useMemo } from 'react';
import { Position, Leg, Settings, ComputeResult, OptionChain, GridPoint } from '../types';
import { fetchOptionsChain, computeOptions, downloadOptionsPdf, downloadOptionsCsv } from '../utils/api';
import PayoffChart from '../components/PayoffChart';
import { DateInput, NumericInput } from '../components/FormattedInputs';

interface Props {
  position: Position;
  legs: Leg[];
  setLegs: (l: Leg[]) => void;
  settings: Settings;
  computeResult: ComputeResult | null;
  setComputeResult: (r: ComputeResult | null) => void;
}

export default function OptionsTab({ position, legs, setLegs, settings, computeResult, setComputeResult }: Props) {
  const [chain, setChain] = useState<OptionChain | null>(null);
  const [chainLoading, setChainLoading] = useState(false);
  const [computing, setComputing] = useState(false);
  const [selectedExp, setSelectedExp] = useState('');
  const [warnings, setWarnings] = useState<string[]>([]);
  const [pdfLoading, setPdfLoading] = useState(false);
  const [csvLoading, setCsvLoading] = useState(false);

  const loadChain = useCallback(async () => {
    if (!position.ticker) return;
    setChainLoading(true);
    try {
      const data = await fetchOptionsChain(position.ticker);
      setChain(data);
      if (data.expirations?.length) setSelectedExp(data.expirations[0]);
      if (data.warnings?.length) setWarnings(data.warnings);
    } catch (e: any) {
      setWarnings([`Chain fetch failed: ${e.message}`]);
    }
    setChainLoading(false);
  }, [position.ticker]);

  const addLeg = (entry: any, type: 'call' | 'put') => {
    setComputeResult(null);
    const mid = entry.bid && entry.ask ? (entry.bid + entry.ask) / 2 : entry.lastPrice;
    setLegs([...legs, {
      option_type: type,
      side: type === 'call' ? 'short' : 'long',
      strike: entry.strike,
      expiration: selectedExp,
      contracts: 1,
      premium: parseFloat(mid.toFixed(2)),
      iv: parseFloat((entry.impliedVolatility || 0.30).toFixed(4)),
    }]);
  };

  const updateLeg = (idx: number, field: string, value: any) => {
    setComputeResult(null);
    const updated = [...legs];
    updated[idx] = { ...updated[idx], [field]: value };
    setLegs(updated);
  };

  const removeLeg = (idx: number) => {
    setComputeResult(null);
    setLegs(legs.filter((_, i) => i !== idx));
  };

  const handleCompute = async () => {
    if (!position.spot_price || !position.shares || legs.length === 0) {
      setWarnings(['Fill position (ticker, shares, current price) and add at least one leg']);
      return;
    }
    setComputing(true);
    setWarnings([]);
    try {
      const payload = { position, legs, settings };
      const result = await computeOptions(payload);
      setComputeResult(result);
      const w: string[] = [];
      result.warnings?.forEach((wr: any) => w.push(wr.message));
      if (w.length) setWarnings(w);
    } catch (e: any) {
      setWarnings([`Compute failed: ${e.message}`]);
    }
    setComputing(false);
  };

  const handlePdf = async () => {
    setPdfLoading(true);
    try {
      const blob = await downloadOptionsPdf({ position, legs, settings });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `options_analysis_${position.ticker}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e: any) {
      setWarnings([`PDF download failed: ${e.message}`]);
    }
    setPdfLoading(false);
  };

  const handleCsv = async () => {
    setCsvLoading(true);
    try {
      const blob = await downloadOptionsCsv({ position, legs, settings });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `options_data_${position.ticker}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e: any) {
      setWarnings([`CSV download failed: ${e.message}`]);
    }
    setCsvLoading(false);
  };

  const underlyingGrid = useMemo((): GridPoint[] => {
    const spot = position.spot_price;
    const shares = position.shares;
    const costBasis = position.cost_basis;
    if (!spot || !shares || costBasis == null) return [];
    const range = 0.30;
    const step = 0.01;
    const low = Math.max(spot * (1 - range), 0.01);
    const high = spot * (1 + range);
    const points: GridPoint[] = [];
    for (let p = low; p <= high + 0.01; p += spot * step) {
      const underlyingPnl = (p - costBasis) * shares;
      points.push({
        price: parseFloat(p.toFixed(2)),
        strategy_pnl: 0,
        underlying_pnl: underlyingPnl,
        combined_pnl: underlyingPnl,
        pct_return: costBasis !== 0 ? (p - costBasis) / costBasis : 0,
      });
    }
    return points;
  }, [position.spot_price, position.shares, position.cost_basis]);

  const positionGrid = useMemo((): GridPoint[] => {
    if (!computeResult?.grid) return [];
    return computeResult.grid.map(g => ({
      price: g.price,
      strategy_pnl: g.strategy_pnl,
      underlying_pnl: g.underlying_pnl,
      combined_pnl: g.combined_pnl,
      pct_return: g.pct_return,
    }));
  }, [computeResult?.grid]);

  const chainData = chain && selectedExp && chain.chains[selectedExp];

  const straddleRows = useMemo(() => {
    if (!chainData) return [];
    const callMap = new Map<number, typeof chainData.calls[0]>();
    const putMap = new Map<number, typeof chainData.puts[0]>();
    chainData.calls.forEach(c => callMap.set(c.strike, c));
    chainData.puts.forEach(p => putMap.set(p.strike, p));
    const allStrikes = Array.from(new Set([...callMap.keys(), ...putMap.keys()])).sort((a, b) => a - b);
    return allStrikes.map(strike => ({
      strike,
      call: callMap.get(strike) || null,
      put: putMap.get(strike) || null,
    }));
  }, [chainData]);

  const displayGrid = (computeResult && computeResult.legs.length > 0) ? computeResult.grid : underlyingGrid;
  const hasChart = displayGrid.length > 0;

  return (
    <div className="space-y-6">
      {position.ticker && (
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 px-5 py-3 flex items-center gap-4 flex-wrap">
          <span className="text-lg font-bold text-slate-800">{position.ticker}</span>
          {position.spot_price ? (
            <span className="text-lg font-semibold text-emerald-600">${position.spot_price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span>
          ) : (
            <span className="text-sm text-slate-400">No price data — fetch on Positions tab</span>
          )}
          {position.spot_price != null && position.cost_basis != null ? (
            <>
              <span className={`text-sm font-medium ${position.spot_price >= position.cost_basis ? 'text-emerald-600' : 'text-red-500'}`}>
                G/L: {position.spot_price >= position.cost_basis ? '+' : ''}${((position.spot_price - position.cost_basis) * (position.shares || 0)).toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 0 })} ({position.cost_basis !== 0 ? `${position.spot_price >= position.cost_basis ? '+' : ''}${((position.spot_price - position.cost_basis) / position.cost_basis * 100).toLocaleString(undefined, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%` : 'N/A'})
              </span>
            </>
          ) : null}
          {position.shares ? (
            <>
              <span className="text-slate-300">|</span>
              <span className="text-sm text-slate-600">{position.shares.toLocaleString()} shares</span>
              <span className="text-sm font-medium text-slate-700">{Math.floor(position.shares / 100).toLocaleString()} contracts</span>
            </>
          ) : null}
        </div>
      )}
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-4">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-semibold text-slate-800">Options Chain</h2>
          <div className="flex items-center gap-3">
            {chain && (
              <select
                value={selectedExp}
                onChange={(e) => setSelectedExp(e.target.value)}
                className="px-2 py-1.5 border border-slate-300 rounded-lg text-sm"
              >
                {chain.expirations.map((exp) => (
                  <option key={exp} value={exp}>{exp}</option>
                ))}
              </select>
            )}
            <button
              onClick={loadChain}
              disabled={chainLoading || !position.ticker}
              className="px-3 py-1.5 bg-blue-600 text-white text-xs font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50"
            >
              {chainLoading ? 'Loading...' : 'Load Chain'}
            </button>
          </div>
        </div>

        {chain?.market_closed && (
          <div className="mb-3 px-3 py-2 bg-amber-50 border border-amber-200 rounded-lg flex items-center gap-2">
            <svg className="w-4 h-4 text-amber-500 flex-shrink-0" fill="currentColor" viewBox="0 0 20 20"><path fillRule="evenodd" d="M8.485 2.495c.673-1.167 2.357-1.167 3.03 0l6.28 10.875c.673 1.167-.17 2.625-1.516 2.625H3.72c-1.347 0-2.189-1.458-1.515-2.625L8.485 2.495zM10 6a.75.75 0 01.75.75v3.5a.75.75 0 01-1.5 0v-3.5A.75.75 0 0110 6zm0 9a1 1 0 100-2 1 1 0 000 2z" clipRule="evenodd"/></svg>
            <span className="text-xs text-amber-800 font-medium">CBOE options market is closed. Bid/Ask show last traded prices. IV is computed via Black-Scholes solver from last available prices.</span>
          </div>
        )}

        {straddleRows.length > 0 && (
          <div className="max-h-[420px] overflow-y-auto text-xs">
            <table className="w-full border-collapse table-fixed">
              <thead className="sticky top-0 z-10">
                <tr>
                  <th colSpan={6} className="px-1 py-1.5 text-center text-blue-700 border-b-2 border-blue-200 bg-blue-50 text-xs font-semibold">Calls</th>
                  <th className="px-1 py-1.5 text-center font-bold border-b-2 border-slate-400 bg-slate-200 text-xs">Strike</th>
                  <th colSpan={6} className="px-1 py-1.5 text-center text-rose-700 border-b-2 border-rose-200 bg-rose-50 text-xs font-semibold">Puts</th>
                </tr>
                <tr className="text-[10px] uppercase tracking-wider text-slate-500">
                  <th className="px-1.5 py-1 text-center bg-blue-50/50 w-[7%]">% ITM</th>
                  <th className="px-1.5 py-1 text-center bg-blue-50/50 w-[7%]">OI</th>
                  <th className="px-1.5 py-1 text-center bg-blue-50/50 w-[6%]">Vol</th>
                  <th className="px-1.5 py-1 text-center bg-blue-50/50 w-[6%]">IV</th>
                  <th className="px-1.5 py-1 text-center bg-blue-50/50 w-[7%]">Bid</th>
                  <th className="px-1.5 py-1 text-center bg-blue-50/50 w-[7%]">Ask</th>
                  <th className="px-1.5 py-1 text-center bg-slate-200 w-[14%]"></th>
                  <th className="px-1.5 py-1 text-center bg-rose-50/50 w-[7%]">Bid</th>
                  <th className="px-1.5 py-1 text-center bg-rose-50/50 w-[7%]">Ask</th>
                  <th className="px-1.5 py-1 text-center bg-rose-50/50 w-[6%]">IV</th>
                  <th className="px-1.5 py-1 text-center bg-rose-50/50 w-[6%]">Vol</th>
                  <th className="px-1.5 py-1 text-center bg-rose-50/50 w-[7%]">OI</th>
                  <th className="px-1.5 py-1 text-center bg-rose-50/50 w-[7%]">% ITM</th>
                </tr>
              </thead>
              <tbody>
                {straddleRows.map((row, i) => {
                  const spot = position.spot_price || 0;
                  const isATM = spot && Math.abs(row.strike - spot) <= (spot * 0.01);
                  const pctFromSpot = spot ? ((row.strike - spot) / spot) * 100 : 0;
                  const callItm = spot ? row.strike < spot : false;
                  const putItm = spot ? row.strike > spot : false;
                  const itmLabel = (isItm: boolean) => {
                    const abs = Math.abs(pctFromSpot).toFixed(1);
                    if (Math.abs(pctFromSpot) < 0.5) return 'ATM';
                    return isItm ? `${abs}% ITM` : `${abs}% OTM`;
                  };
                  const itmColor = (isItm: boolean) => {
                    if (Math.abs(pctFromSpot) < 0.5) return 'text-amber-600 font-semibold';
                    return isItm ? 'text-emerald-600' : 'text-slate-400';
                  };
                  return (
                    <tr key={i} className={`border-t border-slate-100 hover:bg-slate-50 ${isATM ? 'bg-yellow-50' : ''} ${callItm ? 'bg-blue-50/30' : ''}`}>
                      <td className={`px-1.5 py-1 text-center text-[10px] ${itmColor(callItm)}`}>{spot ? itmLabel(callItm) : '—'}</td>
                      <td className="px-1.5 py-1 text-center text-slate-500">{row.call?.openInterest?.toLocaleString() ?? '—'}</td>
                      <td className="px-1.5 py-1 text-center text-slate-500">{row.call?.volume?.toLocaleString() ?? '—'}</td>
                      <td className="px-1.5 py-1 text-center">{row.call && row.call.impliedVolatility ? `${(row.call.impliedVolatility * 100).toFixed(0)}%` : '—'}</td>
                      <td className="px-1.5 py-1 text-center text-blue-700 font-medium">{row.call?.bid.toFixed(2) ?? '—'}</td>
                      <td className="px-1.5 py-1 text-center text-blue-700 font-medium">{row.call?.ask.toFixed(2) ?? '—'}</td>
                      <td className="px-1.5 py-1 text-center font-bold bg-slate-50 border-x border-slate-200">
                        <div className="flex items-center justify-center gap-1">
                          {row.call && (
                            <button onClick={() => addLeg(row.call!, 'call')} className="px-1 py-0.5 bg-blue-100 text-blue-700 rounded text-[10px] hover:bg-blue-200" title="Add Call">+C</button>
                          )}
                          <span className="px-0.5 tabular-nums">{row.strike.toLocaleString()}</span>
                          {row.put && (
                            <button onClick={() => addLeg(row.put!, 'put')} className="px-1 py-0.5 bg-rose-100 text-rose-700 rounded text-[10px] hover:bg-rose-200" title="Add Put">+P</button>
                          )}
                        </div>
                      </td>
                      <td className="px-1.5 py-1 text-center text-rose-700 font-medium">{row.put?.bid.toFixed(2) ?? '—'}</td>
                      <td className="px-1.5 py-1 text-center text-rose-700 font-medium">{row.put?.ask.toFixed(2) ?? '—'}</td>
                      <td className="px-1.5 py-1 text-center">{row.put && row.put.impliedVolatility ? `${(row.put.impliedVolatility * 100).toFixed(0)}%` : '—'}</td>
                      <td className="px-1.5 py-1 text-center text-slate-500">{row.put?.volume?.toLocaleString() ?? '—'}</td>
                      <td className="px-1.5 py-1 text-center text-slate-500">{row.put?.openInterest?.toLocaleString() ?? '—'}</td>
                      <td className={`px-1.5 py-1 text-center text-[10px] ${itmColor(putItm)}`}>{spot ? itmLabel(putItm) : '—'}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-5 gap-6">
      <div className="xl:col-span-2 space-y-4">

        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-4">
          <h2 className="text-lg font-semibold text-slate-800 mb-3">Strategy Legs ({legs.length})</h2>
          {legs.length === 0 && (
            <p className="text-sm text-slate-400 italic">No legs added. Use the chain above or add manually.</p>
          )}
          {legs.map((leg, i) => (
            <div key={i} className="mb-3 p-3 bg-slate-50 rounded-lg border border-slate-200">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-bold text-slate-600">Leg {i + 1}</span>
                <button onClick={() => removeLeg(i)} className="text-xs text-red-500 hover:text-red-700">Remove</button>
              </div>
              <div className="grid grid-cols-4 gap-2 text-xs">
                <div>
                  <label className="block text-[10px] font-medium text-slate-500 mb-0.5">Type</label>
                  <select value={leg.option_type} onChange={(e) => updateLeg(i, 'option_type', e.target.value)} className="w-full px-1 py-1 border border-slate-300 rounded">
                    <option value="call">Call</option>
                    <option value="put">Put</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[10px] font-medium text-slate-500 mb-0.5">Side</label>
                  <select value={leg.side} onChange={(e) => updateLeg(i, 'side', e.target.value)} className="w-full px-1 py-1 border border-slate-300 rounded">
                    <option value="long">Long</option>
                    <option value="short">Short</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[10px] font-medium text-slate-500 mb-0.5">Strike</label>
                  <NumericInput value={leg.strike} onChange={(v) => updateLeg(i, 'strike', v || 0)} className="w-full px-1 py-1 border border-slate-300 rounded text-xs" decimals={2} allowEmpty={false} />
                </div>
                <div>
                  <label className="block text-[10px] font-medium text-slate-500 mb-0.5">Contracts</label>
                  <NumericInput value={leg.contracts} onChange={(v) => updateLeg(i, 'contracts', v || 0)} className="w-full px-1 py-1 border border-slate-300 rounded text-xs" integer allowEmpty={false} />
                </div>
              </div>
              <div className="grid grid-cols-3 gap-2 text-xs mt-2">
                <div>
                  <label className="block text-[10px] font-medium text-slate-500 mb-0.5">Expiration</label>
                  <DateInput value={leg.expiration} onChange={(v) => updateLeg(i, 'expiration', v)} className="w-full px-1 py-1 border border-slate-300 rounded text-xs" />
                </div>
                <div>
                  <label className="block text-[10px] font-medium text-slate-500 mb-0.5">Premium</label>
                  <NumericInput value={leg.premium} onChange={(v) => updateLeg(i, 'premium', v || 0)} className="w-full px-1 py-1 border border-slate-300 rounded text-xs" decimals={2} allowEmpty={false} />
                </div>
                <div>
                  <label className="block text-[10px] font-medium text-slate-500 mb-0.5">IV</label>
                  <NumericInput value={leg.iv} onChange={(v) => updateLeg(i, 'iv', v || 0)} className="w-full px-1 py-1 border border-slate-300 rounded text-xs" decimals={4} allowEmpty={false} />
                </div>
              </div>
            </div>
          ))}
          <button
            onClick={() => { setComputeResult(null); setLegs([...legs, { option_type: 'call', side: 'short', strike: 0, expiration: selectedExp || '', contracts: 1, premium: 0, iv: 0.30 }]); }}
            className="w-full mt-2 px-3 py-1.5 border border-dashed border-slate-300 text-slate-500 text-xs rounded-lg hover:bg-slate-50"
          >
            + Add Leg Manually
          </button>
        </div>

        {warnings.length > 0 && (
          <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg">
            {warnings.map((w, i) => (
              <p key={i} className="text-sm text-amber-700">{w}</p>
            ))}
          </div>
        )}

        <div className="flex gap-2">
          <button
            onClick={handleCompute}
            disabled={computing}
            className="flex-1 px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-lg hover:bg-blue-700 disabled:opacity-50"
          >
            {computing ? 'Computing...' : 'Compute Strategy'}
          </button>
          {computeResult && (
            <>
              <button onClick={handlePdf} disabled={pdfLoading} className="px-4 py-2 bg-emerald-600 text-white text-sm font-medium rounded-lg hover:bg-emerald-700 disabled:opacity-50">
                {pdfLoading ? '...' : 'PDF'}
              </button>
              <button onClick={handleCsv} disabled={csvLoading} className="px-4 py-2 bg-slate-600 text-white text-sm font-medium rounded-lg hover:bg-slate-700 disabled:opacity-50">
                {csvLoading ? '...' : 'CSV'}
              </button>
            </>
          )}
        </div>
      </div>

      <div className="xl:col-span-3 space-y-4">
        {computeResult ? (
          <>
            <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-4">
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-lg font-semibold text-slate-800">Executive Summary</h2>
                <span className="px-3 py-1 bg-blue-100 text-blue-800 text-xs font-semibold rounded-full">{computeResult.strategy_type}</span>
              </div>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <MetricCard label="Net Premium" value={`$${computeResult.metrics.net_premium.toLocaleString()}`} />
                {computeResult.metrics.floor_price != null && <MetricCard label="Floor (Put Strike)" value={`$${computeResult.metrics.floor_price.toLocaleString()}`} />}
                {computeResult.metrics.cap_price != null && <MetricCard label="Cap (Call Strike)" value={`$${computeResult.metrics.cap_price.toLocaleString()}`} />}
                <MetricCard label={computeResult.metrics.best_label} value={computeResult.metrics.upside_unlimited ? 'Unlimited' : `$${Math.abs(computeResult.metrics.max_gain_from_basis).toLocaleString()}`} positive={computeResult.metrics.upside_unlimited || computeResult.metrics.max_gain_from_basis >= 0} negative={!computeResult.metrics.upside_unlimited && computeResult.metrics.max_gain_from_basis < 0} />
                <MetricCard label={computeResult.metrics.worst_label} value={computeResult.metrics.downside_unlimited ? 'Unlimited' : `$${Math.abs(computeResult.metrics.max_loss_from_basis).toLocaleString()}`} positive={!computeResult.metrics.downside_unlimited && computeResult.metrics.max_loss_from_basis > 0} negative={computeResult.metrics.downside_unlimited || computeResult.metrics.max_loss_from_basis < 0} />
                {computeResult.metrics.min_ending_value != null && <MetricCard label="Min Ending Value" value={`$${computeResult.metrics.min_ending_value.toLocaleString()}`} />}
                {computeResult.metrics.max_ending_value != null && <MetricCard label="Max Ending Value" value={`$${computeResult.metrics.max_ending_value.toLocaleString()}`} />}
                <MetricCard label="Prob. Called (Upside)" value={computeResult.metrics.prob_called != null ? `${(computeResult.metrics.prob_called * 100).toFixed(1)}%` : 'N/A'} />
                <MetricCard label="Prob. Put Exercise" value={computeResult.metrics.prob_put_exercise != null ? `${(computeResult.metrics.prob_put_exercise * 100).toFixed(1)}%` : 'N/A'} />
              </div>
              {computeResult.strategy_type === 'Sequential Collar Overlay' && computeResult.program_metrics && computeResult.program_metrics.num_layers > 0 && (
                <div className="mt-4 border-t border-slate-200 pt-3">
                  <h3 className="text-sm font-semibold text-slate-700 mb-2">Program Summary</h3>
                  <div className="grid grid-cols-2 md:grid-cols-3 gap-2 text-xs">
                    <MetricCard label="Layers" value={String(computeResult.program_metrics.num_layers ?? 0)} />
                    <MetricCard label="Coverage" value={`${((computeResult.program_metrics.coverage_ratio ?? 0) * 100).toFixed(0)}%`} />
                    <MetricCard label="Earliest Exp" value={computeResult.program_metrics.earliest_expiration ?? '—'} />
                    <MetricCard label="Latest Exp" value={computeResult.program_metrics.latest_expiration ?? '—'} />
                    <MetricCard label="Floor Range" value={`$${(computeResult.program_metrics.lowest_floor ?? 0).toLocaleString()} – $${(computeResult.program_metrics.highest_floor ?? 0).toLocaleString()}`} />
                    <MetricCard label="Cap Range" value={`$${(computeResult.program_metrics.lowest_cap ?? 0).toLocaleString()} – $${(computeResult.program_metrics.highest_cap ?? 0).toLocaleString()}`} />
                  </div>
                </div>
              )}
              {computeResult.strategy_type === 'Sequential Collar Overlay' && computeResult.layers && computeResult.layers.length > 0 && (
                <div className="mt-4 border-t border-slate-200 pt-3">
                  <h3 className="text-sm font-semibold text-slate-700 mb-2">Layer Schedule</h3>
                  <div className="overflow-x-auto text-xs">
                    <table className="w-full">
                      <thead>
                        <tr className="bg-slate-100">
                          <th className="px-2 py-1.5 text-left">Layer</th>
                          <th className="px-2 py-1.5 text-left">Expiry</th>
                          <th className="px-2 py-1.5 text-right">Shares</th>
                          <th className="px-2 py-1.5 text-right">Floor</th>
                          <th className="px-2 py-1.5 text-right">Cap</th>
                          <th className="px-2 py-1.5 text-right">Net Prem</th>
                        </tr>
                      </thead>
                      <tbody>
                        {computeResult.layers.map((l: any, i: number) => (
                          <tr key={i} className="border-t border-slate-100">
                            <td className="px-2 py-1">{l.layer_num}</td>
                            <td className="px-2 py-1">{l.expiration}</td>
                            <td className="px-2 py-1 text-right">{l.shares_covered?.toLocaleString()}</td>
                            <td className="px-2 py-1 text-right">${l.put_strike?.toLocaleString()}</td>
                            <td className="px-2 py-1 text-right">${l.call_strike?.toLocaleString()}</td>
                            <td className="px-2 py-1 text-right">${l.net_premium?.toLocaleString()}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
              {computeResult.strategy_type === 'Sequential Covered Call' && computeResult.call_program_metrics && computeResult.call_program_metrics.num_layers > 0 && (
                <div className="mt-4 border-t border-slate-200 pt-3">
                  <h3 className="text-sm font-semibold text-slate-700 mb-2">Program Summary</h3>
                  <div className="grid grid-cols-2 md:grid-cols-3 gap-2 text-xs">
                    <MetricCard label="Layers" value={String(computeResult.call_program_metrics.num_layers ?? 0)} />
                    <MetricCard label="Coverage" value={`${((computeResult.call_program_metrics.coverage_ratio ?? 0) * 100).toFixed(0)}%`} />
                    <MetricCard label="Earliest Exp" value={computeResult.call_program_metrics.earliest_expiration ?? '—'} />
                    <MetricCard label="Latest Exp" value={computeResult.call_program_metrics.latest_expiration ?? '—'} />
                    <MetricCard label="Cap Range" value={`$${(computeResult.call_program_metrics.lowest_cap ?? 0).toLocaleString()} – $${(computeResult.call_program_metrics.highest_cap ?? 0).toLocaleString()}`} />
                  </div>
                </div>
              )}
              {computeResult.strategy_type === 'Sequential Covered Call' && computeResult.call_layers && computeResult.call_layers.length > 0 && (
                <div className="mt-4 border-t border-slate-200 pt-3">
                  <h3 className="text-sm font-semibold text-slate-700 mb-2">Layer Schedule</h3>
                  <div className="overflow-x-auto text-xs">
                    <table className="w-full">
                      <thead>
                        <tr className="bg-slate-100">
                          <th className="px-2 py-1.5 text-left">Layer</th>
                          <th className="px-2 py-1.5 text-left">Expiry</th>
                          <th className="px-2 py-1.5 text-right">Shares</th>
                          <th className="px-2 py-1.5 text-right">Cap</th>
                          <th className="px-2 py-1.5 text-right">Premium</th>
                        </tr>
                      </thead>
                      <tbody>
                        {computeResult.call_layers.map((l: any, i: number) => (
                          <tr key={i} className="border-t border-slate-100">
                            <td className="px-2 py-1">{l.layer_num}</td>
                            <td className="px-2 py-1">{l.expiration}</td>
                            <td className="px-2 py-1 text-right">{l.shares_covered?.toLocaleString()}</td>
                            <td className="px-2 py-1 text-right">${l.call_strike?.toLocaleString()}</td>
                            <td className="px-2 py-1 text-right">${l.net_premium?.toLocaleString()}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
              {positionGrid.length > 0 && computeResult.legs.length > 0 && computeResult.strategy_type !== 'Sequential Collar Overlay' && computeResult.strategy_type !== 'Sequential Covered Call' && computeResult.strategy_type !== 'Partial Sequential Covered Call' && (
                <div className="mt-4">
                  <h3 className="text-sm font-medium text-slate-500 mb-2">Total Position P&L at Expiration (from Cost Basis)</h3>
                  <PayoffChart key={JSON.stringify([positionGrid.length, positionGrid[0]?.price, positionGrid[0]?.combined_pnl, positionGrid[Math.floor(positionGrid.length/2)]?.combined_pnl, positionGrid[positionGrid.length-1]?.combined_pnl])} grid={positionGrid} spot={computeResult.position.spot_price || 0} showStrategyLines={true} strikes={computeResult.legs.map(l => l.strike).filter(s => s > 0)} strategyType={computeResult.strategy_type} legs={computeResult.legs} costBasis={computeResult.position.cost_basis || undefined} shares={computeResult.position.shares || undefined} />
                </div>
              )}
            </div>

            <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-4">
              <h2 className="text-lg font-semibold text-slate-800 mb-3">Greeks</h2>
              <div className="overflow-x-auto text-xs">
                <table className="w-full">
                  <thead>
                    <tr className="bg-slate-100">
                      <th className="px-2 py-1.5 text-left">Leg</th>
                      <th className="px-2 py-1.5 text-right">Delta</th>
                      <th className="px-2 py-1.5 text-right">Gamma</th>
                      <th className="px-2 py-1.5 text-right">Vega</th>
                      <th className="px-2 py-1.5 text-right">Theta/Day</th>
                    </tr>
                  </thead>
                  <tbody>
                    {computeResult.greeks.map((g, i) => (
                      <tr key={i} className={`border-t border-slate-100 ${g.label === 'Portfolio Total' ? 'font-bold bg-blue-50' : g.label === 'Underlying' ? 'font-semibold bg-slate-50 border-t-2 border-slate-200' : ''}`}>
                        <td className="px-2 py-1">{g.label}</td>
                        <td className="px-2 py-1 text-right">{g.delta.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td>
                        <td className="px-2 py-1 text-right">{g.gamma.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td>
                        <td className="px-2 py-1 text-right">{g.vega.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td>
                        <td className="px-2 py-1 text-right">{g.theta_daily.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

          </>
        ) : hasChart ? (
          <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-4">
            <h2 className="text-lg font-semibold text-slate-800 mb-3">Underlying Payoff</h2>
            <PayoffChart key={JSON.stringify([displayGrid.length, displayGrid[0]?.price, displayGrid[0]?.underlying_pnl, displayGrid[displayGrid.length-1]?.underlying_pnl])} grid={displayGrid} spot={position.spot_price || 0} showStrategyLines={false} />
          </div>
        ) : (
          <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-12 text-center">
            <div className="text-slate-400">
              <svg className="mx-auto h-12 w-12 mb-3" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" /></svg>
              <p className="text-sm">Enter position details on the Positions tab to see the underlying payoff chart.</p>
            </div>
          </div>
        )}
      </div>
      </div>
    </div>
  );
}

function MetricCard({ label, value, positive, negative, warn }: { label: string; value: string; positive?: boolean; negative?: boolean; warn?: boolean }) {
  return (
    <div className={`p-3 rounded-lg border ${warn ? 'border-amber-300 bg-amber-50' : 'border-slate-200 bg-slate-50'}`}>
      <p className="text-xs text-slate-500 mb-0.5">{label}</p>
      <p className={`text-sm font-bold ${positive ? 'text-emerald-600' : negative ? 'text-red-600' : 'text-slate-800'}`}>{value}</p>
    </div>
  );
}
