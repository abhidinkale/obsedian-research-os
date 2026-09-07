"use client";

import React from "react";
import { EngineModule } from "@/types";
import {
  LineChart,
  Newspaper,
  BookOpen,
  Binary,
  TrendingUp,
  TrendingDown,
  Briefcase,
  ShieldAlert,
  FileCheck,
  BrainCircuit,
  History,
  LayoutDashboard,
} from "lucide-react";

const MODULES: EngineModule[] = [
  {
    id: 1,
    name: "Market Data Engine",
    category: "Core Data",
    description: "Ingestion & normalization for quotes, bars, and order books.",
    status: "INITIALIZED",
    iconName: "LineChart",
  },
  {
    id: 2,
    name: "News/Event Engine",
    category: "Core Data",
    description: "Regulatory filings (SEC/SEBI), transcripts, and news sentiment.",
    status: "INITIALIZED",
    iconName: "Newspaper",
  },
  {
    id: 3,
    name: "Fundamental Research Agent",
    category: "Intelligence",
    description: "Financial statement forensics, unit economics, and management evaluation.",
    status: "INITIALIZED",
    iconName: "BookOpen",
  },
  {
    id: 4,
    name: "Quant Agent",
    category: "Intelligence",
    description: "Factor models, volatility regimes, momentum, and technical signals.",
    status: "INITIALIZED",
    iconName: "Binary",
  },
  {
    id: 5,
    name: "Bull Agent",
    category: "Intelligence",
    description: "Upside arguments, secular tailwinds, margin expansion, optionality.",
    status: "INITIALIZED",
    iconName: "TrendingUp",
  },
  {
    id: 6,
    name: "Bear Agent",
    category: "Intelligence",
    description: "Downside risks, multiple contraction, competitive threats, red flags.",
    status: "INITIALIZED",
    iconName: "TrendingDown",
  },
  {
    id: 7,
    name: "Portfolio Manager",
    category: "Intelligence",
    description: "Synthesizes agent debates and sizes optimal risk-adjusted allocations.",
    status: "INITIALIZED",
    iconName: "Briefcase",
  },
  {
    id: 8,
    name: "Risk Engine",
    category: "Execution",
    description: "Pre-trade and post-trade safety: max drawdown, VAR, position caps.",
    status: "INITIALIZED",
    iconName: "ShieldAlert",
  },
  {
    id: 9,
    name: "Paper Trading Engine",
    category: "Execution",
    description: "Deterministic order simulation, fills, slippage, and cash accounting.",
    status: "INITIALIZED",
    iconName: "FileCheck",
  },
  {
    id: 10,
    name: "Thesis / Memory Engine",
    category: "Audit",
    description: "Investment hypotheses, falsification criteria, historical memory.",
    status: "INITIALIZED",
    iconName: "BrainCircuit",
  },
  {
    id: 11,
    name: "Decision Ledger",
    category: "Audit",
    description: "Immutable cryptographically verifiable record of agent reasoning & trades.",
    status: "INITIALIZED",
    iconName: "History",
  },
  {
    id: 12,
    name: "Portfolio Dashboard",
    category: "Execution",
    description: "Unified web cockpit displaying active theses, risk envelopes, and debates.",
    status: "INITIALIZED",
    iconName: "LayoutDashboard",
  },
];

const renderIcon = (name: string) => {
  const props = { className: "w-4 h-4 text-blue-400" };
  switch (name) {
    case "LineChart":
      return <LineChart {...props} />;
    case "Newspaper":
      return <Newspaper {...props} />;
    case "BookOpen":
      return <BookOpen {...props} />;
    case "Binary":
      return <Binary {...props} />;
    case "TrendingUp":
      return <TrendingUp className="w-4 h-4 text-emerald-400" />;
    case "TrendingDown":
      return <TrendingDown className="w-4 h-4 text-rose-400" />;
    case "Briefcase":
      return <Briefcase {...props} />;
    case "ShieldAlert":
      return <ShieldAlert className="w-4 h-4 text-amber-400" />;
    case "FileCheck":
      return <FileCheck {...props} />;
    case "BrainCircuit":
      return <BrainCircuit {...props} />;
    case "History":
      return <History {...props} />;
    case "LayoutDashboard":
      return <LayoutDashboard {...props} />;
    default:
      return <LineChart {...props} />;
  }
};

export const ArchitectureMap: React.FC = () => {
  return (
    <div className="space-y-3">
      <div>
        <h2 className="text-base font-semibold text-slate-100 font-mono">
          System Components & Modular Engine Matrix
        </h2>
        <p className="text-xs text-obsidian-textMuted">
          12 decoupled components ready for milestone-by-milestone implementation.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
        {MODULES.map((m) => (
          <div
            key={m.id}
            className="p-4 rounded-xl bg-obsidian-card border border-obsidian-surfaceBorder hover:border-slate-700 transition"
          >
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center space-x-2">
                <div className="p-1.5 rounded bg-obsidian-surface border border-obsidian-surfaceBorder">
                  {renderIcon(m.iconName)}
                </div>
                <span className="text-xs font-mono font-medium text-slate-200">
                  {m.id}. {m.name}
                </span>
              </div>
              <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-blue-500/10 text-blue-400 border border-blue-500/20">
                {m.category}
              </span>
            </div>
            <p className="text-xs text-obsidian-textMuted leading-relaxed">
              {m.description}
            </p>
            <div className="mt-3 pt-2 border-t border-obsidian-surfaceBorder/60 flex items-center justify-between">
              <span className="text-[10px] font-mono text-slate-500">
                Package: engines/{m.name.toLowerCase().replace(/[^a-z0-9]/g, "_")}
              </span>
              <span className="text-[10px] font-mono text-emerald-400 flex items-center space-x-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                <span>CONTRACT READY</span>
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
