import { useMemo } from 'react';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ReferenceLine, ResponsiveContainer } from 'recharts';
import { GridPoint, Leg } from '../types';

interface Props {
  grid: GridPoint[];
  spot: number;
  showStrategyLines?: boolean;
  strikes?: number[];
  strategyType?: string;
  legs?: Leg[];
  costBasis?: number;
  shares?: number;
}

type StratType = 'COLLAR_2KINK' | 'PUT_OVERLAY_1KINK' | 'CALL_OVERLAY_1KINK' | 'MULTI_KINK' | 'NO_KINK';

function classifyStrategy(legs: Leg[]): { stratType: StratType; breakpoints: number[] } {
  const breakpoints = [...new Set(legs.map(l => l.strike).filter(s => s > 0))].sort((a, b) => a - b);
  const hasPut = legs.some(l => l.option_type === 'put');
  const hasCall = legs.some(l => l.option_type === 'call');

  if (hasPut && hasCall && breakpoints.length >= 2) {
    if (breakpoints.length === 2) return { stratType: 'COLLAR_2KINK', breakpoints };
    return { stratType: 'MULTI_KINK', breakpoints };
  }
  if (breakpoints.length === 1 && hasPut && !hasCall) return { stratType: 'PUT_OVERLAY_1KINK', breakpoints };
  if (breakpoints.length === 1 && hasCall && !hasPut) return { stratType: 'CALL_OVERLAY_1KINK', breakpoints };
  if (breakpoints.length >= 2) return { stratType: 'MULTI_KINK', breakpoints };
  return { stratType: 'NO_KINK', breakpoints };
}

function estimateExpectedMove(S0: number, IV: number, DTE: number): number {
  const T = Math.max(DTE, 1) / 365.0;
  return S0 * IV * Math.sqrt(T);
}

function chooseRangeWidth(S0: number, EM: number): number {
  return Math.max(4.0 * EM, 0.40 * S0);
}

function chooseXRange(stratType: StratType, S0: number, breakpoints: number[], Rbase: number): [number, number] {
  if (stratType === 'COLLAR_2KINK') {
    const Kp = Math.min(...breakpoints);
    const Kc = Math.max(...breakpoints);
    const delta = Kc - Kp;
    return [Kp - 0.5 * delta, Kc + 0.5 * delta];
  }
  if (stratType === 'PUT_OVERLAY_1KINK') {
    const K = breakpoints[0];
    const xMin = K - 0.25 * Rbase;
    return [xMin, xMin + Rbase];
  }
  if (stratType === 'CALL_OVERLAY_1KINK') {
    const K = breakpoints[0];
    const xMax = K + 0.25 * Rbase;
    return [xMax - Rbase, xMax];
  }
  if (stratType === 'MULTI_KINK') {
    const Kmin = Math.min(...breakpoints);
    const Kmax = Math.max(...breakpoints);
    const span = Kmax - Kmin;
    const R = Math.max(2.0 * span, Rbase);
    const center = (Kmin + Kmax) / 2.0;
    return [center - 0.5 * R, center + 0.5 * R];
  }
  return [S0 - 0.5 * Rbase, S0 + 0.5 * Rbase];
}

function applyGuardrails(xMin: number, xMax: number, S0: number, breakpoints: number[]): [number, number] {
  let xLo = Math.max(xMin, 0.01);
  let xHi = xMax;
  if (xHi <= xLo) xHi = xLo * 1.10;

  let R = xHi - xLo;
  if (S0 < xLo || S0 > xHi) {
    xLo = Math.max(S0 - 0.5 * R, 0.01);
    xHi = xLo + R;
  }

  for (let iter = 0; iter < 20; iter++) {
    if (breakpoints.every(b => b > xLo && b < xHi)) break;
    const center = (xLo + xHi) / 2.0;
    R = (xHi - xLo) * 1.25;
    xLo = Math.max(center - 0.5 * R, 0.01);
    xHi = center + 0.5 * R;
  }

  return [xLo, xHi];
}

function interpValue(xTarget: number, prices: number[], values: number[]): number {
  if (xTarget <= prices[0]) return values[0];
  if (xTarget >= prices[prices.length - 1]) return values[values.length - 1];
  for (let i = 1; i < prices.length; i++) {
    if (prices[i] >= xTarget) {
      const t = prices[i] !== prices[i - 1] ? (xTarget - prices[i - 1]) / (prices[i] - prices[i - 1]) : 0;
      return values[i - 1] + t * (values[i] - values[i - 1]);
    }
  }
  return values[values.length - 1];
}

function chooseYRange(keyY: number[]): [number, number] {
  const yMin = Math.min(...keyY);
  const yMax = Math.max(...keyY);
  if (yMax === yMin) {
    const pad = Math.max(1.0, Math.abs(yMax) * 0.05);
    return [yMin - pad, yMax + pad];
  }
  const pad = 0.08 * (yMax - yMin);
  return [yMin - pad, yMax + pad];
}

function interpolateGridField(grid: GridPoint[], price: number, field: keyof GridPoint): number {
  if (grid.length === 0) return 0;
  if (grid.length === 1) return grid[0][field] as number;
  if (price <= grid[0].price) {
    const dp = grid[1].price - grid[0].price;
    if (dp === 0) return grid[0][field] as number;
    const slope = ((grid[1][field] as number) - (grid[0][field] as number)) / dp;
    return (grid[0][field] as number) + slope * (price - grid[0].price);
  }
  if (price >= grid[grid.length - 1].price) {
    const n = grid.length;
    const dp = grid[n - 1].price - grid[n - 2].price;
    if (dp === 0) return grid[n - 1][field] as number;
    const slope = ((grid[n - 1][field] as number) - (grid[n - 2][field] as number)) / dp;
    return (grid[n - 1][field] as number) + slope * (price - grid[n - 1].price);
  }
  for (let i = 1; i < grid.length; i++) {
    if (grid[i].price >= price) {
      const p0 = grid[i - 1].price;
      const p1 = grid[i].price;
      const v0 = grid[i - 1][field] as number;
      const v1 = grid[i][field] as number;
      if (p1 === p0) return v0;
      const t = (price - p0) / (p1 - p0);
      return v0 + t * (v1 - v0);
    }
  }
  return grid[grid.length - 1][field] as number;
}

function interpolateGridPoint(grid: GridPoint[], price: number): GridPoint {
  return {
    price,
    strategy_pnl: interpolateGridField(grid, price, 'strategy_pnl'),
    underlying_pnl: interpolateGridField(grid, price, 'underlying_pnl'),
    combined_pnl: interpolateGridField(grid, price, 'combined_pnl'),
    pct_return: interpolateGridField(grid, price, 'pct_return'),
  };
}

function computeAxisDomains(
  grid: GridPoint[],
  field: string,
  spot: number,
  legs: Leg[],
  costBasis?: number,
  shares?: number,
): { xDomain: [number, number]; yDomain: [number, number] } {
  const { stratType, breakpoints } = classifyStrategy(legs);

  const avgIV = legs.length > 0 ? legs.reduce((s, l) => s + (l.iv || 0.30), 0) / legs.length : 0.30;
  const now = new Date();
  const dteVals = legs.map(l => {
    try {
      const exp = new Date(l.expiration + 'T00:00:00');
      return Math.max(0, Math.round((exp.getTime() - now.getTime()) / (1000 * 60 * 60 * 24)));
    } catch { return 30; }
  });
  const avgDTE = dteVals.length > 0 ? dteVals.reduce((s, d) => s + d, 0) / dteVals.length : 30;

  const EM = estimateExpectedMove(spot, avgIV, avgDTE);
  const Rbase = chooseRangeWidth(spot, EM);

  let [xLo, xHi] = breakpoints.length > 0
    ? chooseXRange(stratType, spot, breakpoints, Rbase)
    : chooseXRange('NO_KINK', spot, [], Rbase);

  [xLo, xHi] = applyGuardrails(xLo, xHi, spot, breakpoints);

  const keyX = [...new Set([xLo, xHi, spot, ...breakpoints.filter(b => b >= xLo && b <= xHi)])].sort((a, b) => a - b);

  const keyY = keyX.map(kx => interpolateGridField(grid, kx, field as keyof GridPoint));

  const [yLo, yHi] = chooseYRange(keyY);

  return {
    xDomain: [xLo, xHi],
    yDomain: [yLo, yHi],
  };
}

function buildKinkAwareX(spot: number, legs: Leg[], N: number = 200): { x: number[]; xMin: number; xMax: number; breakpoints: number[] } {
  const { stratType, breakpoints } = classifyStrategy(legs);
  const avgIV = legs.length > 0 ? legs.reduce((s, l) => s + (l.iv || 0.30), 0) / legs.length : 0.30;
  const now = new Date();
  const dteVals = legs.map(l => {
    try {
      const exp = new Date(l.expiration + 'T00:00:00');
      return Math.max(0, Math.round((exp.getTime() - now.getTime()) / (1000 * 60 * 60 * 24)));
    } catch { return 30; }
  });
  const avgDTE = dteVals.length > 0 ? dteVals.reduce((s, d) => s + d, 0) / dteVals.length : 30;

  const EM = estimateExpectedMove(spot, avgIV, avgDTE);
  const Rbase = chooseRangeWidth(spot, EM);

  let [xMin, xMax] = breakpoints.length > 0
    ? chooseXRange(stratType, spot, breakpoints, Rbase)
    : chooseXRange('NO_KINK', spot, [], Rbase);

  [xMin, xMax] = applyGuardrails(xMin, xMax, spot, breakpoints);

  const step = (xMax - xMin) / (N - 1);
  const base: number[] = [];
  for (let i = 0; i < N; i++) base.push(xMin + i * step);
  const x = [...new Set([...base, ...breakpoints, xMin, xMax])].sort((a, b) => a - b);

  return { x, xMin, xMax, breakpoints };
}

export default function PayoffChart({ grid, spot, showStrategyLines = true, strikes = [], strategyType = 'Custom Strategy', legs = [], costBasis, shares }: Props) {
  const data = useMemo(() => {
    if (showStrategyLines && legs.length > 0 && spot > 0 && grid.length > 0) {
      const { x } = buildKinkAwareX(spot, legs, 200);
      return x.map(price => interpolateGridPoint(grid, price));
    }

    if (grid.length <= 80) return grid;
    const step = Math.max(1, Math.floor(grid.length / 60));
    const forceIndices = new Set<number>();
    for (const k of strikes.filter(s => s > 0)) {
      let bestIdx = 0;
      let bestDist = Math.abs(grid[0].price - k);
      for (let i = 1; i < grid.length; i++) {
        const dist = Math.abs(grid[i].price - k);
        if (dist < bestDist) { bestDist = dist; bestIdx = i; }
      }
      forceIndices.add(bestIdx);
      if (bestIdx > 0) forceIndices.add(bestIdx - 1);
      if (bestIdx < grid.length - 1) forceIndices.add(bestIdx + 1);
    }
    const sampled: GridPoint[] = [];
    for (let i = 0; i < grid.length; i++) {
      if (i % step === 0 || forceIndices.has(i) || i === grid.length - 1) {
        sampled.push(grid[i]);
      }
    }
    return sampled;
  }, [grid, strikes, showStrategyLines, legs, spot, costBasis, shares]);

  const formatDollar = (v: number) => `$${v.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;

  const { yDomain, xDomain, chartHeight, leftMargin } = useMemo(() => {
    if (data.length === 0) return { yDomain: undefined, xDomain: undefined, chartHeight: 350, leftMargin: 20 };

    const pnlField = showStrategyLines ? 'combined_pnl' : 'underlying_pnl';
    const source = showStrategyLines && data.length > 0 ? data : grid;
    const allVals = source.map(d => (d as any)[pnlField] as number).filter(v => v != null && !isNaN(v));
    const range = allVals.length > 0 ? Math.max(...allVals) - Math.min(...allVals) : 1;
    const dynamicHeight = Math.max(280, Math.min(500, 300 + Math.log10(range + 1) * 40));

    if (!showStrategyLines) {
      const vMin = Math.min(...allVals);
      const vMax = Math.max(...allVals);
      const mag = Math.max(Math.abs(vMin), Math.abs(vMax));
      const yPad = mag * 0.08;
      const yLo = Math.min(vMin - yPad, -(mag * 0.03));
      const yHi = Math.max(vMax + yPad, mag * 0.03);
      const yDom: [number, number] = [yLo, yHi];

      const prices = grid.map(d => d.price);
      const pMin = Math.min(...prices);
      const pMax = Math.max(...prices);
      const leftSpan = spot - pMin;
      const rightSpan = pMax - spot;
      const halfSpan = Math.max(leftSpan, rightSpan);
      const xDom: [number, number] = [Math.max(spot - halfSpan, pMin), Math.min(spot + halfSpan, pMax)];

      const maxLabelVal = Math.max(Math.abs(yDom[0]), Math.abs(yDom[1]));
      const label = `$${maxLabelVal.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
      const hasNeg = yDom[0] < 0;
      const dynLeft = Math.max(20, (label.length + (hasNeg ? 2 : 0)) * 7.5 + 15);
      return { yDomain: yDom, xDomain: xDom, chartHeight: dynamicHeight, leftMargin: dynLeft };
    }

    const domains = computeAxisDomains(grid, pnlField, spot, legs, costBasis, shares);

    const maxLabelVal = Math.max(Math.abs(domains.yDomain[0]), Math.abs(domains.yDomain[1]));
    const label = `$${maxLabelVal.toLocaleString(undefined, { maximumFractionDigits: 0 })}`;
    const hasNeg = domains.yDomain[0] < 0;
    const dynLeft = Math.max(20, (label.length + (hasNeg ? 2 : 0)) * 7.5 + 15);

    return {
      yDomain: domains.yDomain,
      xDomain: domains.xDomain,
      chartHeight: dynamicHeight,
      leftMargin: dynLeft,
    };
  }, [grid, data, showStrategyLines, legs, spot, costBasis, shares]);

  return (
    <ResponsiveContainer width="100%" height={chartHeight}>
      <LineChart data={data} margin={{ top: 5, right: 30, bottom: 5, left: leftMargin }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
        <XAxis
          dataKey="price"
          tickFormatter={formatDollar}
          tick={{ fontSize: 11 }}
          interval="preserveStartEnd"
          domain={xDomain}
          type="number"
          allowDataOverflow={true}
        />
        <YAxis
          tickFormatter={formatDollar}
          tick={{ fontSize: 11 }}
          domain={yDomain}
        />
        <Tooltip
          formatter={(value: any, name: any) => [formatDollar(Number(value)), String(name)]}
          labelFormatter={(label: any) => `Price: ${formatDollar(Number(label))}`}
        />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <ReferenceLine y={0} stroke="#000" strokeWidth={0.5} />
        {spot > 0 && <ReferenceLine x={spot} stroke="#ef4444" strokeDasharray="4 4" label={{ value: 'Current', fill: '#ef4444', fontSize: 10 }} />}
        <Line type="linear" dataKey="underlying_pnl" name="Underlying P&L" stroke="#9ca3af" strokeWidth={showStrategyLines ? 1 : 2} strokeDasharray={showStrategyLines ? "5 5" : undefined} dot={false} />
        {showStrategyLines && (
          <Line type="linear" dataKey="combined_pnl" name="Combined P&L" stroke="#059669" strokeWidth={2} dot={false} />
        )}
      </LineChart>
    </ResponsiveContainer>
  );
}
