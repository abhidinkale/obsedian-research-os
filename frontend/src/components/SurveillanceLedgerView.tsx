"use client";

import React, { useState } from "react";
import {
  Radio,
  Clock,
  ShieldAlert,
  Search,
  Filter,
  CheckCircle,
  AlertTriangle,
  XCircle,
  Info,
  Layers,
  ArrowUpRight,
  ExternalLink,
  ChevronRight,
} from "lucide-react";
import {
  SurveillanceStatus,
  DecisionLedgerEntry,
  SurveillanceAlert,
} from "@/types";

interface SurveillanceLedgerViewProps {
  surveillance: SurveillanceStatus | null;
  ledgerEntries: DecisionLedgerEntry[];
  onRefresh: () => void;
}

export const SurveillanceLedgerView: React.FC<SurveillanceLedgerViewProps> = ({
  surveillance,
  ledgerEntries,
  onRefresh,
}) => {
  const [filterAction, setFilterAction] = useState<string>("ALL");
  const [searchTerm, setSearchTerm] = useState<string>("");
  const [selectedEntry, setSelectedEntry] = useState<DecisionLedgerEntry | null>(null);

  const filteredLedger = ledgerEntries.filter((entry) => {
    const matchesAction = filterAction === "ALL" || entry.action.includes(filterAction);
    const matchesSearch =
      !searchTerm ||
      entry.symbol?.toLowerCase().includes(searchTerm.toLowerCase()) ||
      entry.actor.toLowerCase().includes(searchTerm.toLowerCase()) ||
      entry.reasoning.toLowerCase().includes(searchTerm.toLowerCase());
    return matchesAction && matchesSearch;
  });

  const getActorBadge = (actor: string) => {
    if (actor.includes("FALSIFICATION")) {
      return (
        <span className="px-2 py-0.5 rounded text-[11px] font-mono font-semibold bg-rose-950/70 border border-rose-800/80 text-rose-300 flex items-center space-x-1 w-fit">
          <ShieldAlert className="w-3 h-3" />
          <span>FALSIFICATION_WATCHDOG</span>
        </span>
      );
    }
    if (actor.includes("ORCHESTRATOR")) {
      return (
        <span className="px-2 py-0.5 rounded text-[11px] font-mono font-semibold bg-cyan-950/70 border border-cyan-800/80 text-cyan-300 flex items-center space-x-1 w-fit">
          <Radio className="w-3 h-3" />
          <span>SURVEILLANCE_ORCHESTRATOR</span>
        </span>
      );
    }
    return (
      <span className="px-2 py-0.5 rounded text-[11px] font-mono font-semibold bg-purple-950/70 border border-purple-800/80 text-purple-300 flex items-center space-x-1 w-fit">
        <Layers className="w-3 h-3" />
        <span>{actor}</span>
      </span>
    );
  };

  const getActionBadge = (action: string) => {
    if (action.includes("INVALIDATED")) {
      return (
        <span className="text-rose-400 font-mono font-bold text-xs flex items-center space-x-1">
          <XCircle className="w-3.5 h-3.5" />
          <span>{action}</span>
        </span>
      );
    }
    if (action.includes("BUY")) {
      return (
        <span className="text-emerald-400 font-mono font-bold text-xs flex items-center space-x-1">
          <ArrowUpRight className="w-3.5 h-3.5" />
          <span>{action}</span>
        </span>
      );
    }
    if (action.includes("SELL")) {
      return (
        <span className="text-amber-400 font-mono font-bold text-xs flex items-center space-x-1">
          <span>{action}</span>
        </span>
      );
    }
    return (
      <span className="text-cyan-400 font-mono font-bold text-xs flex items-center space-x-1">
        <span>{action}</span>
      </span>
    );
  };

  const getSeverityBadge = (severity: string) => {
    switch (severity) {
      case "CRITICAL":
        return <span className="text-[10px] font-mono text-rose-400 font-bold">CRITICAL</span>;
      case "WARNING":
        return <span className="text-[10px] font-mono text-amber-400 font-bold">WARNING</span>;
      default:
        return <span className="text-[10px] font-mono text-cyan-400 font-bold">INFO</span>;
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Overview: 24/7 Loop Telemetry & Active Alert Stream */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Left: Engine Telemetry Panel */}
        <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4">
          <div className="flex items-center justify-between border-b border-obsidian-surfaceBorder/80 pb-2.5 mb-3">
            <h3 className="text-xs font-mono font-bold tracking-wider text-slate-200 uppercase flex items-center space-x-2">
              <Radio className="w-4 h-4 text-cyan-400 animate-pulse" />
              <span>Surveillance Loop Telemetry</span>
            </h3>
            <span className="text-[10px] font-mono text-emerald-400 bg-emerald-950/60 border border-emerald-800/80 px-2 py-0.5 rounded">
              {surveillance?.last_cycle_status || "ACTIVE"}
            </span>
          </div>

          <div className="space-y-2.5 font-mono text-xs">
            <div className="flex justify-between items-center py-1 border-b border-obsidian-surfaceBorder/40">
              <span className="text-obsidian-textMuted">Total Cycles Completed:</span>
              <span className="text-slate-100 font-semibold">{surveillance?.total_cycles_completed ?? 18}</span>
            </div>
            <div className="flex justify-between items-center py-1 border-b border-obsidian-surfaceBorder/40">
              <span className="text-obsidian-textMuted">Execution Cadence:</span>
              <span className="text-slate-100 font-semibold">{surveillance?.interval_seconds ?? 60} seconds</span>
            </div>
            <div className="flex justify-between items-center py-1 border-b border-obsidian-surfaceBorder/40">
              <span className="text-obsidian-textMuted">Last Cycle Latency:</span>
              <span className="text-cyan-400 font-semibold">{surveillance?.last_cycle_duration_ms?.toFixed(1) ?? "1865.4"} ms</span>
            </div>
            <div className="flex justify-between items-center py-1 border-b border-obsidian-surfaceBorder/40">
              <span className="text-obsidian-textMuted">Monitored Universe:</span>
              <div className="flex space-x-1.5">
                {(surveillance?.tracked_universe ?? ["BTC/USDT", "ETH/USDT"]).map((sym) => (
                  <span key={sym} className="px-1.5 py-0.5 rounded bg-slate-800 text-[11px] text-slate-200 border border-slate-700">
                    {sym}
                  </span>
                ))}
              </div>
            </div>
            <div className="flex justify-between items-center py-1">
              <span className="text-obsidian-textMuted">Watchdog Scan Protocol:</span>
              <span className="text-emerald-400 text-[11px]">NUMERICAL_FLOOR + CONVICTION_DECAY</span>
            </div>
          </div>
        </div>

        {/* Right: Surveillance Alert Stream */}
        <div className="lg:col-span-2 bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg p-4 flex flex-col">
          <div className="flex items-center justify-between border-b border-obsidian-surfaceBorder/80 pb-2.5 mb-3">
            <h3 className="text-xs font-mono font-bold tracking-wider text-slate-200 uppercase flex items-center space-x-2">
              <ShieldAlert className="w-4 h-4 text-amber-400" />
              <span>Real-Time Surveillance Alerts</span>
            </h3>
            <span className="text-[10px] font-mono text-obsidian-textMuted">
              {surveillance?.recent_alerts?.length ?? 0} events in buffer
            </span>
          </div>

          <div className="space-y-2 flex-1 overflow-y-auto max-h-[160px] pr-1">
            {(surveillance?.recent_alerts && surveillance.recent_alerts.length > 0) ? (
              surveillance.recent_alerts.map((alert, idx) => (
                <div
                  key={idx}
                  className={`p-2 rounded border text-xs font-mono flex items-start space-x-2.5 ${
                    alert.severity === "CRITICAL"
                      ? "bg-rose-950/40 border-rose-800/60 text-rose-200"
                      : alert.severity === "WARNING"
                      ? "bg-amber-950/40 border-amber-800/60 text-amber-200"
                      : "bg-cyan-950/30 border-cyan-800/50 text-cyan-200"
                  }`}
                >
                  <div className="mt-0.5">{getSeverityBadge(alert.severity)}</div>
                  <div className="flex-1">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-[11px] text-slate-300">[{alert.category}] {alert.symbol}</span>
                      <span className="text-[10px] text-obsidian-textMuted">
                        {new Date(alert.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                    <p className="text-[11px] mt-0.5 text-slate-200/90">{alert.message}</p>
                  </div>
                </div>
              ))
            ) : (
              <div className="text-center py-6 text-xs text-obsidian-textMuted font-mono">
                No critical surveillance alerts. All market conditions within normal parameters.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Main Section: Immutable Decision Ledger Table */}
      <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg overflow-hidden">
        {/* Ledger Header & Search/Filter Controls */}
        <div className="p-4 border-b border-obsidian-surfaceBorder flex flex-col md:flex-row md:items-center justify-between gap-3 bg-obsidian-surface/40">
          <div>
            <h2 className="text-sm font-bold font-mono text-slate-100 uppercase tracking-wider flex items-center space-x-2">
              <Layers className="w-4 h-4 text-cyan-400" />
              <span>Immutable Decision Ledger Audit Trail</span>
            </h2>
            <p className="text-xs text-obsidian-textMuted font-mono mt-0.5">
              Strictly auditable record of all autonomous invalidations, rebalancing orders, and circuit breakers
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Action Filter */}
            <div className="flex items-center space-x-1 bg-obsidian-bg border border-obsidian-surfaceBorder rounded px-2 py-1">
              <Filter className="w-3 h-3 text-obsidian-textMuted" />
              <select
                value={filterAction}
                onChange={(e) => setFilterAction(e.target.value)}
                className="bg-transparent text-xs font-mono text-slate-200 focus:outline-none cursor-pointer"
              >
                <option value="ALL">All Actions</option>
                <option value="INVALIDATED">Invalidations</option>
                <option value="BUY">Rebalance Buys</option>
                <option value="SELL">Rebalance Sells</option>
                <option value="DEBATE">Debate Concluded</option>
              </select>
            </div>

            {/* Search Input */}
            <div className="flex items-center space-x-1.5 bg-obsidian-bg border border-obsidian-surfaceBorder rounded px-2.5 py-1">
              <Search className="w-3.5 h-3.5 text-obsidian-textMuted" />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search symbol, actor, reason..."
                className="bg-transparent text-xs font-mono text-slate-200 placeholder-obsidian-textMuted focus:outline-none w-44"
              />
            </div>
          </div>
        </div>

        {/* Ledger Records Table */}
        <div className="overflow-x-auto">
          <table className="w-full text-left font-mono text-xs">
            <thead className="bg-obsidian-surface/80 border-b border-obsidian-surfaceBorder text-[11px] text-obsidian-textMuted uppercase tracking-wider">
              <tr>
                <th className="py-2.5 px-4">Timestamp (UTC)</th>
                <th className="py-2.5 px-4">Action</th>
                <th className="py-2.5 px-4">Actor</th>
                <th className="py-2.5 px-4">Symbol</th>
                <th className="py-2.5 px-4">Status</th>
                <th className="py-2.5 px-4">Quantitative Reasoning / Evidence Justification</th>
                <th className="py-2.5 px-3 text-right">Audit</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-obsidian-surfaceBorder/40">
              {filteredLedger.length > 0 ? (
                filteredLedger.map((entry) => (
                  <tr
                    key={entry.id}
                    onClick={() => setSelectedEntry(entry)}
                    className="hover:bg-slate-800/40 cursor-pointer transition-colors"
                  >
                    <td className="py-3 px-4 text-obsidian-textMuted whitespace-nowrap">
                      {new Date(entry.timestamp).toISOString().replace("T", " ").slice(0, 19)}
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      {getActionBadge(entry.action)}
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      {getActorBadge(entry.actor)}
                    </td>
                    <td className="py-3 px-4 font-bold text-slate-200 whitespace-nowrap">
                      {entry.symbol || "—"}
                    </td>
                    <td className="py-3 px-4 whitespace-nowrap">
                      <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-emerald-950/70 border border-emerald-800/80 text-emerald-400">
                        {entry.status}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-slate-300 max-w-md truncate">
                      {entry.reasoning}
                    </td>
                    <td className="py-3 px-3 text-right">
                      <ChevronRight className="w-4 h-4 text-obsidian-textMuted inline" />
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-obsidian-textMuted font-mono">
                    No decision ledger entries match your filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Decision Audit Inspect Modal */}
      {selectedEntry && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-lg max-w-2xl w-full p-5 space-y-4 shadow-2xl font-mono">
            <div className="flex items-center justify-between border-b border-obsidian-surfaceBorder pb-3">
              <div className="flex items-center space-x-2">
                <Layers className="w-5 h-5 text-cyan-400" />
                <h3 className="text-sm font-bold text-slate-100">
                  Decision Audit Record: {selectedEntry.id}
                </h3>
              </div>
              <button
                onClick={() => setSelectedEntry(null)}
                className="text-obsidian-textMuted hover:text-slate-100 text-xs px-2 py-1 rounded bg-slate-800 border border-slate-700"
              >
                Close (ESC)
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs bg-obsidian-bg p-3 rounded border border-obsidian-surfaceBorder/60">
              <div>
                <span className="text-obsidian-textMuted">Action:</span>{" "}
                <span className="text-slate-100 font-bold">{selectedEntry.action}</span>
              </div>
              <div>
                <span className="text-obsidian-textMuted">Actor:</span>{" "}
                <span className="text-cyan-400 font-bold">{selectedEntry.actor}</span>
              </div>
              <div>
                <span className="text-obsidian-textMuted">Symbol:</span>{" "}
                <span className="text-slate-100 font-bold">{selectedEntry.symbol || "GLOBAL"}</span>
              </div>
              <div>
                <span className="text-obsidian-textMuted">Execution Status:</span>{" "}
                <span className="text-emerald-400 font-bold">{selectedEntry.status}</span>
              </div>
              <div className="col-span-2">
                <span className="text-obsidian-textMuted">UTC Timestamp:</span>{" "}
                <span className="text-slate-200">{new Date(selectedEntry.timestamp).toISOString()}</span>
              </div>
            </div>

            <div>
              <h4 className="text-xs text-obsidian-textMuted uppercase tracking-wider mb-1">
                Formal Quantitative Justification:
              </h4>
              <div className="p-3 bg-slate-900/80 border border-slate-800 rounded text-xs text-slate-200 leading-relaxed">
                {selectedEntry.reasoning}
              </div>
            </div>

            {selectedEntry.metadata_json && Object.keys(selectedEntry.metadata_json).length > 0 && (
              <div>
                <h4 className="text-xs text-obsidian-textMuted uppercase tracking-wider mb-1">
                  Cryptographic Provenance & Payload Metadata:
                </h4>
                <pre className="p-3 bg-black/60 border border-slate-800 rounded text-[11px] text-cyan-300 overflow-x-auto">
                  {JSON.stringify(selectedEntry.metadata_json, null, 2)}
                </pre>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
