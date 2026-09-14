"use client";

import React, { useState } from "react";
import {
  Scale,
  TrendingUp,
  TrendingDown,
  Shield,
  Play,
  CheckCircle2,
  AlertCircle,
  HelpCircle,
  Sparkles,
  Bot,
  Percent,
} from "lucide-react";
import { InvestmentDebate, InvestmentThesis } from "@/types";

interface DebateArenaViewProps {
  theses: InvestmentThesis[];
  debates: InvestmentDebate[];
  onStartDebate: (thesisId: string) => Promise<void>;
}

export const DebateArenaView: React.FC<DebateArenaViewProps> = ({
  theses,
  debates,
  onStartDebate,
}) => {
  const [selectedDebateId, setSelectedDebateId] = useState<string>(debates[0]?.id || "");
  const [targetThesisId, setTargetThesisId] = useState<string>(theses[0]?.id || "");
  const [debateLoading, setDebateLoading] = useState(false);

  const activeDebate = debates.find((d) => d.id === selectedDebateId) || debates[0];

  const handleLaunchDebate = async () => {
    if (!targetThesisId) return;
    try {
      setDebateLoading(true);
      await onStartDebate(targetThesisId);
    } finally {
      setDebateLoading(false);
    }
  };

  const getRecommendationBadge = (rec: string) => {
    switch (rec) {
      case "CANDIDATE":
        return (
          <span className="px-2.5 py-1 rounded text-xs font-mono font-bold bg-emerald-950/80 border border-emerald-800 text-emerald-400 flex items-center space-x-1.5 shadow-sm shadow-emerald-900/40">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
            <span>QUALIFIED CANDIDATE (CAPITAL APPROVED)</span>
          </span>
        );
      case "WATCH":
        return (
          <span className="px-2.5 py-1 rounded text-xs font-mono font-bold bg-amber-950/80 border border-amber-800 text-amber-400 flex items-center space-x-1.5">
            <AlertCircle className="w-3.5 h-3.5 text-amber-400" />
            <span>WATCHLIST (GATED OUT OF CAPITAL)</span>
          </span>
        );
      default:
        return (
          <span className="px-2.5 py-1 rounded text-xs font-mono font-bold bg-rose-950/80 border border-rose-800 text-rose-400 flex items-center space-x-1.5">
            <AlertCircle className="w-3.5 h-3.5 text-rose-400" />
            <span>NO ACTION (0% ALLOCATION)</span>
          </span>
        );
    }
  };

  return (
    <div className="space-y-6">
      {/* Debate Arena Selector & Launch Bar */}
      <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center space-x-3">
          <div className="w-9 h-9 rounded bg-gradient-to-tr from-purple-600 to-indigo-500 p-0.5 flex items-center justify-center">
            <div className="w-full h-full bg-obsidian-bg rounded flex items-center justify-center">
              <Scale className="w-5 h-5 text-indigo-400" />
            </div>
          </div>
          <div>
            <h2 className="text-sm font-bold font-mono text-slate-100 uppercase tracking-wider flex items-center space-x-2">
              <span>Multi-Agent Investment Debate Arena</span>
              <span className="px-1.5 py-0.5 rounded text-[10px] bg-purple-950/80 border border-purple-800 text-purple-300">
                M5 AUDITABLE AI
              </span>
            </h2>
            <p className="text-xs text-obsidian-textMuted font-mono">
              Adversarial Bull Analyst vs. Bear Analyst reasoning adjudicated by Quantitative Judge
            </p>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex items-center space-x-3">
          <select
            value={selectedDebateId}
            onChange={(e) => setSelectedDebateId(e.target.value)}
            className="bg-obsidian-bg border border-obsidian-surfaceBorder text-slate-200 text-xs font-mono rounded px-3 py-1.5 focus:outline-none cursor-pointer"
          >
            {debates.map((d) => (
              <option key={d.id} value={d.id}>
                {d.symbol} — {d.recommendation_state} ({new Date(d.started_at).toLocaleTimeString()})
              </option>
            ))}
          </select>

          {/* Launch New Debate */}
          <div className="flex items-center space-x-1.5 border-l border-obsidian-surfaceBorder pl-3">
            <select
              value={targetThesisId}
              onChange={(e) => setTargetThesisId(e.target.value)}
              className="bg-obsidian-bg border border-obsidian-surfaceBorder text-slate-200 text-xs font-mono rounded px-2 py-1.5 focus:outline-none"
            >
              {theses.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.symbol} — {t.title.slice(0, 20)}...
                </option>
              ))}
            </select>
            <button
              onClick={handleLaunchDebate}
              disabled={debateLoading}
              className="px-3 py-1.5 bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-500 hover:to-purple-500 text-slate-100 text-xs font-mono font-bold rounded flex items-center space-x-1.5 shadow-md shadow-indigo-900/30 transition-all disabled:opacity-50"
            >
              <Sparkles className={`w-3.5 h-3.5 ${debateLoading ? "animate-spin" : ""}`} />
              <span>{debateLoading ? "Synthesizing..." : "Initiate Debate"}</span>
            </button>
          </div>
        </div>
      </div>

      {activeDebate ? (
        <div className="space-y-4">
          {/* Central Judge Adjudication Ribbon */}
          <div className="bg-obsidian-card border border-indigo-900/50 rounded-lg p-4 shadow-lg shadow-indigo-950/20">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-obsidian-surfaceBorder pb-3 mb-3">
              <div className="flex items-center space-x-2.5">
                <Bot className="w-5 h-5 text-indigo-400" />
                <div>
                  <h3 className="text-xs font-mono font-bold text-slate-200 uppercase tracking-wider">
                    Quantitative Judge Synthesis & Capital Adjudication
                  </h3>
                  <span className="text-[11px] text-obsidian-textMuted font-mono">
                    Model: {activeDebate.model_provider} ({activeDebate.model_name}) · Strict UTC Causality
                  </span>
                </div>
              </div>
              <div className="flex items-center space-x-3">
                {getRecommendationBadge(activeDebate.recommendation_state)}
              </div>
            </div>

            {/* Conviction Score & Synthesis */}
            <div className="grid grid-cols-1 md:grid-cols-4 gap-4 items-center">
              {/* Conviction Gauge */}
              <div className="bg-obsidian-bg/80 border border-obsidian-surfaceBorder rounded p-3 text-center">
                <div className="text-[11px] font-mono text-obsidian-textMuted uppercase">
                  Conviction Score: S / (S + C)
                </div>
                <div className="text-2xl font-mono font-bold text-cyan-400 mt-1">
                  {(activeDebate.final_conviction_score * 100).toFixed(1)}%
                </div>
                <div className="w-full bg-slate-800 rounded-full h-1.5 mt-2 overflow-hidden">
                  <div
                    className={`h-full ${
                      activeDebate.final_conviction_score >= 0.6
                        ? "bg-emerald-400"
                        : activeDebate.final_conviction_score >= 0.35
                        ? "bg-amber-400"
                        : "bg-rose-500"
                    }`}
                    style={{ width: `${Math.min(100, Math.max(0, activeDebate.final_conviction_score * 100))}%` }}
                  />
                </div>
                <div className="text-[10px] font-mono text-obsidian-textMuted mt-1">
                  Qualification threshold: 60.0%
                </div>
              </div>

              {/* Synthesis Text */}
              <div className="md:col-span-3 text-xs font-mono text-slate-200 leading-relaxed bg-slate-900/60 p-3 rounded border border-slate-800">
                <span className="text-indigo-400 font-bold uppercase tracking-wider block mb-1">
                  Judge Adjudication Reasoning:
                </span>
                {activeDebate.judge_synthesis || "Adversarial confluence evaluated. Conviction derived from empirical quant evidence."}
                
                {activeDebate.key_risks_identified && activeDebate.key_risks_identified.length > 0 && (
                  <div className="mt-2 pt-2 border-t border-slate-800 flex items-center space-x-2 text-[11px]">
                    <span className="text-amber-400 font-bold">Key Risks Identified:</span>
                    <span className="text-slate-300">{activeDebate.key_risks_identified.join(" · ")}</span>
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* 2-Column Adversarial Matrix: Bull Analyst vs. Bear Analyst */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Bull Analyst Panel */}
            <div className="bg-obsidian-card border border-emerald-900/40 rounded-lg p-4 flex flex-col">
              <div className="flex items-center justify-between border-b border-emerald-900/40 pb-2.5 mb-3">
                <div className="flex items-center space-x-2">
                  <TrendingUp className="w-4 h-4 text-emerald-400" />
                  <h3 className="text-xs font-mono font-bold text-emerald-300 uppercase tracking-wider">
                    Bull Analyst Case (Thesis Defense)
                  </h3>
                </div>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-emerald-950 text-emerald-400 border border-emerald-800">
                  CONFIDENCE: 85%
                </span>
              </div>

              <div className="space-y-2.5 font-mono text-xs text-slate-200 leading-relaxed flex-1">
                {activeDebate.bull_arguments && activeDebate.bull_arguments.length > 0 ? (
                  activeDebate.bull_arguments.map((arg, idx) => (
                    <div key={idx} className="p-2.5 rounded bg-emerald-950/20 border border-emerald-900/30 flex items-start space-x-2">
                      <span className="text-emerald-400 font-bold text-[11px]">#{idx + 1}</span>
                      <p>{arg}</p>
                    </div>
                  ))
                ) : (
                  <div className="text-obsidian-textMuted py-4 text-center">No explicit bull arguments recorded.</div>
                )}
              </div>
            </div>

            {/* Bear Analyst Panel */}
            <div className="bg-obsidian-card border border-rose-900/40 rounded-lg p-4 flex flex-col">
              <div className="flex items-center justify-between border-b border-rose-900/40 pb-2.5 mb-3">
                <div className="flex items-center space-x-2">
                  <TrendingDown className="w-4 h-4 text-rose-400" />
                  <h3 className="text-xs font-mono font-bold text-rose-300 uppercase tracking-wider">
                    Bear Analyst Case (Counter-Hypothesis)
                  </h3>
                </div>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-rose-950 text-rose-400 border border-rose-800">
                  CRITIQUE WEIGHT: HIGH
                </span>
              </div>

              <div className="space-y-2.5 font-mono text-xs text-slate-200 leading-relaxed flex-1">
                {activeDebate.bear_arguments && activeDebate.bear_arguments.length > 0 ? (
                  activeDebate.bear_arguments.map((arg, idx) => (
                    <div key={idx} className="p-2.5 rounded bg-rose-950/20 border border-rose-900/30 flex items-start space-x-2">
                      <span className="text-rose-400 font-bold text-[11px]">#{idx + 1}</span>
                      <p>{arg}</p>
                    </div>
                  ))
                ) : (
                  <div className="text-obsidian-textMuted py-4 text-center">No explicit bear counter-arguments recorded.</div>
                )}
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-12 text-center text-obsidian-textMuted font-mono text-xs">
          Select a thesis above and click &quot;Initiate Debate&quot; to run an autonomous multi-agent investment debate.
        </div>
      )}
    </div>
  );
};
