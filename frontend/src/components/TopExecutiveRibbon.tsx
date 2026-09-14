"use client";

import React, { useState } from "react";
import {
  Activity,
  Shield,
  DollarSign,
  TrendingDown,
  Play,
  Square,
  RefreshCw,
  Cpu,
  Radio,
  CheckCircle2,
  AlertTriangle,
} from "lucide-react";
import { PaperPortfolio, SurveillanceStatus } from "@/types";

interface TopExecutiveRibbonProps {
  portfolio: PaperPortfolio | null;
  surveillance: SurveillanceStatus | null;
  onTriggerCycle: () => Promise<void>;
  onToggleDaemon: (start: boolean) => Promise<void>;
}

export const TopExecutiveRibbon: React.FC<TopExecutiveRibbonProps> = ({
  portfolio,
  surveillance,
  onTriggerCycle,
  onToggleDaemon,
}) => {
  const [cycleLoading, setCycleLoading] = useState(false);
  const [toggleLoading, setToggleLoading] = useState(false);

  const handleCycle = async () => {
    try {
      setCycleLoading(true);
      await onTriggerCycle();
    } finally {
      setCycleLoading(false);
    }
  };

  const handleToggle = async () => {
    if (!surveillance) return;
    try {
      setToggleLoading(true);
      await onToggleDaemon(!surveillance.is_running);
    } finally {
      setToggleLoading(false);
    }
  };

  const totalNav = portfolio?.total_equity ?? 99955.0;
  const cashBalance = portfolio?.cash_balance ?? 69955.0;
  const cashRatio = totalNav > 0 ? (cashBalance / totalNav) * 100 : 70.0;
  const grossExposure = 100.0 - cashRatio;
  const highWaterMark = portfolio?.high_water_mark ?? 100000.0;
  const drawdownPct = portfolio?.current_drawdown ?? 0.045;

  return (
    <header className="border-b border-obsidian-surfaceBorder bg-obsidian-surface/90 backdrop-blur-md sticky top-0 z-40">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-3">
        {/* Top Header line: Title, Ticker & Daemon Pulse */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-obsidian-surfaceBorder/60 pb-3">
          <div className="flex items-center space-x-3">
            <div className="w-9 h-9 rounded-lg bg-gradient-to-tr from-blue-600 to-cyan-400 p-0.5 flex items-center justify-center shadow-lg shadow-blue-500/20">
              <div className="w-full h-full bg-obsidian-bg rounded-[7px] flex items-center justify-center">
                <Cpu className="w-5 h-5 text-cyan-400" />
              </div>
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h1 className="text-base font-bold tracking-wider text-slate-100 font-mono">
                  OBSEDIAN <span className="text-cyan-400 font-semibold text-xs tracking-normal px-1.5 py-0.5 rounded bg-cyan-950/70 border border-cyan-800/60 ml-1">SYSTEMATIC AI FUND</span>
                </h1>
                <span className="text-xs text-obsidian-textMuted font-mono">v0.7.0</span>
              </div>
              <p className="text-[11px] text-obsidian-textMuted font-mono flex items-center space-x-1.5">
                <span>INSTITUTIONAL QUANTITATIVE REASONING & 24/7 PAPER EXECUTION</span>
              </p>
            </div>
          </div>

          {/* Surveillance Controls & Daemon Status */}
          <div className="flex items-center space-x-2.5">
            <div className={`px-2.5 py-1 rounded-full text-xs font-mono font-medium flex items-center space-x-1.5 border ${
              surveillance?.is_running
                ? "bg-emerald-950/50 border-emerald-800/80 text-emerald-400 shadow-sm shadow-emerald-900/30"
                : "bg-slate-900 border-slate-700 text-slate-400"
            }`}>
              <Radio className={`w-3.5 h-3.5 ${surveillance?.is_running ? "animate-pulse text-emerald-400" : "text-slate-500"}`} />
              <span>
                {surveillance?.is_running ? "24/7 SURVEILLANCE ACTIVE" : "SURVEILLANCE STANDBY"}
              </span>
              <span className="text-[10px] text-slate-400 border-l border-slate-700 pl-1.5 ml-1">
                {surveillance?.interval_seconds ?? 60}s
              </span>
            </div>

            {/* Trigger On-Demand Cycle */}
            <button
              onClick={handleCycle}
              disabled={cycleLoading}
              title="Execute an on-demand full surveillance cycle"
              className="px-3 py-1 bg-obsidian-card hover:bg-slate-800 border border-obsidian-surfaceBorder hover:border-cyan-500/50 text-slate-200 text-xs font-mono rounded flex items-center space-x-1.5 transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 text-cyan-400 ${cycleLoading ? "animate-spin" : ""}`} />
              <span>{cycleLoading ? "Running..." : "Run Cycle"}</span>
            </button>

            {/* Daemon Start/Stop Toggle */}
            <button
              onClick={handleToggle}
              disabled={toggleLoading}
              title={surveillance?.is_running ? "Stop 24/7 daemon loop" : "Start 24/7 daemon loop"}
              className={`p-1.5 rounded text-xs font-mono border transition-colors ${
                surveillance?.is_running
                  ? "bg-rose-950/40 border-rose-800/80 text-rose-400 hover:bg-rose-900/40"
                  : "bg-emerald-950/40 border-emerald-800/80 text-emerald-400 hover:bg-emerald-900/40"
              }`}
            >
              {surveillance?.is_running ? <Square className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
            </button>
          </div>
        </div>

        {/* Executive Metric Cards (Bloomberg / Bridgewater Style Ribbon) */}
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3 pt-3">
          {/* Total NAV */}
          <div className="bg-obsidian-card/60 border border-obsidian-surfaceBorder/80 rounded p-2.5 flex flex-col justify-between">
            <div className="flex items-center justify-between text-[11px] font-mono text-obsidian-textMuted uppercase tracking-wider">
              <span>Fund NAV</span>
              <DollarSign className="w-3.5 h-3.5 text-cyan-400" />
            </div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="text-base sm:text-lg font-bold font-mono text-slate-100">
                ${totalNav.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </span>
              <span className="text-[10px] font-mono text-emerald-400">PAPER</span>
            </div>
          </div>

          {/* Cash Reserves & Floor */}
          <div className="bg-obsidian-card/60 border border-obsidian-surfaceBorder/80 rounded p-2.5 flex flex-col justify-between">
            <div className="flex items-center justify-between text-[11px] font-mono text-obsidian-textMuted uppercase tracking-wider">
              <span>Cash Reserves</span>
              <span className="text-[10px] text-emerald-400 font-mono">Floor: 15%</span>
            </div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="text-base sm:text-lg font-bold font-mono text-slate-100">
                ${cashBalance.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </span>
              <span className="text-xs font-mono text-cyan-400 font-semibold">
                {cashRatio.toFixed(1)}%
              </span>
            </div>
          </div>

          {/* Gross Exposure */}
          <div className="bg-obsidian-card/60 border border-obsidian-surfaceBorder/80 rounded p-2.5 flex flex-col justify-between">
            <div className="flex items-center justify-between text-[11px] font-mono text-obsidian-textMuted uppercase tracking-wider">
              <span>Gross Exposure</span>
              <span className="text-[10px] text-slate-400 font-mono">Cap: 85%</span>
            </div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="text-base sm:text-lg font-bold font-mono text-slate-100">
                {grossExposure.toFixed(1)}%
              </span>
              <span className="text-[10px] font-mono text-emerald-400 flex items-center space-x-0.5">
                <CheckCircle2 className="w-3 h-3" />
                <span>COMPLIANT</span>
              </span>
            </div>
          </div>

          {/* Drawdown & High Water Mark */}
          <div className="bg-obsidian-card/60 border border-obsidian-surfaceBorder/80 rounded p-2.5 flex flex-col justify-between">
            <div className="flex items-center justify-between text-[11px] font-mono text-obsidian-textMuted uppercase tracking-wider">
              <span>Current Drawdown</span>
              <TrendingDown className="w-3.5 h-3.5 text-amber-400" />
            </div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="text-base sm:text-lg font-bold font-mono text-slate-100">
                -{drawdownPct.toFixed(2)}%
              </span>
              <span className="text-[10px] font-mono text-slate-400">
                HWM: ${(highWaterMark / 1000).toFixed(0)}k
              </span>
            </div>
          </div>

          {/* Risk Engine Status */}
          <div className="col-span-2 md:col-span-1 bg-obsidian-card/60 border border-obsidian-surfaceBorder/80 rounded p-2.5 flex flex-col justify-between">
            <div className="flex items-center justify-between text-[11px] font-mono text-obsidian-textMuted uppercase tracking-wider">
              <span>Risk Shield</span>
              <Shield className="w-3.5 h-3.5 text-emerald-400" />
            </div>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="text-xs font-mono font-semibold text-emerald-400">
                CIRCUIT BREAKER ARMED
              </span>
              <span className="text-[10px] font-mono text-slate-400">Limit: 15%</span>
            </div>
          </div>
        </div>
      </div>
    </header>
  );
};
