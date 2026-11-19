"use client";

import React, { useState, useEffect } from "react";
import {
  TrendingUp,
  TrendingDown,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Zap,
  Activity,
  Layers,
  ArrowRightLeft,
  Sliders,
  Play,
  RotateCcw,
  CheckCircle2,
  AlertTriangle,
} from "lucide-react";

import {
  MarketMakingQuote,
  BasketArbitrageOpportunity,
  ADRArbitrageOpportunity,
  GuardianRiskAssessment,
  SimulationSummary,
} from "@/types";

import {
  fetchMarketMakingQuote,
  fetchBasketArbitrage,
  fetchADRArbitrage,
  fetchGuardianRiskAssessment,
  runMarketMakingSimulation,
} from "@/lib/api";

export function MarketMakingCockpitView() {
  const [inventory, setInventory] = useState<number>(0.0);
  const [inventoryLimit] = useState<number>(5.0);
  const [spreadBps, setSpreadBps] = useState<number>(10.0);
  const [quote, setQuote] = useState<MarketMakingQuote | null>(null);
  const [basketArb, setBasketArb] = useState<BasketArbitrageOpportunity | null>(null);
  const [adrArb, setAdrArb] = useState<ADRArbitrageOpportunity | null>(null);
  const [guardian, setGuardian] = useState<GuardianRiskAssessment | null>(null);
  const [simResults, setSimResults] = useState<SimulationSummary | null>(null);
  const [isSimulating, setIsSimulating] = useState<boolean>(false);

  // Simulated base order book
  const baseBook = {
    symbol: "BTC/USDT",
    market_type: "CRYPTO" as const,
    bids: [
      { price: 99950, quantity: 3.5 },
      { price: 99900, quantity: 6.0 },
      { price: 99850, quantity: 12.0 },
    ],
    asks: [
      { price: 100050, quantity: 2.0 },
      { price: 100100, quantity: 5.5 },
      { price: 100150, quantity: 10.0 },
    ],
    timestamp: new Date().toISOString(),
  };

  // Refresh dynamic quotes when inventory slider or spread changes
  useEffect(() => {
    let isMounted = true;

    async function loadData() {
      const [quoteRes, basketRes, adrRes, guardianRes] = await Promise.all([
        fetchMarketMakingQuote(baseBook, inventory, inventoryLimit, spreadBps),
        fetchBasketArbitrage("CRYPTO_MEGA_INDEX", 60850, [
          { symbol: "BTC", weight: 0.6, current_price: 100000 },
          { symbol: "ETH", weight: 0.3, current_price: 3000 },
          { symbol: "SOL", weight: 0.1, current_price: 200 },
        ]),
        fetchADRArbitrage("VALE_LOC", "VALE_ADR", 100.0, 99.4, 1.0),
        fetchGuardianRiskAssessment("BTC/USDT", inventory, inventoryLimit, 2.5, 1.4),
      ]);

      if (isMounted) {
        setQuote(quoteRes);
        setBasketArb(basketRes);
        setAdrArb(adrRes);
        setGuardian(guardianRes);
      }
    }

    loadData();
    return () => {
      isMounted = false;
    };
  }, [inventory, spreadBps]);

  const handleRunSimulation = async () => {
    setIsSimulating(true);
    try {
      const summary = await runMarketMakingSimulation("BTC/USDT", 100, spreadBps);
      setSimResults(summary);
    } finally {
      setIsSimulating(false);
    }
  };

  return (
    <div className="space-y-6 text-slate-100">
      {/* Top Banner: Jane Street Architecture Overview */}
      <div className="rounded-xl border border-cyan-500/30 bg-gradient-to-r from-slate-900 via-cyan-950/20 to-slate-900 p-5 shadow-2xl backdrop-blur-md">
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <span className="flex h-2.5 w-2.5 rounded-full bg-cyan-400 animate-pulse" />
              <h2 className="text-lg font-bold tracking-wider text-cyan-300 uppercase">
                Milestone 8: Jane Street High-Frequency Market Making & Arbitrage Cockpit
              </h2>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Avellaneda-Stoikov inventory skewing, synthetic ETF & ADR dual-listing arbitrage, and 24/7 Agentic Guardian risk circuit breakers.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={handleRunSimulation}
              disabled={isSimulating}
              className="flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50 shadow-lg shadow-cyan-500/20"
            >
              <Play className={`h-3.5 w-3.5 ${isSimulating ? "animate-spin" : ""}`} />
              {isSimulating ? "Running 100 Ticks..." : "Run ETC Simulation"}
            </button>
            <button
              onClick={() => setInventory(0)}
              className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-700 transition"
            >
              <RotateCcw className="h-3 w-3" />
              Reset Inv
            </button>
          </div>
        </div>
      </div>

      {/* Grid: Order Book & Skew Slider (Left) + Arbitrage & Guardian (Right) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Column: Order Book Depth & Inventory Skew Controller */}
        <div className="space-y-6 lg:col-span-7">
          {/* L2 Order Book Depth Visualizer */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-cyan-400" />
                <h3 className="text-sm font-semibold text-slate-200">Level-2 Order Book Depth & Micro-Price</h3>
              </div>
              <span className="font-mono text-xs text-slate-400">BTC/USDT • 10.0 bps Spread</span>
            </div>

            {/* Asks (Sells) */}
            <div className="mt-4 space-y-1.5 font-mono text-xs">
              <div className="grid grid-cols-3 text-slate-500 text-[10px] uppercase tracking-wider pb-1">
                <span>Price (USD)</span>
                <span className="text-right">Size (BTC)</span>
                <span className="text-right">Total Depth</span>
              </div>
              {baseBook.asks.slice().reverse().map((ask, idx) => (
                <div key={idx} className="relative grid grid-cols-3 py-1 px-2 rounded bg-red-950/20 text-red-400">
                  <div
                    className="absolute right-0 top-0 bottom-0 bg-red-500/10 rounded"
                    style={{ width: `${(ask.quantity / 12) * 100}%` }}
                  />
                  <span className="relative font-bold">${ask.price.toLocaleString()}</span>
                  <span className="relative text-right">{ask.quantity.toFixed(2)}</span>
                  <span className="relative text-right text-slate-400">${(ask.price * ask.quantity).toLocaleString()}</span>
                </div>
              ))}
            </div>

            {/* Center Spread / Fair Price Bar */}
            <div className="my-3 flex items-center justify-between rounded-lg border border-cyan-500/30 bg-slate-950/80 px-4 py-2.5 font-mono text-xs">
              <div>
                <span className="text-[10px] text-slate-400 uppercase block">Mid Price</span>
                <span className="font-bold text-slate-200">${quote ? quote.mid_price.toLocaleString() : "100,000"}</span>
              </div>
              <div className="text-center">
                <span className="text-[10px] text-cyan-400 uppercase block">Weighted Micro-Price</span>
                <span className="font-bold text-cyan-300">${quote ? quote.fair_price.toLocaleString() : "100,025"}</span>
              </div>
              <div className="text-right">
                <span className="text-[10px] text-slate-400 uppercase block">Quoted Spread</span>
                <span className="font-bold text-emerald-400">{quote ? quote.spread_bps.toFixed(1) : "10.0"} bps</span>
              </div>
            </div>

            {/* Bids (Buys) */}
            <div className="space-y-1.5 font-mono text-xs">
              {baseBook.bids.map((bid, idx) => (
                <div key={idx} className="relative grid grid-cols-3 py-1 px-2 rounded bg-emerald-950/20 text-emerald-400">
                  <div
                    className="absolute right-0 top-0 bottom-0 bg-emerald-500/10 rounded"
                    style={{ width: `${(bid.quantity / 12) * 100}%` }}
                  />
                  <span className="relative font-bold">${bid.price.toLocaleString()}</span>
                  <span className="relative text-right">{bid.quantity.toFixed(2)}</span>
                  <span className="relative text-right text-slate-400">${(bid.price * bid.quantity).toLocaleString()}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Avellaneda-Stoikov Inventory Skew Slider Controller */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <Sliders className="h-4 w-4 text-amber-400" />
                <h3 className="text-sm font-semibold text-slate-200">Avellaneda-Stoikov Inventory Skew Control</h3>
              </div>
              <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                inventory > 0 ? "bg-cyan-500/20 text-cyan-300" : inventory < 0 ? "bg-amber-500/20 text-amber-300" : "bg-slate-800 text-slate-400"
              }`}>
                {inventory > 0 ? `Long (+${inventory} BTC)` : inventory < 0 ? `Short (${inventory} BTC)` : "Neutral (0 BTC)"}
              </span>
            </div>

            <div className="mt-4 space-y-4">
              <div>
                <div className="flex justify-between text-xs text-slate-400 mb-2">
                  <span>Short Boundary (-5.0 BTC)</span>
                  <span className="font-bold text-slate-200">Current Position: {inventory >= 0 ? `+${inventory}` : inventory} BTC</span>
                  <span>Long Boundary (+5.0 BTC)</span>
                </div>
                <input
                  type="range"
                  min="-5"
                  max="5"
                  step="0.5"
                  value={inventory}
                  onChange={(e) => setInventory(parseFloat(e.target.value))}
                  className="w-full accent-cyan-400 cursor-pointer"
                />
              </div>

              {/* Dynamic Quote Cards Driven by Skew */}
              <div className="grid grid-cols-2 gap-3 pt-2">
                <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/20 p-3">
                  <div className="flex items-center justify-between text-[11px] text-emerald-400">
                    <span>Our Quoted Bid</span>
                    <span className="font-mono">{quote?.bid_quantity} BTC</span>
                  </div>
                  <div className="mt-1 font-mono text-lg font-bold text-emerald-300">
                    ${quote ? quote.bid_price.toLocaleString() : "99,974.50"}
                  </div>
                  <span className="text-[10px] text-slate-400">
                    {inventory > 0 ? "Shifted down to deter buying" : inventory < 0 ? "Shifted up to accumulate" : "Centered"}
                  </span>
                </div>

                <div className="rounded-lg border border-red-500/30 bg-red-950/20 p-3">
                  <div className="flex items-center justify-between text-[11px] text-red-400">
                    <span>Our Quoted Ask</span>
                    <span className="font-mono">{quote?.ask_quantity} BTC</span>
                  </div>
                  <div className="mt-1 font-mono text-lg font-bold text-red-300">
                    ${quote ? quote.ask_price.toLocaleString() : "100,075.50"}
                  </div>
                  <span className="text-[10px] text-slate-400">
                    {inventory > 0 ? "Shifted down to offload long" : inventory < 0 ? "Shifted up to deter selling" : "Centered"}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Right Column: Jane Street Arbitrage + 24/7 Guardian */}
        <div className="space-y-6 lg:col-span-5">
          {/* Jane Street Synthetic ETF / Basket Arbitrage Card */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <ArrowRightLeft className="h-4 w-4 text-emerald-400" />
                <h3 className="text-sm font-semibold text-slate-200">Jane Street Synthetic ETF Arbitrage</h3>
              </div>
              <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-[10px] font-bold text-emerald-300 uppercase">
                {basketArb ? basketArb.action.replace(/_/g, " ") : "SCANNING"}
              </span>
            </div>

            <div className="mt-4 space-y-3 font-mono text-xs">
              <div className="flex justify-between text-slate-400">
                <span>Basket Symbol:</span>
                <span className="text-slate-200 font-bold">{basketArb?.basket_symbol || "CRYPTO_MEGA_INDEX"}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Basket Market Price:</span>
                <span className="text-slate-200">${basketArb?.basket_market_price.toLocaleString()}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Synthetic NAV:</span>
                <span className="text-cyan-300 font-bold">${basketArb?.synthetic_nav.toLocaleString()}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Basis Mispricing:</span>
                <span className={basketArb && basketArb.mispricing_bps < 0 ? "text-emerald-400 font-bold" : "text-amber-400 font-bold"}>
                  {basketArb ? `${basketArb.mispricing_bps} bps` : "-19.7 bps"}
                </span>
              </div>
              <div className="flex justify-between border-t border-slate-800 pt-2 text-slate-400">
                <span>Net Edge (After Fees):</span>
                <span className="text-emerald-400 font-bold">+{basketArb?.net_profit_bps} bps</span>
              </div>
            </div>
          </div>

          {/* Dual-Listing / ADR Arbitrage Card */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-purple-400" />
                <h3 className="text-sm font-semibold text-slate-200">ADR Dual-Listing Arbitrage</h3>
              </div>
              <span className="rounded bg-purple-500/20 px-2 py-0.5 text-[10px] font-bold text-purple-300 uppercase">
                {adrArb ? adrArb.action.replace(/_/g, " ") : "SCANNING"}
              </span>
            </div>

            <div className="mt-4 space-y-3 font-mono text-xs">
              <div className="flex justify-between text-slate-400">
                <span>Pair:</span>
                <span className="text-slate-200 font-bold">{adrArb?.adr_symbol} vs {adrArb?.local_symbol}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Implied Price (ADR):</span>
                <span className="text-slate-200">${adrArb?.implied_local_price_from_adr.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Local Primary Price:</span>
                <span className="text-slate-200">${adrArb?.local_price.toFixed(2)}</span>
              </div>
              <div className="flex justify-between border-t border-slate-800 pt-2 text-slate-400">
                <span>Net Profit Edge:</span>
                <span className="text-emerald-400 font-bold">+{adrArb?.net_profit_bps} bps</span>
              </div>
            </div>
          </div>

          {/* 24/7 Agentic Guardian Card */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-5 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                {guardian?.kill_switch_triggered ? (
                  <ShieldAlert className="h-4 w-4 text-red-400" />
                ) : (
                  <ShieldCheck className="h-4 w-4 text-emerald-400" />
                )}
                <h3 className="text-sm font-semibold text-slate-200">24/7 Agentic Guardian (Circuit Breaker)</h3>
              </div>
              <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                guardian?.kill_switch_triggered ? "bg-red-500/20 text-red-400 animate-pulse" : "bg-emerald-500/20 text-emerald-400"
              }`}>
                {guardian?.status}
              </span>
            </div>

            <div className="mt-4 space-y-3 text-xs">
              <div className="flex justify-between text-slate-400">
                <span>Action:</span>
                <span className="font-bold text-slate-200">{guardian?.action}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Adverse Selection Rate:</span>
                <span className="font-mono text-cyan-300 font-bold">{guardian?.adverse_selection_bps} bps</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Inventory Utilization:</span>
                <span className="font-mono text-slate-200">{guardian?.inventory_utilization_pct.toFixed(1)}%</span>
              </div>
              <div className="rounded bg-slate-950 p-2 text-[11px] text-slate-300 border border-slate-800">
                <span className="text-[10px] text-slate-500 block uppercase">Audit Trace:</span>
                {guardian?.reasons.join(" • ")}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Section: Electronic Trading Challenge Simulation Output */}
      {simResults && (
        <div className="rounded-xl border border-cyan-500/30 bg-slate-900/95 p-5 shadow-2xl">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <div className="flex items-center gap-2">
              <Zap className="h-4 w-4 text-cyan-400" />
              <h3 className="text-sm font-semibold text-slate-200">ETC High-Frequency Matching Results (100 Ticks)</h3>
            </div>
            <span className="text-xs text-slate-400 font-mono">Benchmark Session: {simResults.symbol}</span>
          </div>

          <div className="mt-4 grid grid-cols-2 gap-4 md:grid-cols-6 font-mono text-xs">
            <div className="rounded-lg bg-slate-950 p-3 border border-slate-800">
              <span className="text-[10px] text-slate-400 uppercase block">Total Fills</span>
              <span className="text-base font-bold text-slate-100">{simResults.total_trades}</span>
              <span className="text-[10px] text-slate-500 block">Buys: {simResults.buy_fills} | Sells: {simResults.sell_fills}</span>
            </div>
            <div className="rounded-lg bg-slate-950 p-3 border border-slate-800">
              <span className="text-[10px] text-slate-400 uppercase block">Net PnL</span>
              <span className={`text-base font-bold ${simResults.net_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                ${simResults.net_pnl >= 0 ? `+${simResults.net_pnl.toFixed(2)}` : simResults.net_pnl.toFixed(2)}
              </span>
              <span className="text-[10px] text-slate-500 block">({simResults.return_pct > 0 ? `+${simResults.return_pct}%` : `${simResults.return_pct}%`})</span>
            </div>
            <div className="rounded-lg bg-slate-950 p-3 border border-slate-800">
              <span className="text-[10px] text-slate-400 uppercase block">Sharpe Ratio</span>
              <span className="text-base font-bold text-cyan-300">{simResults.sharpe_ratio}</span>
              <span className="text-[10px] text-slate-500 block">Annualized</span>
            </div>
            <div className="rounded-lg bg-slate-950 p-3 border border-slate-800">
              <span className="text-[10px] text-slate-400 uppercase block">Max Drawdown</span>
              <span className="text-base font-bold text-amber-400">{simResults.max_drawdown_pct.toFixed(2)}%</span>
              <span className="text-[10px] text-slate-500 block">Conservative Risk</span>
            </div>
            <div className="rounded-lg bg-slate-950 p-3 border border-slate-800">
              <span className="text-[10px] text-slate-400 uppercase block">Final Inv</span>
              <span className="text-base font-bold text-slate-200">{simResults.final_inventory} BTC</span>
              <span className="text-[10px] text-slate-500 block">Peak: {simResults.max_inventory_reached} BTC</span>
            </div>
            <div className="rounded-lg bg-slate-950 p-3 border border-slate-800">
              <span className="text-[10px] text-slate-400 uppercase block">Kill Switches</span>
              <span className="text-base font-bold text-purple-300">{simResults.kill_switch_triggers}</span>
              <span className="text-[10px] text-slate-500 block">Safety Triggers</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
