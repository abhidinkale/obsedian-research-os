"use client";

import React, { useState } from "react";
import {
  Activity,
  Binary,
  TrendingUp,
  TrendingDown,
  Hash,
  Clock,
  ShieldCheck,
  Search,
  Filter,
} from "lucide-react";
import { ResearchEvidence } from "@/types";

interface QuantEvidenceViewProps {
  evidence: ResearchEvidence[];
  onRefresh: () => void;
}

export const QuantEvidenceView: React.FC<QuantEvidenceViewProps> = ({
  evidence,
  onRefresh,
}) => {
  const [filterPolarity, setFilterPolarity] = useState<string>("ALL");
  const [searchTerm, setSearchTerm] = useState<string>("");

  const filteredEvidence = evidence.filter((ev) => {
    const matchesPolarity = filterPolarity === "ALL" || ev.polarity === filterPolarity;
    const matchesSearch =
      !searchTerm ||
      ev.symbol.toLowerCase().includes(searchTerm.toLowerCase()) ||
      ev.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      ev.summary.toLowerCase().includes(searchTerm.toLowerCase());
    return matchesPolarity && matchesSearch;
  });

  const getPolarityBadge = (polarity: string) => {
    switch (polarity) {
      case "SUPPORTING":
        return (
          <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-emerald-950 text-emerald-400 border border-emerald-800">
            SUPPORTING
          </span>
        );
      case "CONTRADICTING":
        return (
          <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-rose-950 text-rose-400 border border-rose-800">
            CONTRADICTING
          </span>
        );
      default:
        return (
          <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-slate-800 text-slate-300 border border-slate-700">
            NEUTRAL
          </span>
        );
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Header Card */}
      <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center space-x-3">
          <div className="w-9 h-9 rounded bg-gradient-to-tr from-cyan-600 to-emerald-500 p-0.5 flex items-center justify-center">
            <div className="w-full h-full bg-obsidian-bg rounded flex items-center justify-center">
              <Binary className="w-5 h-5 text-cyan-400" />
            </div>
          </div>
          <div>
            <h2 className="text-sm font-bold font-mono text-slate-100 uppercase tracking-wider flex items-center space-x-2">
              <span>Quant Factor Engine & Canonical Evidence Stream</span>
              <span className="px-1.5 py-0.5 rounded text-[10px] bg-cyan-950/80 border border-cyan-800 text-cyan-300">
                M4.1 + M4.2 SHA-256
              </span>
            </h2>
            <p className="text-xs text-obsidian-textMuted font-mono">
              Strictly causal, deduplicated research evidence feeding into thesis conviction and multi-agent debates
            </p>
          </div>
        </div>

        {/* Filter Controls */}
        <div className="flex items-center space-x-2 font-mono text-xs">
          <div className="flex items-center space-x-1 bg-obsidian-bg border border-obsidian-surfaceBorder rounded px-2 py-1">
            <Filter className="w-3 h-3 text-obsidian-textMuted" />
            <select
              value={filterPolarity}
              onChange={(e) => setFilterPolarity(e.target.value)}
              className="bg-transparent text-slate-200 focus:outline-none cursor-pointer"
            >
              <option value="ALL">All Polarities</option>
              <option value="SUPPORTING">Supporting Only</option>
              <option value="CONTRADICTING">Contradicting Only</option>
              <option value="NEUTRAL">Neutral Only</option>
            </select>
          </div>

          <div className="flex items-center space-x-1.5 bg-obsidian-bg border border-obsidian-surfaceBorder rounded px-2 py-1">
            <Search className="w-3 h-3 text-obsidian-textMuted" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Filter factor..."
              className="bg-transparent text-slate-200 placeholder-obsidian-textMuted focus:outline-none w-32"
            />
          </div>
        </div>
      </div>

      {/* Factor Cards Showcase (SMA, Momentum, Volatility, Mean Reversion) */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 font-mono text-xs">
        <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 space-y-2">
          <div className="flex justify-between items-center text-obsidian-textMuted text-[11px]">
            <span className="flex items-center space-x-1">
              <TrendingUp className="w-3.5 h-3.5 text-emerald-400" />
              <span>Trend Factor (SMA 20/50)</span>
            </span>
            <span className="text-emerald-400 font-bold">+1.0 (BULLISH)</span>
          </div>
          <div className="text-lg font-bold text-slate-100">Golden Cross Intact</div>
          <p className="text-[11px] text-obsidian-textMuted">
            Fast 20-day simple moving average trades strictly above Slow 50-day SMA. Signal confirmed.
          </p>
        </div>

        <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 space-y-2">
          <div className="flex justify-between items-center text-obsidian-textMuted text-[11px]">
            <span className="flex items-center space-x-1">
              <Activity className="w-3.5 h-3.5 text-cyan-400" />
              <span>14-Day Rate-of-Change Momentum</span>
            </span>
            <span className="text-cyan-400 font-bold">+8.4% ROC</span>
          </div>
          <div className="text-lg font-bold text-slate-100">Strong Expansion</div>
          <p className="text-[11px] text-obsidian-textMuted">
            Positive velocity across 14 trading days. No negative divergence detected on volume.
          </p>
        </div>

        <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 space-y-2">
          <div className="flex justify-between items-center text-obsidian-textMuted text-[11px]">
            <span className="flex items-center space-x-1">
              <ShieldCheck className="w-3.5 h-3.5 text-amber-400" />
              <span>30-Day Realized Volatility</span>
            </span>
            <span className="text-amber-400 font-bold">47.0% ANN</span>
          </div>
          <div className="text-lg font-bold text-slate-100">Moderate Regime</div>
          <p className="text-[11px] text-obsidian-textMuted">
            Slightly elevated above 45% target. Systematic volatility scalar 0.957 applied to position sizing.
          </p>
        </div>
      </div>

      {/* Canonical Evidence Table */}
      <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg overflow-hidden font-mono text-xs">
        <div className="p-3 border-b border-obsidian-surfaceBorder bg-obsidian-surface/40 flex items-center justify-between">
          <span className="text-[11px] text-obsidian-textMuted uppercase tracking-wider font-bold">
            Auditable Evidence Stream (Strict UTC Ingestion & Deduplication)
          </span>
          <span className="text-[10px] text-slate-400">{filteredEvidence.length} items logged</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead className="bg-obsidian-surface/60 border-b border-obsidian-surfaceBorder text-[11px] text-obsidian-textMuted uppercase tracking-wider">
              <tr>
                <th className="py-2.5 px-4">Event Time (UTC)</th>
                <th className="py-2.5 px-4">Symbol</th>
                <th className="py-2.5 px-4">Factor Title</th>
                <th className="py-2.5 px-4">Polarity</th>
                <th className="py-2.5 px-4">Confidence</th>
                <th className="py-2.5 px-4">Quantitative Value</th>
                <th className="py-2.5 px-4">SHA-256 Provenance Hash</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-obsidian-surfaceBorder/40">
              {filteredEvidence.map((ev) => (
                <tr key={ev.id} className="hover:bg-slate-800/30 transition-colors">
                  <td className="py-3 px-4 text-obsidian-textMuted whitespace-nowrap">
                    {new Date(ev.event_timestamp).toISOString().replace("T", " ").slice(0, 19)}
                  </td>
                  <td className="py-3 px-4 font-bold text-slate-100 whitespace-nowrap">
                    {ev.symbol}
                  </td>
                  <td className="py-3 px-4 text-slate-200">
                    <div className="font-bold">{ev.title}</div>
                    <div className="text-[11px] text-obsidian-textMuted max-w-sm truncate">{ev.summary}</div>
                  </td>
                  <td className="py-3 px-4 whitespace-nowrap">
                    {getPolarityBadge(ev.polarity)}
                  </td>
                  <td className="py-3 px-4 text-slate-300 font-bold whitespace-nowrap">
                    {(ev.confidence * 100).toFixed(0)}%
                  </td>
                  <td className="py-3 px-4 text-cyan-400 font-bold whitespace-nowrap">
                    {ev.quantitative_value !== undefined ? ev.quantitative_value.toFixed(4) : "N/A"}
                  </td>
                  <td className="py-3 px-4 text-obsidian-textMuted text-[10px] whitespace-nowrap font-mono flex items-center space-x-1 mt-3">
                    <Hash className="w-3 h-3 text-slate-500" />
                    <span>{ev.content_hash.slice(0, 16)}...</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
