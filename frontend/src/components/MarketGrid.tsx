"use client";

import React from "react";
import { MarketAdapterInfo } from "@/types";
import { Globe, Clock, Coins, CheckCircle2 } from "lucide-react";

interface Props {
  markets: MarketAdapterInfo[];
}

export const MarketGrid: React.FC<Props> = ({ markets }) => {
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-100 font-mono flex items-center space-x-2">
            <Globe className="w-4 h-4 text-blue-400" />
            <span>Market Adapter Layer (Hexagonal Ports)</span>
          </h2>
          <p className="text-xs text-obsidian-textMuted">
            Core agents remain decoupled while individual adapters handle session rules, lot sizes, and tick scales.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {markets.map((m) => (
          <div
            key={m.market_type}
            className="bg-obsidian-card border border-obsidian-surfaceBorder rounded-xl p-5 hover:border-slate-700 transition"
          >
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center space-x-2">
                <span className="text-xs font-mono px-2 py-0.5 rounded bg-blue-500/10 text-blue-400 border border-blue-500/20 font-semibold">
                  {m.market_type}
                </span>
                <span className="text-xs font-mono text-slate-400">
                  {m.base_currency}
                </span>
              </div>
              <span
                className={`text-[11px] font-mono px-2 py-0.5 rounded-full ${
                  m.is_open
                    ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                    : "bg-slate-800 text-slate-400 border border-slate-700"
                }`}
              >
                {m.is_open ? "OPEN" : "CLOSED"}
              </span>
            </div>

            <h3 className="text-sm font-medium text-slate-100 mb-1">
              {m.display_name}
            </h3>

            <div className="text-xs text-obsidian-textMuted space-y-1.5 mt-3 pt-3 border-t border-obsidian-surfaceBorder/60">
              <div className="flex items-center space-x-1.5">
                <Clock className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
                <span className="truncate">{m.trading_hours_description}</span>
              </div>
              <div className="flex items-center space-x-1.5">
                <Coins className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
                <span>Exchanges: {m.exchange_identifiers.join(", ")}</span>
              </div>
            </div>

            <div className="mt-4 flex flex-wrap gap-1.5">
              {m.features.map((feat) => (
                <span
                  key={feat}
                  className="text-[10px] font-mono bg-obsidian-surface px-2 py-0.5 rounded text-slate-300 border border-obsidian-surfaceBorder"
                >
                  {feat}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
