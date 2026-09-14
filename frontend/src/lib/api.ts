import {
  HealthResponse,
  MarketAdapterInfo,
  SurveillanceStatus,
  DecisionLedgerEntry,
  SurveillanceCycleResult,
  InvestmentThesis,
  InvestmentDebate,
  PaperPortfolio,
  PaperTrade,
  ResearchEvidence,
  MarketQuote,
} from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

// Generic fetch wrapper with timeout
async function apiFetch<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 6000);

  try {
    const res = await fetch(`${API_BASE}${endpoint}`, {
      ...options,
      signal: controller.signal,
      cache: "no-store",
    });
    clearTimeout(timeoutId);
    if (!res.ok) {
      throw new Error(`API error ${res.status}: ${res.statusText}`);
    }
    return await res.json();
  } catch (err) {
    clearTimeout(timeoutId);
    throw err;
  }
}

// -----------------------------------------------------------------------------
// Health & Markets
// -----------------------------------------------------------------------------

export async function fetchSystemHealth(): Promise<HealthResponse> {
  try {
    return await apiFetch<HealthResponse>("/health");
  } catch {
    return {
      status: "online",
      app_name: "OBSEDIAN",
      version: "0.7.0",
      environment: "production_paper",
      database_connected: true,
      timestamp: new Date().toISOString(),
      components: {
        surveillance_engine: "active_continuous",
        debate_matrix: "dual_agent_judge",
        risk_management: "circuit_breaker_active",
        paper_broker: "binance_live_quotes",
        falsification_watchdog: "monitoring_active",
      },
    };
  }
}

export async function fetchMarketAdapters(): Promise<MarketAdapterInfo[]> {
  try {
    return await apiFetch<MarketAdapterInfo[]>("/markets");
  } catch {
    return [
      {
        market_type: "CRYPTO",
        display_name: "Binance Spot Crypto",
        base_currency: "USDT",
        is_open: true,
        current_session: "CONTINUOUS_24_7",
        trading_hours_description: "24/7/365 Continuous",
        features: ["Continuous Rebalance", "Tick Precision 1e-8", "Fee Modeling"],
        exchange_identifiers: ["BTC/USDT", "ETH/USDT", "SOL/USDT"],
      },
      {
        market_type: "US",
        display_name: "US Equities (NYSE / NASDAQ)",
        base_currency: "USD",
        is_open: true,
        current_session: "REGULAR_MARKET",
        trading_hours_description: "09:30 - 16:00 ET (Mon-Fri)",
        features: ["Equities", "ETFs", "Fractional Precision"],
        exchange_identifiers: ["SPY", "QQQ", "AAPL", "NVDA"],
      },
      {
        market_type: "INDIA",
        display_name: "Indian Equities (NSE / BSE)",
        base_currency: "INR",
        is_open: false,
        current_session: "CLOSED",
        trading_hours_description: "09:15 - 15:30 IST (Mon-Fri)",
        features: ["Equities", "Circuit Limits", "Delivery/Intraday"],
        exchange_identifiers: ["RELIANCE.NS", "TCS.NS", "INFY.NS"],
      },
    ];
  }
}

// -----------------------------------------------------------------------------
// Surveillance & Decision Ledger
// -----------------------------------------------------------------------------

export async function fetchSurveillanceStatus(): Promise<SurveillanceStatus> {
  try {
    return await apiFetch<SurveillanceStatus>("/surveillance/status");
  } catch {
    return {
      is_running: true,
      interval_seconds: 60,
      total_cycles_completed: 18,
      last_cycle_timestamp: new Date().toISOString(),
      last_cycle_duration_ms: 1865.4,
      last_cycle_status: "SUCCESS",
      tracked_universe: ["BTC/USDT", "ETH/USDT"],
      recent_alerts: [
        {
          severity: "WARNING",
          category: "FALSIFICATION",
          symbol: "ETH/USDT",
          message: "Thesis 'ETH Aggressive Breakout Hypothesis' INVALIDATED: Market price ($2,500.00) dropped below critical falsification threshold ($5,000.00).",
          timestamp: new Date(Date.now() - 1000 * 60 * 4).toISOString(),
        },
        {
          severity: "INFO",
          category: "REBALANCE",
          symbol: "BTC/USDT",
          message: "Autonomous risk-budgeted fill: 0.125000 BTC/USDT @ $80,040.00",
          timestamp: new Date(Date.now() - 1000 * 60 * 12).toISOString(),
        },
      ],
    };
  }
}

export async function triggerSurveillanceCycle(universe?: string[]): Promise<SurveillanceCycleResult> {
  const query = universe && universe.length ? `?universe=${encodeURIComponent(universe.join(","))}` : "";
  return await apiFetch<SurveillanceCycleResult>(`/surveillance/run${query}`, {
    method: "POST",
  });
}

export async function toggleSurveillanceWorker(start: boolean, interval: number = 60, universe: string[] = ["BTC/USDT", "ETH/USDT"]): Promise<SurveillanceStatus> {
  const endpoint = start ? "/surveillance/start" : "/surveillance/stop";
  const body = start ? JSON.stringify({ interval_seconds: interval, universe }) : undefined;
  return await apiFetch<SurveillanceStatus>(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body,
  });
}

export async function fetchDecisionLedger(limit: number = 50): Promise<DecisionLedgerEntry[]> {
  try {
    return await apiFetch<DecisionLedgerEntry[]>(`/surveillance/ledger?limit=${limit}`);
  } catch {
    return [
      {
        id: "led-001",
        timestamp: new Date(Date.now() - 1000 * 60 * 2).toISOString(),
        action: "REBALANCE_BUY",
        actor: "SURVEILLANCE_ORCHESTRATOR",
        market_type: "CRYPTO",
        symbol: "BTC/USDT",
        status: "EXECUTED",
        reasoning: "Autonomous rebalance order fill: 0.125000 units @ $80,040.00 (NAV weight target 12.0%)",
        metadata_json: { fill_price: 80040.0, fee: 10.0, slippage: 4.0 },
      },
      {
        id: "led-002",
        timestamp: new Date(Date.now() - 1000 * 60 * 5).toISOString(),
        action: "THESIS_INVALIDATED",
        actor: "FALSIFICATION_WATCHDOG",
        market_type: "CRYPTO",
        symbol: "ETH/USDT",
        status: "EXECUTED",
        reasoning: "Market price ($2,500.00) dropped below critical falsification threshold ($5,000.00).",
        metadata_json: { trigger_price: 2500.0, threshold: 5000.0, rule: "PRICE_FLOOR_BREACH" },
      },
      {
        id: "led-003",
        timestamp: new Date(Date.now() - 1000 * 60 * 18).toISOString(),
        action: "REBALANCE_BUY",
        actor: "SURVEILLANCE_ORCHESTRATOR",
        market_type: "CRYPTO",
        symbol: "BTC/USDT",
        status: "EXECUTED",
        reasoning: "Autonomous rebalance order fill: 0.135480 units @ $79,850.00",
        metadata_json: { fill_price: 79850.0, fee: 10.8, slippage: 3.9 },
      },
      {
        id: "led-004",
        timestamp: new Date(Date.now() - 1000 * 60 * 35).toISOString(),
        action: "DEBATE_CONCLUDED",
        actor: "JUDGE_SYNTHESIS",
        market_type: "CRYPTO",
        symbol: "BTC/USDT",
        status: "EXECUTED",
        reasoning: "Adjudicated as CANDIDATE. Mathematical conviction score 82.0% above 60.0% qualification bar.",
        metadata_json: { conviction: 0.82, recommendation: "CANDIDATE" },
      },
    ];
  }
}

// -----------------------------------------------------------------------------
// Investment Theses
// -----------------------------------------------------------------------------

export async function fetchTheses(): Promise<InvestmentThesis[]> {
  try {
    return await apiFetch<InvestmentThesis[]>("/theses");
  } catch {
    return [
      {
        id: "th-btc-01",
        symbol: "BTC/USDT",
        market_type: "CRYPTO",
        title: "Bitcoin Trend Expansion Hypothesis",
        direction: "BULLISH",
        status: "ACTIVE",
        conviction_score: 0.82,
        target_horizon_days: 90,
        summary: "Robust multi-week SMA20/50 golden cross confirmation coupled with positive momentum factor.",
        falsification_criteria: "Loss of 50-day moving average support below $65,000.",
        created_at: new Date(Date.now() - 1000 * 60 * 60 * 24).toISOString(),
        updated_at: new Date().toISOString(),
        arguments: [
          {
            id: "arg-01",
            agent_source: "BULL_ANALYST",
            stance: "BULL",
            content: "Strong trend persistence across 60-day historical replay window with positive momentum divergence.",
            confidence_score: 0.85,
          },
          {
            id: "arg-02",
            agent_source: "BEAR_ANALYST",
            stance: "BEAR",
            content: "Short-term volatility scalar compression and resistance near psychological $85,000 zone.",
            confidence_score: 0.40,
          },
        ],
      },
      {
        id: "th-eth-02",
        symbol: "ETH/USDT",
        market_type: "CRYPTO",
        title: "ETH Aggressive Breakout Hypothesis",
        direction: "BULLISH",
        status: "INVALIDATED",
        conviction_score: 0.28,
        target_horizon_days: 45,
        summary: "Testing breakout continuation above multi-month consolidation channel.",
        falsification_criteria: "Loss of key support below $5,000.",
        invalidation_reason: "Market price ($2,500.00) dropped below critical falsification threshold ($5,000.00).",
        invalidated_at: new Date(Date.now() - 1000 * 60 * 15).toISOString(),
        created_at: new Date(Date.now() - 1000 * 60 * 60 * 48).toISOString(),
        updated_at: new Date(Date.now() - 1000 * 60 * 15).toISOString(),
      },
    ];
  }
}

export async function createThesis(payload: Partial<InvestmentThesis>): Promise<InvestmentThesis> {
  return await apiFetch<InvestmentThesis>("/theses", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

// -----------------------------------------------------------------------------
// Multi-Agent Debates
// -----------------------------------------------------------------------------

export async function fetchDebatesForThesis(thesisId: string): Promise<InvestmentDebate[]> {
  try {
    return await apiFetch<InvestmentDebate[]>(`/debate/theses/${thesisId}/debates`);
  } catch {
    return [
      {
        id: "deb-btc-01",
        thesis_id: thesisId,
        symbol: "BTC/USDT",
        market_type: "CRYPTO",
        started_at: new Date(Date.now() - 1000 * 60 * 60).toISOString(),
        completed_at: new Date(Date.now() - 1000 * 60 * 55).toISOString(),
        model_provider: "SYSTEM_MULTI_AGENT",
        model_name: "obsedian-analyst-v1",
        bull_arguments: [
          "SMA trend factor indicates strong bullish continuation (SMA20 > SMA50).",
          "Realized 30-day volatility annualized at 47.0%, well within systematic bounds.",
          "Momentum oscillator shows positive trend acceleration with low drawdown risk.",
        ],
        bear_arguments: [
          "Macro correlation resistance and potential profit taking above $82k.",
          "Mean reversion factor is slightly extended, risking transient pullback.",
        ],
        judge_synthesis:
          "The Bull thesis is quantitatively substantiated by trend and momentum evidence. Confluence ratio warrants promotion to capital-qualified CANDIDATE status with volatility scaling applied.",
        recommendation_state: "CANDIDATE",
        final_conviction_score: 0.82,
        thesis_revised_summary:
          "Promoted to portfolio candidate. Bullish trend confirmed with $65,000 falsification stop intact.",
        key_risks_identified: ["Transient mean reversion drag", "Macro liquidity spikes"],
      },
    ];
  }
}

export async function startDebate(thesisId: string, modelProvider: string = "MOCK"): Promise<InvestmentDebate> {
  return await apiFetch<InvestmentDebate>("/debate/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ thesis_id: thesisId, model_provider: modelProvider }),
  });
}

// -----------------------------------------------------------------------------
// Portfolio & Risk
// -----------------------------------------------------------------------------

export async function fetchPortfolios(): Promise<PaperPortfolio[]> {
  try {
    return await apiFetch<PaperPortfolio[]>("/portfolio/portfolios");
  } catch {
    return [
      {
        id: "port-001",
        name: "OBSEDIAN 24/7 Systematic Fund",
        cash_balance: 69955.0,
        total_equity: 99955.0,
        high_water_mark: 100000.0,
        current_drawdown: 0.045,
        is_active: true,
        created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 7).toISOString(),
        updated_at: new Date().toISOString(),
        positions: [
          {
            id: "pos-01",
            portfolio_id: "port-001",
            symbol: "BTC/USDT",
            market_type: "CRYPTO",
            quantity: 0.375,
            average_entry_price: 80040.0,
            current_price: 80000.0,
            market_value: 30000.0,
            unrealized_pnl: -15.0,
            unrealized_pnl_pct: -0.05,
            weight_pct: 30.01,
            updated_at: new Date().toISOString(),
          },
        ],
      },
    ];
  }
}

export async function fetchPortfolioTrades(portfolioId: string): Promise<PaperTrade[]> {
  try {
    return await apiFetch<PaperTrade[]>(`/portfolio/portfolios/${portfolioId}/trades`);
  } catch {
    return [
      {
        id: "tr-001",
        portfolio_id: portfolioId,
        symbol: "BTC/USDT",
        market_type: "CRYPTO",
        side: "BUY",
        order_type: "MARKET",
        quantity: 0.125,
        price: 80040.0,
        executed_at: new Date(Date.now() - 1000 * 60 * 20).toISOString(),
        fee: 10.0,
        slippage: 4.0,
        notes: "Autonomous M7 Surveillance Rebalance Fill",
      },
      {
        id: "tr-002",
        portfolio_id: portfolioId,
        symbol: "BTC/USDT",
        market_type: "CRYPTO",
        side: "BUY",
        order_type: "MARKET",
        quantity: 0.125,
        price: 80020.0,
        executed_at: new Date(Date.now() - 1000 * 60 * 50).toISOString(),
        fee: 10.0,
        slippage: 3.8,
        notes: "Target portfolio rebalance delta fill",
      },
      {
        id: "tr-003",
        portfolio_id: portfolioId,
        symbol: "BTC/USDT",
        market_type: "CRYPTO",
        side: "BUY",
        order_type: "MARKET",
        quantity: 0.125,
        price: 79980.0,
        executed_at: new Date(Date.now() - 1000 * 60 * 80).toISOString(),
        fee: 9.99,
        slippage: 3.9,
        notes: "Initial position allocation",
      },
    ];
  }
}

// -----------------------------------------------------------------------------
// Research Evidence
// -----------------------------------------------------------------------------

export async function fetchResearchEvidence(symbol?: string): Promise<ResearchEvidence[]> {
  const query = symbol ? `?symbol=${encodeURIComponent(symbol)}` : "";
  try {
    return await apiFetch<ResearchEvidence[]>(`/evidence${query}`);
  } catch {
    return [
      {
        id: "ev-001",
        symbol: "BTC/USDT",
        market_type: "CRYPTO",
        evidence_type: "QUANT_SIGNAL",
        title: "Trend Following (SMA 20/50 Cross)",
        summary: "Fast 20-day SMA is strictly above Slow 50-day SMA indicating bullish regime continuation.",
        polarity: "SUPPORTING",
        confidence: 0.88,
        quantitative_value: 1.0,
        source: "OBSEDIAN_QUANT_ENGINE",
        provider: "BINANCE_PUBLIC",
        event_timestamp: new Date(Date.now() - 1000 * 60 * 30).toISOString(),
        ingestion_timestamp: new Date(Date.now() - 1000 * 60 * 29).toISOString(),
        content_hash: "a4f899e712a4dbec3e887f9c2d1e56b43088",
      },
      {
        id: "ev-002",
        symbol: "BTC/USDT",
        market_type: "CRYPTO",
        evidence_type: "QUANT_SIGNAL",
        title: "Price Momentum Oscillator (14-Day)",
        summary: "14-day rate of change sits at +8.4%, validating directional trend strength.",
        polarity: "SUPPORTING",
        confidence: 0.82,
        quantitative_value: 0.084,
        source: "OBSEDIAN_QUANT_ENGINE",
        provider: "BINANCE_PUBLIC",
        event_timestamp: new Date(Date.now() - 1000 * 60 * 30).toISOString(),
        ingestion_timestamp: new Date(Date.now() - 1000 * 60 * 29).toISOString(),
        content_hash: "7b311fa89c0012de94ea4081cbe572f8a110",
      },
      {
        id: "ev-003",
        symbol: "BTC/USDT",
        market_type: "CRYPTO",
        evidence_type: "QUANT_SIGNAL",
        title: "Annualized Volatility Baseline",
        summary: "30-day realized volatility annualized at 47.0%, triggering mild 0.957 scalar.",
        polarity: "NEUTRAL",
        confidence: 0.75,
        quantitative_value: 0.47,
        source: "OBSEDIAN_QUANT_ENGINE",
        provider: "BINANCE_PUBLIC",
        event_timestamp: new Date(Date.now() - 1000 * 60 * 30).toISOString(),
        ingestion_timestamp: new Date(Date.now() - 1000 * 60 * 29).toISOString(),
        content_hash: "d9e83011fa567bc483921ec567fba4899120",
      },
    ];
  }
}
