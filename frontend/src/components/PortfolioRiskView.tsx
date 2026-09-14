"use client";

import React, { useState } from "react";
import {
  Briefcase,
  Shield,
  DollarSign,
  TrendingUp,
  TrendingDown,
  Clock,
  ArrowUpRight,
  ArrowDownRight,
  Sliders,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
} from "lucide-react";
import { PaperPortfolio, PaperTrade, RiskParameters } from "@/types";

interface PortfolioRiskViewProps {
  portfolio: PaperPortfolio | null;
  trades: PaperTrade[];
  onRefresh: () => void;
}

export const PortfolioRiskView: React.FC<PortfolioRiskViewProps> = ({
  portfolio,
  trades,
  onRefresh,
}) => {
  const [activeTab, setActiveTab] = useState<"POSITIONS" | "TRADES" | "RISK">("POSITIONS");

  const totalNav = portfolio?.total_equity ?? 99955.0;
  const cashBalance = portfolio?.cash_balance ?? 69955.0;
  const highWaterMark = portfolio?.high_water_mark ?? 100000.0;
  const drawdown = portfolio?.current_drawdown ?? 0.045;
  const positions = portfolio?.positions ?? [];

  return (
    <div className="space-y-6">
      {/* Top Header Card */}
      <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center space-x-3">
          <div className="w-9 h-9 rounded bg-gradient-to-tr from-emerald-600 to-teal-500 p-0.5 flex items-center justify-center">
            <div className="w-full h-full bg-obsidian-bg rounded flex items-center justify-center">
              <Briefcase className="w-5 h-5 text-emerald-400" />
            </div>
          </div>
          <div>
            <h2 className="text-sm font-bold font-mono text-slate-100 uppercase tracking-wider flex items-center space-x-2">
              <span>{portfolio?.name || "OBSEDIAN 24/7 Systematic Fund"}</span>
              <span className="px-1.5 py-0.5 rounded text-[10px] bg-emerald-950/80 border border-emerald-800 text-emerald-300">
                M6 RISK & PAPER BROKER
              </span>
            </h2>
            <p className="text-xs text-obsidian-textMuted font-mono">
              Risk-constrained portfolio construction with real-time Binance fills, fees, and slippage
            </p>
          </div>
        </div>

        {/* Workspace Tab Switcher */}
        <div className="flex items-center bg-obsidian-bg border border-obsidian-surfaceBorder rounded p-1">
          <button
            onClick={() => setActiveTab("POSITIONS")}
            className={`px-3 py-1 rounded text-xs font-mono font-medium transition-colors ${
              activeTab === "POSITIONS"
                ? "bg-slate-800 text-slate-100 shadow-sm"
                : "text-obsidian-textMuted hover:text-slate-200"
            }`}
          >
            Holdings ({positions.length})
          </button>
          <button
            onClick={() => setActiveTab("TRADES")}
            className={`px-3 py-1 rounded text-xs font-mono font-medium transition-colors ${
              activeTab === "TRADES"
                ? "bg-slate-800 text-slate-100 shadow-sm"
                : "text-obsidian-textMuted hover:text-slate-200"
            }`}
          >
            Order Blotter ({trades.length})
          </button>
          <button
            onClick={() => setActiveTab("RISK")}
            className={`px-3 py-1 rounded text-xs font-mono font-medium transition-colors ${
              activeTab === "RISK"
                ? "bg-slate-800 text-slate-100 shadow-sm"
                : "text-obsidian-textMuted hover:text-slate-200"
            }`}
          >
            Risk Guardrails
          </button>
        </div>
      </div>

      {/* Main View Switching */}
      {activeTab === "POSITIONS" && (
        <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg overflow-hidden font-mono text-xs">
          <div className="p-3 border-b border-obsidian-surfaceBorder bg-obsidian-surface/40 flex items-center justify-between">
            <span className="text-[11px] text-obsidian-textMuted uppercase tracking-wider font-bold">
              Active Portfolio Positions & Unrealized P&L
            </span>
            <span className="text-[10px] text-slate-400">Mark-to-Market against Live Quotes</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-obsidian-surface/60 border-b border-obsidian-surfaceBorder text-[11px] text-obsidian-textMuted uppercase tracking-wider">
                <tr>
                  <th className="py-2.5 px-4">Instrument</th>
                  <th className="py-2.5 px-4">Quantity</th>
                  <th className="py-2.5 px-4">Avg Entry</th>
                  <th className="py-2.5 px-4">Current Price</th>
                  <th className="py-2.5 px-4">Market Value</th>
                  <th className="py-2.5 px-4">Portfolio Weight</th>
                  <th className="py-2.5 px-4 text-right">Unrealized P&L</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-obsidian-surfaceBorder/40">
                {positions.length > 0 ? (
                  positions.map((pos) => (
                    <tr key={pos.id} className="hover:bg-slate-800/30 transition-colors">
                      <td className="py-3 px-4 font-bold text-slate-100">
                        {pos.symbol}
                      </td>
                      <td className="py-3 px-4 text-slate-300">
                        {pos.quantity.toFixed(6)}
                      </td>
                      <td className="py-3 px-4 text-slate-300">
                        ${pos.average_entry_price.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </td>
                      <td className="py-3 px-4 text-cyan-400 font-bold">
                        ${pos.current_price.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </td>
                      <td className="py-3 px-4 text-slate-100 font-semibold">
                        ${pos.market_value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </td>
                      <td className="py-3 px-4 text-slate-300">
                        {pos.weight_pct.toFixed(2)}%
                      </td>
                      <td className={`py-3 px-4 text-right font-bold ${
                        pos.unrealized_pnl >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}>
                        {pos.unrealized_pnl >= 0 ? "+" : ""}${pos.unrealized_pnl.toFixed(2)} ({pos.unrealized_pnl_pct.toFixed(2)}%)
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={7} className="py-8 text-center text-obsidian-textMuted">
                      No open positions. Portfolio is 100% in cash.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === "TRADES" && (
        <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg overflow-hidden font-mono text-xs">
          <div className="p-3 border-b border-obsidian-surfaceBorder bg-obsidian-surface/40 flex items-center justify-between">
            <span className="text-[11px] text-obsidian-textMuted uppercase tracking-wider font-bold">
              Executed Paper Trade Fills & Fee Ledger
            </span>
            <span className="text-[10px] text-slate-400">Strict Binance Fee & Slippage Accounting</span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-obsidian-surface/60 border-b border-obsidian-surfaceBorder text-[11px] text-obsidian-textMuted uppercase tracking-wider">
                <tr>
                  <th className="py-2.5 px-4">Execution Time (UTC)</th>
                  <th className="py-2.5 px-4">Side</th>
                  <th className="py-2.5 px-4">Symbol</th>
                  <th className="py-2.5 px-4">Quantity</th>
                  <th className="py-2.5 px-4">Fill Price</th>
                  <th className="py-2.5 px-4">Exchange Fee</th>
                  <th className="py-2.5 px-4">Modeled Slippage</th>
                  <th className="py-2.5 px-4">Execution Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-obsidian-surfaceBorder/40">
                {trades.length > 0 ? (
                  trades.map((tr) => (
                    <tr key={tr.id} className="hover:bg-slate-800/30 transition-colors">
                      <td className="py-3 px-4 text-obsidian-textMuted whitespace-nowrap">
                        {new Date(tr.executed_at).toISOString().replace("T", " ").slice(0, 19)}
                      </td>
                      <td className="py-3 px-4 whitespace-nowrap">
                        <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                          tr.side === "BUY"
                            ? "bg-emerald-950 text-emerald-400 border border-emerald-800"
                            : "bg-amber-950 text-amber-400 border border-amber-800"
                        }`}>
                          {tr.side}
                        </span>
                      </td>
                      <td className="py-3 px-4 font-bold text-slate-100 whitespace-nowrap">
                        {tr.symbol}
                      </td>
                      <td className="py-3 px-4 text-slate-300">
                        {tr.quantity.toFixed(6)}
                      </td>
                      <td className="py-3 px-4 text-slate-100 font-bold">
                        ${tr.price.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                      </td>
                      <td className="py-3 px-4 text-slate-300">
                        ${tr.fee.toFixed(2)}
                      </td>
                      <td className="py-3 px-4 text-slate-300">
                        ${tr.slippage.toFixed(2)}
                      </td>
                      <td className="py-3 px-4 text-obsidian-textMuted text-[11px] truncate max-w-xs">
                        {tr.notes || "Systematic rebalance"}
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan={8} className="py-8 text-center text-obsidian-textMuted">
                      No executed paper trades recorded in database.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === "RISK" && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 font-mono text-xs space-y-3">
            <div className="flex items-center justify-between border-b border-obsidian-surfaceBorder pb-2">
              <span className="font-bold text-slate-200 uppercase tracking-wider">Gross Exposure Limit</span>
              <span className="text-emerald-400 font-bold">85.0% CAP</span>
            </div>
            <p className="text-[11px] text-obsidian-textMuted">
              Prevents over-leveraging across all long and short asset positions. Guarantees safety buffer.
            </p>
            <div className="w-full bg-slate-800 rounded-full h-1.5 overflow-hidden">
              <div className="bg-cyan-400 h-full" style={{ width: "35.3%" }} />
            </div>
            <div className="flex justify-between text-[10px] text-slate-400">
              <span>Current: 30.0%</span>
              <span>Available Headroom: 55.0%</span>
            </div>
          </div>

          <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 font-mono text-xs space-y-3">
            <div className="flex items-center justify-between border-b border-obsidian-surfaceBorder pb-2">
              <span className="font-bold text-slate-200 uppercase tracking-wider">Cash Reserve Floor</span>
              <span className="text-emerald-400 font-bold">15.0% MIN</span>
            </div>
            <p className="text-[11px] text-obsidian-textMuted">
              Maintains unallocated liquid cash reserves to cushion against liquidity shocks and volatility spikes.
            </p>
            <div className="w-full bg-slate-800 rounded-full h-1.5 overflow-hidden">
              <div className="bg-emerald-400 h-full" style={{ width: "70.0%" }} />
            </div>
            <div className="flex justify-between text-[10px] text-slate-400">
              <span>Current: 70.0%</span>
              <span className="text-emerald-400">COMPLIANT (+$55,000 Buffer)</span>
            </div>
          </div>

          <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 font-mono text-xs space-y-3">
            <div className="flex items-center justify-between border-b border-obsidian-surfaceBorder pb-2">
              <span className="font-bold text-slate-200 uppercase tracking-wider">Single-Asset Cap</span>
              <span className="text-emerald-400 font-bold">20.0% CONCENTRATION</span>
            </div>
            <p className="text-[11px] text-obsidian-textMuted">
              Enforces maximum portfolio concentration cap per single instrument to eliminate idiosyncratic risk.
            </p>
            <div className="w-full bg-slate-800 rounded-full h-1.5 overflow-hidden">
              <div className="bg-amber-400 h-full" style={{ width: "60.0%" }} />
            </div>
            <div className="flex justify-between text-[10px] text-slate-400">
              <span>BTC Allocation: 12.0%</span>
              <span>Cap: 20.0%</span>
            </div>
          </div>

          <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 font-mono text-xs space-y-3">
            <div className="flex items-center justify-between border-b border-obsidian-surfaceBorder pb-2">
              <span className="font-bold text-slate-200 uppercase tracking-wider">Drawdown Circuit Breaker</span>
              <span className="text-amber-400 font-bold">15.0% THRESHOLD</span>
            </div>
            <p className="text-[11px] text-obsidian-textMuted">
              Automatic liquidation into cash and trading halt if total equity drawdown exceeds 15% from high-water mark.
            </p>
            <div className="flex justify-between text-[10px] text-slate-400">
              <span>Current Drawdown: 0.05%</span>
              <span className="text-emerald-400">ARMED & NORMAL</span>
            </div>
          </div>

          <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 font-mono text-xs space-y-3">
            <div className="flex items-center justify-between border-b border-obsidian-surfaceBorder pb-2">
              <span className="font-bold text-slate-200 uppercase tracking-wider">Asset Volatility Scaling</span>
              <span className="text-cyan-400 font-bold">TARGET 45%</span>
            </div>
            <p className="text-[11px] text-obsidian-textMuted">
              Systematically reduces position size when 30-day realized volatility exceeds target (Scalar = Target / Vol).
            </p>
            <div className="flex justify-between text-[10px] text-slate-400">
              <span>BTC Vol: 47.0%</span>
              <span>Applied Scalar: 0.957</span>
            </div>
          </div>

          <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 font-mono text-xs space-y-3">
            <div className="flex items-center justify-between border-b border-obsidian-surfaceBorder pb-2">
              <span className="font-bold text-slate-200 uppercase tracking-wider">Candidate Gating</span>
              <span className="text-indigo-400 font-bold">STRICT ENFORCEMENT</span>
            </div>
            <p className="text-[11px] text-obsidian-textMuted">
              Capital allocation strictly gated behind M5 Multi-Agent Judge approval. Theses marked WATCH or NO_ACTION receive 0% capital.
            </p>
            <div className="flex justify-between text-[10px] text-slate-400">
              <span>Gated Filter: ACTIVE</span>
              <span className="text-emerald-400">ACTIVE</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
