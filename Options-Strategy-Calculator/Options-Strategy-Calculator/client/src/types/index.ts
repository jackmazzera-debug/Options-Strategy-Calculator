export interface Position {
  ticker: string;
  shares: number;
  purchase_date: string;
  cost_basis: number;
  client_name?: string;
  spot_price?: number;
  dividend_yield?: number;
}

export interface Leg {
  option_type: 'call' | 'put';
  side: 'long' | 'short';
  strike: number;
  expiration: string;
  contracts: number;
  premium: number;
  iv: number;
}

export interface Settings {
  constructive_sale_threshold: number;
  qcc_itm_threshold: number;
  qcc_dte_threshold: number;
  dividend_yield_override: number | null;
  tax_stcg: number;
  tax_ltcg: number;
  tax_state: number;
  timezone: string;
}

export interface GridPoint {
  price: number;
  strategy_pnl: number;
  underlying_pnl: number;
  combined_pnl: number;
  pct_return: number;
}

export interface GreekRow {
  label: string;
  delta: number;
  gamma: number;
  vega: number;
  theta_daily: number;
}

export interface Metrics {
  net_premium: number;
  max_gain_from_basis: number;
  max_loss_from_basis: number;
  best_label: string;
  worst_label: string;
  upside_unlimited: boolean;
  downside_unlimited: boolean;
  floor_price: number | null;
  cap_price: number | null;
  min_ending_value: number | null;
  max_ending_value: number | null;
  breakeven_note: string | null;
  prob_called: number | null;
  prob_put_exercise: number | null;
}

export interface Warning {
  type: string;
  message: string;
}

export interface ComputeResult {
  position: Position & { data_source: string };
  legs: Leg[];
  metrics: Metrics;
  grid: GridPoint[];
  greeks: GreekRow[];
  early_exercise: any[];
  warnings: Warning[];
  prob_itm: any[];
  curve_data: any;
  overrides: string[];
  strategy_type: string;
  scenario_analysis: any[];
  probability_zones: any[];
  key_dates: any[];
  timestamp: string;
  layers?: any[];
  program_metrics?: any;
  coverage_rolloff?: any[];
  path_summary?: any[];
  horizon_scenarios?: Record<string, any[]>;
  horizon_grids?: Record<string, any[]>;
  horizon_probabilities?: Record<string, any[]>;
  call_layers?: any[];
  call_program_metrics?: any;
  income_rolloff?: any[];
  call_path_summary?: any[];
  call_horizon_scenarios?: Record<string, any[]>;
  call_horizon_grids?: Record<string, any[]>;
  call_horizon_probabilities?: Record<string, any[]>;
  payoff_note?: string | null;
  probability_zones_note?: string | null;
}


export interface OptionChainEntry {
  strike: number;
  lastPrice: number;
  bid: number;
  ask: number;
  volume: number;
  openInterest: number;
  impliedVolatility: number | null;
}

export interface OptionChain {
  ticker: string;
  expirations: string[];
  chains: Record<string, { calls: OptionChainEntry[]; puts: OptionChainEntry[] }>;
  source: string;
  warnings: string[];
  market_closed?: boolean;
  iv_source?: string;
}

export const DEFAULT_SETTINGS: Settings = {
  constructive_sale_threshold: -0.075,
  qcc_itm_threshold: 0.05,
  qcc_dte_threshold: 30,
  dividend_yield_override: null,
  tax_stcg: 0.37,
  tax_ltcg: 0.20,
  tax_state: 0.05,
  timezone: 'America/Los_Angeles',
};
