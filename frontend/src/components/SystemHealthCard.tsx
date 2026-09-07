"use client";

import React from "react";
import { HealthResponse } from "@/types";
import { Database, Server, Cpu, RefreshCw } from "lucide-react";

interface Props {
  health: HealthResponse | null;
  loading: boolean;
  onRefresh: () => void;
}

export const SystemHealthCard: React.FC<Props> = ({ health, loading, onRefresh }) => {
  const isConnected = health?.database_connected ?? false;

  return (
    <div className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-xl p-6 terminal-glow">
      <div className="flex items-center justify-between pb-4 border-b border-obsidian-surfaceBorder/60">
        <div className="flex items-center space-x-3">
          <div className="p-2 rounded-lg bg-blue-500/10 text-blue-400">
            <Server className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-slate-100 font-mono">
              Backend & Runtime Infrastructure
            </h2>
            <p className="text-xs text-obsidian-textMuted">
              FastAPI Core + PostgreSQL 16
            </p>
          </div>
        </div>
        <button
          onClick={onRefresh}
          disabled={loading}
          className="p-2 text-obsidian-textMuted hover:text-slate-200 transition rounded-lg hover:bg-obsidian-surface"
          title="Refresh Health Probe"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mt-4">
        <div className="p-3.5 rounded-lg bg-obsidian-surface/60 border border-obsidian-surfaceBorder/50">
          <span className="text-[11px] font-mono text-obsidian-textMuted uppercase tracking-wider">
            API Health
          </span>
          <div className="flex items-center space-x-2 mt-1">
            <span
              className={`w-2 h-2 rounded-full ${
                health?.status === "ok" ? "bg-emerald-400" : "bg-amber-400"
              }`}
            />
            <span className="font-mono text-sm font-medium text-slate-200 uppercase">
              {health?.status || "Checking..."}
            </span>
          </div>
        </div>

        <div className="p-3.5 rounded-lg bg-obsidian-surface/60 border border-obsidian-surfaceBorder/50">
          <span className="text-[11px] font-mono text-obsidian-textMuted uppercase tracking-wider">
            PostgreSQL DB
          </span>
          <div className="flex items-center space-x-2 mt-1">
            <Database
              className={`w-4 h-4 ${
                isConnected ? "text-emerald-400" : "text-amber-400"
              }`}
            />
            <span className="font-mono text-sm font-medium text-slate-200">
              {isConnected ? "Connected (AsyncPG)" : "Disconnected / Docker Waiting"}
            </span>
          </div>
        </div>

        <div className="p-3.5 rounded-lg bg-obsidian-surface/60 border border-obsidian-surfaceBorder/50">
          <span className="text-[11px] font-mono text-obsidian-textMuted uppercase tracking-wider">
            Execution Mode
          </span>
          <div className="flex items-center space-x-2 mt-1">
            <Cpu className="w-4 h-4 text-blue-400" />
            <span className="font-mono text-sm font-medium text-slate-200">
              Deterministic Paper Mode
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
