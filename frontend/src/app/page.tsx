"use client";

import React, { useEffect, useState, useCallback } from "react";
import {
  Radio,
  Scale,
  Target,
  Briefcase,
  Binary,
  Layers,
  Cpu,
  RefreshCw,
  Sliders,
  Shield,
  Activity,
  Zap,
} from "lucide-react";

import { TopExecutiveRibbon } from "@/components/TopExecutiveRibbon";
import { SurveillanceLedgerView } from "@/components/SurveillanceLedgerView";
import { DebateArenaView } from "@/components/DebateArenaView";
import { ThesesWatchdogView } from "@/components/ThesesWatchdogView";
import { PortfolioRiskView } from "@/components/PortfolioRiskView";
import { QuantEvidenceView } from "@/components/QuantEvidenceView";
import { MarketMakingCockpitView } from "@/components/MarketMakingCockpitView";

import {
  fetchSurveillanceStatus,
  triggerSurveillanceCycle,
  toggleSurveillanceWorker,
  fetchDecisionLedger,
  fetchTheses,
  createThesis,
  fetchDebatesForThesis,
  startDebate,
  fetchPortfolios,
  fetchPortfolioTrades,
  fetchResearchEvidence,
} from "@/lib/api";

import {
  SurveillanceStatus,
  DecisionLedgerEntry,
  InvestmentThesis,
  InvestmentDebate,
  PaperPortfolio,
  PaperTrade,
  ResearchEvidence,
} from "@/types";

type WorkspaceTab = "SURVEILLANCE" | "DEBATE" | "THESES" | "PORTFOLIO" | "QUANT" | "HFT";

export default function TerminalPage() {
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("SURVEILLANCE");
  const [loading, setLoading] = useState(true);

  // Core Data States
  const [surveillance, setSurveillance] = useState<SurveillanceStatus | null>(null);
  const [ledgerEntries, setLedgerEntries] = useState<DecisionLedgerEntry[]>([]);
  const [theses, setTheses] = useState<InvestmentThesis[]>([]);
  const [debates, setDebates] = useState<InvestmentDebate[]>([]);
  const [portfolio, setPortfolio] = useState<PaperPortfolio | null>(null);
  const [trades, setTrades] = useState<PaperTrade[]>([]);
  const [evidence, setEvidence] = useState<ResearchEvidence[]>([]);

  // Load all terminal data from API (or fallback)
  const refreshAll = useCallback(async () => {
    try {
      const [survData, ledgerData, thesesData, portsData, evData] = await Promise.all([
        fetchSurveillanceStatus(),
        fetchDecisionLedger(),
        fetchTheses(),
        fetchPortfolios(),
        fetchResearchEvidence(),
      ]);

      setSurveillance(survData);
      setLedgerEntries(ledgerData);
      setTheses(thesesData);
      setEvidence(evData);

      const activePort = portsData[0] || null;
      setPortfolio(activePort);

      if (activePort) {
        const tradeHistory = await fetchPortfolioTrades(activePort.id);
        setTrades(tradeHistory);
      }

      if (thesesData.length > 0) {
        const primaryThesis = thesesData[0];
        const debateHistory = await fetchDebatesForThesis(primaryThesis.id);
        setDebates(debateHistory);
      }
    } catch (err) {
      console.error("Error refreshing terminal data:", err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshAll();
    const intervalId = setInterval(refreshAll, 12000); // 12s institutional refresh
    return () => clearInterval(intervalId);
  }, [refreshAll]);

  // Action handlers
  const handleTriggerCycle = async () => {
    try {
      await triggerSurveillanceCycle();
      await refreshAll();
    } catch (err) {
      console.error("Failed to run on-demand cycle:", err);
    }
  };

  const handleToggleDaemon = async (start: boolean) => {
    try {
      const updated = await toggleSurveillanceWorker(start);
      setSurveillance(updated);
      await refreshAll();
    } catch (err) {
      console.error("Failed to toggle daemon:", err);
    }
  };

  const handleCreateThesis = async (payload: Partial<InvestmentThesis>) => {
    try {
      await createThesis(payload);
      await refreshAll();
    } catch (err) {
      console.error("Failed to create thesis:", err);
    }
  };

  const handleStartDebate = async (thesisId: string) => {
    try {
      const deb = await startDebate(thesisId);
      setDebates((prev) => [deb, ...prev]);
      await refreshAll();
    } catch (err) {
      console.error("Failed to run debate:", err);
    }
  };

  return (
    <div className="min-h-screen bg-obsidian-bg text-slate-100 flex flex-col font-sans selection:bg-cyan-500/30 selection:text-cyan-200">
      {/* Top Executive Ribbon */}
      <TopExecutiveRibbon
        portfolio={portfolio}
        surveillance={surveillance}
        onTriggerCycle={handleTriggerCycle}
        onToggleDaemon={handleToggleDaemon}
      />

      {/* Workspace Navigation Bar */}
      <div className="border-b border-obsidian-surfaceBorder bg-obsidian-surface/60 backdrop-blur-sm sticky top-[138px] z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <nav className="flex space-x-1 sm:space-x-4 overflow-x-auto py-2">
            {/* Tab 1: Surveillance & Ledger */}
            <button
              onClick={() => setActiveTab("SURVEILLANCE")}
              className={`flex items-center space-x-2 px-3 py-2 rounded text-xs font-mono font-bold transition-all whitespace-nowrap ${
                activeTab === "SURVEILLANCE"
                  ? "bg-cyan-950/80 text-cyan-300 border border-cyan-700/80 shadow-sm shadow-cyan-950/40"
                  : "text-obsidian-textMuted hover:text-slate-200 hover:bg-slate-800/40"
              }`}
            >
              <Radio className="w-3.5 h-3.5 text-cyan-400" />
              <span>Surveillance & Decision Ledger</span>
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-slate-800 text-slate-300 border border-slate-700">
                {ledgerEntries.length}
              </span>
            </button>

            {/* Tab 2: Debate Arena */}
            <button
              onClick={() => setActiveTab("DEBATE")}
              className={`flex items-center space-x-2 px-3 py-2 rounded text-xs font-mono font-bold transition-all whitespace-nowrap ${
                activeTab === "DEBATE"
                  ? "bg-purple-950/80 text-purple-300 border border-purple-700/80 shadow-sm shadow-purple-950/40"
                  : "text-obsidian-textMuted hover:text-slate-200 hover:bg-slate-800/40"
              }`}
            >
              <Scale className="w-3.5 h-3.5 text-indigo-400" />
              <span>Multi-Agent Debate Arena</span>
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-slate-800 text-slate-300 border border-slate-700">
                {debates.length}
              </span>
            </button>

            {/* Tab 3: Theses & Watchdog */}
            <button
              onClick={() => setActiveTab("THESES")}
              className={`flex items-center space-x-2 px-3 py-2 rounded text-xs font-mono font-bold transition-all whitespace-nowrap ${
                activeTab === "THESES"
                  ? "bg-blue-950/80 text-blue-300 border border-blue-700/80 shadow-sm shadow-blue-950/40"
                  : "text-obsidian-textMuted hover:text-slate-200 hover:bg-slate-800/40"
              }`}
            >
              <Target className="w-3.5 h-3.5 text-blue-400" />
              <span>Theses & Falsification Radar</span>
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-slate-800 text-slate-300 border border-slate-700">
                {theses.length}
              </span>
            </button>

            {/* Tab 4: Portfolio & Risk */}
            <button
              onClick={() => setActiveTab("PORTFOLIO")}
              className={`flex items-center space-x-2 px-3 py-2 rounded text-xs font-mono font-bold transition-all whitespace-nowrap ${
                activeTab === "PORTFOLIO"
                  ? "bg-emerald-950/80 text-emerald-300 border border-emerald-700/80 shadow-sm shadow-emerald-950/40"
                  : "text-obsidian-textMuted hover:text-slate-200 hover:bg-slate-800/40"
              }`}
            >
              <Briefcase className="w-3.5 h-3.5 text-emerald-400" />
              <span>Portfolio, Risk & Paper Blotter</span>
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-slate-800 text-slate-300 border border-slate-700">
                {portfolio?.positions?.length || 0}
              </span>
            </button>

            {/* Tab 5: Quant Factor Signals */}
            <button
              onClick={() => setActiveTab("QUANT")}
              className={`flex items-center space-x-2 px-3 py-2 rounded text-xs font-mono font-bold transition-all whitespace-nowrap ${
                activeTab === "QUANT"
                  ? "bg-teal-950/80 text-teal-300 border border-teal-700/80 shadow-sm shadow-teal-950/40"
                  : "text-obsidian-textMuted hover:text-slate-200 hover:bg-slate-800/40"
              }`}
            >
              <Binary className="w-3.5 h-3.5 text-teal-400" />
              <span>Quant Factor & Evidence Stream</span>
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-slate-800 text-slate-300 border border-slate-700">
                {evidence.length}
              </span>
            </button>

            {/* Tab 6: Jane Street HFT & Market Making */}
            <button
              onClick={() => setActiveTab("HFT")}
              className={`flex items-center space-x-2 px-3 py-2 rounded text-xs font-mono font-bold transition-all whitespace-nowrap ${
                activeTab === "HFT"
                  ? "bg-cyan-950/80 text-cyan-300 border border-cyan-700/80 shadow-sm shadow-cyan-950/40"
                  : "text-obsidian-textMuted hover:text-slate-200 hover:bg-slate-800/40"
              }`}
            >
              <Zap className="w-3.5 h-3.5 text-cyan-400" />
              <span>Jane Street HFT & Arbitrage</span>
              <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-cyan-900/60 text-cyan-300 border border-cyan-700">
                M8
              </span>
            </button>
          </nav>
        </div>
      </div>

      {/* Main Workspace Body */}
      <main className="flex-1 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6 w-full">
        {loading ? (
          <div className="py-24 text-center space-y-3 font-mono text-xs text-obsidian-textMuted">
            <RefreshCw className="w-6 h-6 text-cyan-400 animate-spin mx-auto" />
            <div>Synchronizing institutional terminal state with OBSEDIAN Core Engine...</div>
          </div>
        ) : (
          <>
            {activeTab === "SURVEILLANCE" && (
              <SurveillanceLedgerView
                surveillance={surveillance}
                ledgerEntries={ledgerEntries}
                onRefresh={refreshAll}
              />
            )}

            {activeTab === "DEBATE" && (
              <DebateArenaView
                theses={theses}
                debates={debates}
                onStartDebate={handleStartDebate}
              />
            )}

            {activeTab === "THESES" && (
              <ThesesWatchdogView
                theses={theses}
                onCreateThesis={handleCreateThesis}
              />
            )}

            {activeTab === "PORTFOLIO" && (
              <PortfolioRiskView
                portfolio={portfolio}
                trades={trades}
                onRefresh={refreshAll}
              />
            )}

            {activeTab === "QUANT" && (
              <QuantEvidenceView
                evidence={evidence}
                onRefresh={refreshAll}
              />
            )}

            {activeTab === "HFT" && <MarketMakingCockpitView />}
          </>
        )}
      </main>

      {/* Institutional Terminal Footer */}
      <footer className="border-t border-obsidian-surfaceBorder bg-obsidian-surface/60 py-3 mt-12 font-mono text-[11px] text-obsidian-textMuted">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-2">
          <div className="flex items-center space-x-2">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            <span className="text-slate-300">OBSEDIAN // SYSTEMATIC AI HEDGE FUND TERMINAL</span>
            <span>· Milestone 7 Autonomous Engine Online</span>
          </div>
          <div className="flex items-center space-x-3 text-slate-400">
            <span>STRICT UTC</span>
            <span>·</span>
            <span>SHA-256 DEDUPLICATED</span>
            <span>·</span>
            <span>PURE PAPER TRADING</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
