export type MarketType = "INDIA" | "US" | "CRYPTO";

export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  database_connected: boolean;
  timestamp: string;
  components: Record<string, string>;
}

export interface MarketAdapterInfo {
  market_type: MarketType;
  display_name: string;
  base_currency: string;
  is_open: boolean;
  current_session: string;
  trading_hours_description: string;
  features: string[];
  exchange_identifiers: string[];
}

export interface EngineModule {
  id: number;
  name: string;
  category: "Intelligence" | "Execution" | "Core Data" | "Audit";
  description: string;
  status: "INITIALIZED" | "QUEUED_MILESTONE_2";
  iconName: string;
}

export interface MarketQuote {
  symbol: string;
  market_type: MarketType;
  last_price: number;
  bid: number;
  ask: number;
  high_24h?: number;
  low_24h?: number;
  timestamp: string;
  provider: string;
}

// -----------------------------------------------------------------------------
// Surveillance & Decision Ledger
// -----------------------------------------------------------------------------

export type AlertSeverity = "INFO" | "WARNING" | "CRITICAL";
export type AlertCategory = "FALSIFICATION" | "DEBATE" | "REBALANCE" | "MARKET_DATA" | "RISK";

export interface SurveillanceAlert {
  severity: AlertSeverity;
  category: AlertCategory;
  symbol?: string;
  message: string;
  timestamp: string;
  details?: Record<string, any>;
}

export interface SurveillanceStatus {
  is_running: boolean;
  interval_seconds: number;
  total_cycles_completed: number;
  last_cycle_timestamp?: string;
  last_cycle_duration_ms?: number;
  last_cycle_status?: string;
  tracked_universe: string[];
  recent_alerts: SurveillanceAlert[];
}

export interface DecisionLedgerEntry {
  id: string;
  timestamp: string;
  action: string;
  actor: string;
  market_type?: string;
  symbol?: string;
  status: string;
  reasoning: string;
  metadata_json?: Record<string, any>;
}

export interface SurveillanceCycleResult {
  cycle_id: string;
  timestamp: string;
  duration_ms: number;
  universe: string[];
  bars_ingested: number;
  evidence_created: number;
  theses_evaluated: number;
  theses_invalidated: number;
  debates_run: number;
  trades_executed: number;
  alerts: SurveillanceAlert[];
}

// -----------------------------------------------------------------------------
// Investment Theses
// -----------------------------------------------------------------------------

export type ThesisStatus = "DRAFT" | "ACTIVE" | "INVALIDATED" | "CLOSED";
export type ThesisDirection = "BULLISH" | "BEARISH" | "NEUTRAL";

export interface ThesisArgument {
  id: string;
  agent_source: string;
  stance: "BULL" | "BEAR";
  content: string;
  confidence_score: number;
}

export interface ThesisEvidenceLink {
  evidence_id: string;
  role: "SUPPORTING" | "CONTRADICTING" | "NEUTRAL";
  weight: number;
  notes?: string;
}

export interface InvestmentThesis {
  id: string;
  symbol: string;
  market_type: MarketType;
  title: string;
  direction: ThesisDirection;
  status: ThesisStatus;
  conviction_score: number;
  target_horizon_days: number;
  summary: string;
  falsification_criteria?: string;
  invalidation_reason?: string;
  invalidated_at?: string;
  created_at: string;
  updated_at: string;
  arguments?: ThesisArgument[];
  evidence_links?: ThesisEvidenceLink[];
}

// -----------------------------------------------------------------------------
// Multi-Agent Debates
// -----------------------------------------------------------------------------

export type RecommendationState = "CANDIDATE" | "WATCH" | "NO_ACTION";

export interface DebateArgument {
  id: string;
  round_number: number;
  speaker: "BULL_ANALYST" | "BEAR_ANALYST" | "JUDGE";
  claim: string;
  evidence_citations?: string[];
  critique_of_opposing?: string;
  confidence_level: number;
}

export interface InvestmentDebate {
  id: string;
  thesis_id: string;
  symbol: string;
  market_type: MarketType;
  started_at: string;
  completed_at?: string;
  model_provider: string;
  model_name: string;
  bull_arguments: string[];
  bear_arguments: string[];
  judge_synthesis?: string;
  recommendation_state: RecommendationState;
  final_conviction_score: number;
  thesis_revised_summary?: string;
  key_risks_identified?: string[];
  arguments?: DebateArgument[];
}

// -----------------------------------------------------------------------------
// Portfolio & Risk
// -----------------------------------------------------------------------------

export interface PaperPosition {
  id: string;
  portfolio_id: string;
  symbol: string;
  market_type: MarketType;
  quantity: number;
  average_entry_price: number;
  current_price: number;
  market_value: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
  weight_pct: number;
  updated_at: string;
}

export interface PaperPortfolio {
  id: string;
  name: string;
  cash_balance: number;
  total_equity: number;
  high_water_mark: number;
  current_drawdown: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  positions: PaperPosition[];
}

export interface PaperTrade {
  id: string;
  portfolio_id: string;
  symbol: string;
  market_type: MarketType;
  side: "BUY" | "SELL";
  order_type: "MARKET" | "LIMIT";
  quantity: number;
  price: number;
  executed_at: string;
  fee: number;
  slippage: number;
  realized_pnl?: number;
  notes?: string;
}

export interface RiskParameters {
  max_single_position_pct: number;
  max_gross_exposure_pct: number;
  min_cash_floor_pct: number;
  max_drawdown_limit_pct: number;
  volatility_target_annualized: number;
}

// -----------------------------------------------------------------------------
// Research Evidence & Quant Signals
// -----------------------------------------------------------------------------

export type EvidenceType = "QUANT_SIGNAL" | "MARKET_DATA" | "FUNDAMENTAL" | "SENTIMENT" | "TECHNICAL_INDICATOR";
export type EvidencePolarity = "SUPPORTING" | "CONTRADICTING" | "NEUTRAL";

export interface ResearchEvidence {
  id: string;
  symbol: string;
  market_type: MarketType;
  evidence_type: EvidenceType;
  title: string;
  summary: string;
  polarity: EvidencePolarity;
  confidence: number;
  quantitative_value?: number;
  source: string;
  provider: string;
  event_timestamp: string;
  ingestion_timestamp: string;
  content_hash: string;
}

// -----------------------------------------------------------------------------
// Milestone 8: Jane Street HFT Market Making & Basket Arbitrage
// -----------------------------------------------------------------------------

export interface OrderBookLevel {
  price: number;
  quantity: number;
}

export interface OrderBookDepth {
  symbol: string;
  market_type: MarketType;
  bids: OrderBookLevel[];
  asks: OrderBookLevel[];
  timestamp: string;
}

export interface MarketMakingQuote {
  symbol: string;
  bid_price: number;
  bid_quantity: number;
  ask_price: number;
  ask_quantity: number;
  fair_price: number;
  mid_price: number;
  spread_bps: number;
  inventory_skew_offset: number;
  current_inventory: number;
  inventory_limit: number;
  status: "ACTIVE" | "THROTTLED" | "KILL_SWITCH_ACTIVE" | "HALTED";
  timestamp: string;
  diagnostics: Record<string, any>;
}

export interface BasketComponent {
  symbol: string;
  weight: number;
  current_price: number;
}

export interface BasketArbitrageOpportunity {
  basket_symbol: string;
  components: BasketComponent[];
  basket_market_price: number;
  synthetic_nav: number;
  mispricing_bps: number;
  net_profit_bps: number;
  action: "BUY_BASKET_SELL_COMPONENTS" | "SELL_BASKET_BUY_COMPONENTS" | "NO_ARBITRAGE";
  recommended_basket_quantity: number;
  confidence: number;
  timestamp: string;
  explanation: string;
}

export interface ADRArbitrageOpportunity {
  local_symbol: string;
  adr_symbol: string;
  local_price: number;
  adr_price: number;
  conversion_ratio: number;
  implied_local_price_from_adr: number;
  mispricing_bps: number;
  net_profit_bps: number;
  action: "BUY_ADR_SELL_LOCAL" | "SELL_ADR_BUY_LOCAL" | "NO_ARBITRAGE";
  confidence: number;
  explanation: string;
  timestamp: string;
}

export interface GuardianRiskAssessment {
  symbol: string;
  status: "ACTIVE" | "THROTTLED" | "KILL_SWITCH_ACTIVE" | "HALTED";
  action: "PROCEED" | "WIDEN_SPREADS" | "CANCEL_ALL_QUOTES";
  adverse_selection_bps: number;
  market_volatility_pct: number;
  inventory_utilization_pct: number;
  consecutive_one_sided_fills: number;
  kill_switch_triggered: boolean;
  reasons: string[];
  timestamp: string;
}

export interface SimulationTickResult {
  tick: number;
  mid_price: number;
  fair_price: number;
  quoted_bid: number;
  quoted_ask: number;
  inventory: number;
  cash: number;
  portfolio_value: number;
  trades_executed: number;
  quoting_status: string;
}

export interface SimulationSummary {
  symbol: string;
  total_ticks: number;
  total_trades: number;
  buy_fills: number;
  sell_fills: number;
  initial_capital: number;
  final_portfolio_value: number;
  net_pnl: number;
  return_pct: number;
  sharpe_ratio: number;
  max_drawdown_pct: number;
  final_inventory: number;
  max_inventory_reached: number;
  kill_switch_triggers: number;
  ticks: SimulationTickResult[];
}
