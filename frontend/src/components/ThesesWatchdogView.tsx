"use client";

import React, { useState } from "react";
import {
  Target,
  ShieldAlert,
  TrendingUp,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  Plus,
  Clock,
  ExternalLink,
  ChevronRight,
} from "lucide-react";
import { InvestmentThesis } from "@/types";

interface ThesesWatchdogViewProps {
  theses: InvestmentThesis[];
  onCreateThesis: (payload: Partial<InvestmentThesis>) => Promise<void>;
}

export const ThesesWatchdogView: React.FC<ThesesWatchdogViewProps> = ({
  theses,
  onCreateThesis,
}) => {
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [filterStatus, setFilterStatus] = useState<string>("ALL");
  const [formSymbol, setFormSymbol] = useState("BTC/USDT");
  const [formTitle, setFormTitle] = useState("");
  const [formSummary, setFormSummary] = useState("");
  const [formCriteria, setFormCriteria] = useState("");
  const [formHorizon, setFormHorizon] = useState(90);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const filteredTheses = theses.filter(
    (t) => filterStatus === "ALL" || t.status === filterStatus
  );

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formTitle || !formSummary) return;

    try {
      setIsSubmitting(true);
      await onCreateThesis({
        symbol: formSymbol,
        market_type: "CRYPTO",
        title: formTitle,
        direction: "BULLISH",
        target_horizon_days: formHorizon,
        summary: formSummary,
        falsification_criteria: formCriteria,
      });
      setShowCreateModal(false);
      setFormTitle("");
      setFormSummary("");
      setFormCriteria("");
    } finally {
      setIsSubmitting(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "ACTIVE":
        return (
          <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-emerald-950/80 border border-emerald-800 text-emerald-400 flex items-center space-x-1">
            <CheckCircle2 className="w-3 h-3" />
            <span>ACTIVE</span>
          </span>
        );
      case "INVALIDATED":
        return (
          <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-rose-950/80 border border-rose-800 text-rose-400 flex items-center space-x-1">
            <XCircle className="w-3 h-3" />
            <span>INVALIDATED</span>
          </span>
        );
      default:
        return (
          <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-slate-800 border border-slate-700 text-slate-300">
            {status}
          </span>
        );
    }
  };

  return (
    <div className="space-y-6">
      {/* Header & New Thesis Action */}
      <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center space-x-3">
          <div className="w-9 h-9 rounded bg-gradient-to-tr from-cyan-600 to-blue-500 p-0.5 flex items-center justify-center">
            <div className="w-full h-full bg-obsidian-bg rounded flex items-center justify-center">
              <Target className="w-5 h-5 text-cyan-400" />
            </div>
          </div>
          <div>
            <h2 className="text-sm font-bold font-mono text-slate-100 uppercase tracking-wider flex items-center space-x-2">
              <span>Investment Theses & Falsification Radar</span>
              <span className="px-1.5 py-0.5 rounded text-[10px] bg-cyan-950/80 border border-cyan-800 text-cyan-300">
                M4.3 + M7 WATCHDOG
              </span>
            </h2>
            <p className="text-xs text-obsidian-textMuted font-mono">
              Falsifiable investment hypotheses subjected to continuous automated criteria surveillance
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-3">
          {/* Status Filter */}
          <select
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            className="bg-obsidian-bg border border-obsidian-surfaceBorder text-slate-200 text-xs font-mono rounded px-3 py-1.5 focus:outline-none cursor-pointer"
          >
            <option value="ALL">All Statuses</option>
            <option value="ACTIVE">Active Only</option>
            <option value="INVALIDATED">Invalidated Only</option>
          </select>

          {/* Formulate Thesis Button */}
          <button
            onClick={() => setShowCreateModal(true)}
            className="px-3 py-1.5 bg-gradient-to-r from-blue-600 to-cyan-600 hover:from-blue-500 hover:to-cyan-500 text-slate-100 text-xs font-mono font-bold rounded flex items-center space-x-1.5 shadow-md shadow-blue-900/30 transition-all"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Formulate Thesis</span>
          </button>
        </div>
      </div>

      {/* Theses Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {filteredTheses.map((thesis) => (
          <div
            key={thesis.id}
            className={`bg-obsidian-card border rounded-lg p-4 flex flex-col justify-between transition-all ${
              thesis.status === "ACTIVE"
                ? "border-obsidian-surfaceBorder hover:border-cyan-500/50"
                : "border-rose-950/60 bg-rose-950/10"
            }`}
          >
            <div>
              {/* Card Top: Symbol, Direction, Status */}
              <div className="flex items-center justify-between border-b border-obsidian-surfaceBorder/80 pb-2.5 mb-3">
                <div className="flex items-center space-x-2 font-mono">
                  <span className="text-sm font-bold text-slate-100">{thesis.symbol}</span>
                  <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-slate-800 text-slate-300">
                    {thesis.market_type}
                  </span>
                  <span className="text-[10px] text-emerald-400 flex items-center space-x-0.5">
                    <TrendingUp className="w-3 h-3" />
                    <span>{thesis.direction}</span>
                  </span>
                </div>
                {getStatusBadge(thesis.status)}
              </div>

              {/* Title & Summary */}
              <h3 className="text-xs font-mono font-bold text-slate-200 mb-1.5">
                {thesis.title}
              </h3>
              <p className="text-xs font-mono text-obsidian-textMuted leading-relaxed mb-3">
                {thesis.summary}
              </p>

              {/* Falsification Criteria & Distance Radar */}
              <div className="p-2.5 rounded bg-obsidian-bg/80 border border-obsidian-surfaceBorder/80 space-y-2 font-mono text-xs mb-3">
                <div className="flex items-center justify-between text-[11px] text-obsidian-textMuted">
                  <span className="flex items-center space-x-1">
                    <ShieldAlert className="w-3.5 h-3.5 text-amber-400" />
                    <span>Falsification Floor Criteria:</span>
                  </span>
                  <span className="text-slate-300 font-medium">Horizon: {thesis.target_horizon_days}d</span>
                </div>
                <div className="text-[11px] text-slate-300 bg-slate-900/60 p-2 rounded border border-slate-800">
                  {thesis.falsification_criteria || "Loss of 50-day moving average or 35% conviction deterioration."}
                </div>

                {thesis.status === "INVALIDATED" && thesis.invalidation_reason && (
                  <div className="p-2 rounded bg-rose-950/40 border border-rose-800/80 text-[11px] text-rose-300 flex items-start space-x-1.5">
                    <XCircle className="w-3.5 h-3.5 text-rose-400 mt-0.5 flex-shrink-0" />
                    <div>
                      <span className="font-bold">WATCHDOG INVALIDATION:</span> {thesis.invalidation_reason}
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Card Footer: Conviction Score & Timestamps */}
            <div className="border-t border-obsidian-surfaceBorder/60 pt-3 flex items-center justify-between font-mono text-xs">
              <div className="flex items-center space-x-2">
                <span className="text-[11px] text-obsidian-textMuted">Conviction:</span>
                <span
                  className={`font-bold text-xs ${
                    thesis.conviction_score >= 0.6
                      ? "text-emerald-400"
                      : thesis.conviction_score >= 0.35
                      ? "text-amber-400"
                      : "text-rose-400"
                  }`}
                >
                  {(thesis.conviction_score * 100).toFixed(1)}%
                </span>
              </div>
              <span className="text-[10px] text-obsidian-textMuted">
                {new Date(thesis.created_at).toISOString().slice(0, 10)}
              </span>
            </div>
          </div>
        ))}
      </div>

      {/* Formulate Thesis Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg max-w-lg w-full p-5 space-y-4 shadow-2xl font-mono">
            <div className="flex items-center justify-between border-b border-obsidian-surfaceBorder pb-3">
              <h3 className="text-sm font-bold text-slate-100 flex items-center space-x-2">
                <Target className="w-4 h-4 text-cyan-400" />
                <span>Formulate Falsifiable Investment Thesis</span>
              </h3>
              <button
                onClick={() => setShowCreateModal(false)}
                className="text-obsidian-textMuted hover:text-slate-100 text-xs px-2 py-1 rounded bg-slate-800"
              >
                Cancel
              </button>
            </div>

            <form onSubmit={handleCreate} className="space-y-3 text-xs">
              <div>
                <label className="block text-obsidian-textMuted mb-1">Target Symbol</label>
                <select
                  value={formSymbol}
                  onChange={(e) => setFormSymbol(e.target.value)}
                  className="w-full bg-obsidian-bg border border-obsidian-surfaceBorder rounded p-2 text-slate-200"
                >
                  <option value="BTC/USDT">BTC/USDT (Crypto Continuous)</option>
                  <option value="ETH/USDT">ETH/USDT (Crypto Continuous)</option>
                  <option value="SOL/USDT">SOL/USDT (Crypto Continuous)</option>
                </select>
              </div>

              <div>
                <label className="block text-obsidian-textMuted mb-1">Thesis Title</label>
                <input
                  type="text"
                  required
                  value={formTitle}
                  onChange={(e) => setFormTitle(e.target.value)}
                  placeholder="e.g. BTC Golden Cross Trend Continuation"
                  className="w-full bg-obsidian-bg border border-obsidian-surfaceBorder rounded p-2 text-slate-200 placeholder-obsidian-textMuted"
                />
              </div>

              <div>
                <label className="block text-obsidian-textMuted mb-1">Core Investment Premise & Summary</label>
                <textarea
                  required
                  rows={3}
                  value={formSummary}
                  onChange={(e) => setFormSummary(e.target.value)}
                  placeholder="Summarize the core quantitative and empirical rationale..."
                  className="w-full bg-obsidian-bg border border-obsidian-surfaceBorder rounded p-2 text-slate-200 placeholder-obsidian-textMuted"
                />
              </div>

              <div>
                <label className="block text-obsidian-textMuted mb-1">Explicit Falsification Criteria (Watchdog Trigger)</label>
                <input
                  type="text"
                  value={formCriteria}
                  onChange={(e) => setFormCriteria(e.target.value)}
                  placeholder="e.g. Loss of key support level below $70,000"
                  className="w-full bg-obsidian-bg border border-obsidian-surfaceBorder rounded p-2 text-slate-200 placeholder-obsidian-textMuted"
                />
              </div>

              <div>
                <label className="block text-obsidian-textMuted mb-1">Target Horizon (Days)</label>
                <input
                  type="number"
                  min={7}
                  max={365}
                  value={formHorizon}
                  onChange={(e) => setFormHorizon(Number(e.target.value))}
                  className="w-full bg-obsidian-bg border border-obsidian-surfaceBorder rounded p-2 text-slate-200"
                />
              </div>

              <div className="pt-2 flex justify-end space-x-2">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-3 py-1.5 rounded bg-slate-800 text-slate-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="px-4 py-1.5 rounded bg-cyan-600 hover:bg-cyan-500 font-bold text-slate-100 disabled:opacity-50"
                >
                  {isSubmitting ? "Creating..." : "Formulate & Register"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
