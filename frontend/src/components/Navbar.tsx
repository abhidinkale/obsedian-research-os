"use client";

import React from "react";
import { Terminal, Shield, Activity } from "lucide-react";

interface NavbarProps {
  systemStatus: string;
  dbConnected: boolean;
}

export const Navbar: React.FC<NavbarProps> = ({ systemStatus, dbConnected }) => {
  const isHealthy = systemStatus === "ok" && dbConnected;

  return (
    <header className="border-b border-obsidian-surfaceBorder bg-obsidian-surface/80 backdrop-blur-md sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        <div className="flex items-center space-x-3">
          <div className="w-9 h-9 rounded-lg bg-blue-600/10 border border-blue-500/30 flex items-center justify-center text-blue-400">
            <Terminal className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <span className="font-mono font-bold tracking-wider text-slate-100 text-lg">
                OBSEDIAN
              </span>
              <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-blue-500/10 text-blue-400 border border-blue-500/20">
                OS v0.1
              </span>
            </div>
            <p className="text-xs text-obsidian-textMuted font-mono">
              AI-Native Investment Operating System
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-4">
          <div className="hidden sm:flex items-center space-x-2 px-3 py-1 rounded-full bg-slate-900 border border-slate-800 text-xs font-mono text-slate-300">
            <Shield className="w-3.5 h-3.5 text-amber-400" />
            <span>PAPER TRADING ONLY (ZERO REAL RISK)</span>
          </div>

          <div className="flex items-center space-x-2 px-3 py-1 rounded-full bg-slate-900 border border-slate-800 text-xs font-mono">
            <div
              className={`w-2 h-2 rounded-full ${
                isHealthy
                  ? "bg-emerald-400 animate-pulse"
                  : "bg-amber-400"
              }`}
            />
            <span className={isHealthy ? "text-emerald-400" : "text-amber-400"}>
              {isHealthy ? "ONLINE" : "BOOTING / SIM"}
            </span>
          </div>
        </div>
      </div>
    </header>
  );
};
