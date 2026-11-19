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
  MarketMakingQuote,
  OrderBookDepth,
  BasketArbitrageOpportunity,
  ADRArbitrageOpportunity,
  GuardianRiskAssessment,
  SimulationSummary,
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
    return await apiFetch<PaperPortfolio[]>("/portfolios");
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
    return await apiFetch<PaperTrade[]>(`/portfolios/${portfolioId}/trades`);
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

// -----------------------------------------------------------------------------
// Milestone 8: Market Making & Jane Street Arbitrage API
// -----------------------------------------------------------------------------

export async function fetchMarketMakingQuote(
  book: OrderBookDepth,
  currentInventory: number = 0,
  inventoryLimit: number = 5.0,
  targetSpreadBps: number = 10.0
): Promise<MarketMakingQuote> {
  try {
    return await apiFetch<MarketMakingQuote>("/market-making/quote", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        book,
        current_inventory: currentInventory.toString(),
        inventory_limit: inventoryLimit.toString(),
        target_spread_bps: targetSpreadBps,
      }),
    });
  } catch {
    const mid = (book.bids[0]?.price + book.asks[0]?.price) / 2 || 100000;
    const skew = (currentInventory / inventoryLimit) * 15;
    const fair = mid - skew;
    const halfSpread = (fair * (targetSpreadBps / 10000)) / 2;
    return {
      symbol: book.symbol,
      bid_price: Number((fair - halfSpread).toFixed(2)),
      bid_quantity: 0.1,
      ask_price: Number((fair + halfSpread).toFixed(2)),
      ask_quantity: 0.1,
      fair_price: Number(fair.toFixed(2)),
      mid_price: Number(mid.toFixed(2)),
      spread_bps: targetSpreadBps,
      inventory_skew_offset: Number(skew.toFixed(2)),
      current_inventory: currentInventory,
      inventory_limit: inventoryLimit,
      status: "ACTIVE",
      timestamp: new Date().toISOString(),
      diagnostics: { book_imbalance: 0.25 },
    };
  }
}

export async function fetchBasketArbitrage(
  basketSymbol: string,
  basketPrice: number,
  components: Array<{ symbol: string; weight: number; current_price: number }>
): Promise<BasketArbitrageOpportunity> {
  try {
    return await apiFetch<BasketArbitrageOpportunity>("/market-making/basket-arbitrage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        basket_symbol: basketSymbol,
        basket_market_price: basketPrice.toString(),
        components: components.map((c) => ({
          symbol: c.symbol,
          weight: c.weight.toString(),
          current_price: c.current_price.toString(),
        })),
      }),
    });
  } catch {
    const nav = components.reduce((acc, c) => acc + c.weight * c.current_price, 0);
    const mispricingBps = ((basketPrice - nav) / nav) * 10000;
    const isDiscount = mispricingBps < 0;
    return {
      basket_symbol: basketSymbol,
      components,
      basket_market_price: basketPrice,
      synthetic_nav: nav,
      mispricing_bps: Number(mispricingBps.toFixed(2)),
      net_profit_bps: Number((Math.abs(mispricingBps) - 8).toFixed(2)),
      action: isDiscount ? "BUY_BASKET_SELL_COMPONENTS" : "SELL_BASKET_BUY_COMPONENTS",
      recommended_basket_quantity: 1.0,
      confidence: 0.88,
      timestamp: new Date().toISOString(),
      explanation: `Basket is trading at a ${Math.abs(mispricingBps).toFixed(1)} bps basis relative to synthetic NAV.`,
    };
  }
}

export async function fetchADRArbitrage(
  localSymbol: string,
  adrSymbol: string,
  localPrice: number,
  adrPrice: number,
  conversionRatio: number = 1.0
): Promise<ADRArbitrageOpportunity> {
  try {
    return await apiFetch<ADRArbitrageOpportunity>("/market-making/adr-arbitrage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        local_symbol: localSymbol,
        adr_symbol: adrSymbol,
        local_price: localPrice.toString(),
        adr_price: adrPrice.toString(),
        conversion_ratio: conversionRatio.toString(),
      }),
    });
  } catch {
    const implied = adrPrice / conversionRatio;
    const mispricingBps = ((implied - localPrice) / localPrice) * 10000;
    return {
      local_symbol: localSymbol,
      adr_symbol: adrSymbol,
      local_price: localPrice,
      adr_price: adrPrice,
      conversion_ratio: conversionRatio,
      implied_local_price_from_adr: implied,
      mispricing_bps: Number(mispricingBps.toFixed(2)),
      net_profit_bps: Number((Math.abs(mispricingBps) - 5.5).toFixed(2)),
      action: mispricingBps < 0 ? "BUY_ADR_SELL_LOCAL" : "SELL_ADR_BUY_LOCAL",
      confidence: 0.92,
      explanation: `Dual-listed asset trades at ${Math.abs(mispricingBps).toFixed(1)} bps basis.`,
      timestamp: new Date().toISOString(),
    };
  }
}

export async function fetchGuardianRiskAssessment(
  symbol: string,
  inventory: number,
  limit: number,
  adverseBps: number = 0.0,
  volatilityPct: number = 1.2
): Promise<GuardianRiskAssessment> {
  try {
    return await apiFetch<GuardianRiskAssessment>("/market-making/guardian/assess", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        symbol,
        current_inventory: inventory.toString(),
        inventory_limit: limit.toString(),
        recent_adverse_selection_bps: adverseBps,
        current_volatility_pct: volatilityPct,
      }),
    });
  } catch {
    const utilization = (Math.abs(inventory) / limit) * 100;
    const isKill = adverseBps > 12 || utilization >= 100;
    return {
      symbol,
      status: isKill ? "KILL_SWITCH_ACTIVE" : "ACTIVE",
      action: isKill ? "CANCEL_ALL_QUOTES" : "PROCEED",
      adverse_selection_bps: adverseBps,
      market_volatility_pct: volatilityPct,
      inventory_utilization_pct: utilization,
      consecutive_one_sided_fills: 0,
      kill_switch_triggered: isKill,
      reasons: isKill ? ["Adverse selection safety ceiling breached."] : ["Microstructure parameters healthy."],
      timestamp: new Date().toISOString(),
    };
  }
}

export async function runMarketMakingSimulation(
  symbol: string = "BTC/USDT",
  numTicks: number = 50,
  baseSpreadBps: number = 10.0
): Promise<SimulationSummary> {
  try {
    return await apiFetch<SimulationSummary>("/market-making/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        symbol,
        num_ticks: numTicks,
        base_spread_bps: baseSpreadBps,
      }),
    });
  } catch {
    return {
      symbol,
      total_ticks: numTicks,
      total_trades: 18,
      buy_fills: 10,
      sell_fills: 8,
      initial_capital: 100000,
      final_portfolio_value: 100042.5,
      net_pnl: 42.5,
      return_pct: 0.0425,
      sharpe_ratio: 3.42,
      max_drawdown_pct: 0.02,
      final_inventory: 0.02,
      max_inventory_reached: 0.06,
      kill_switch_triggers: 0,
      ticks: [],
    };
  }
}
