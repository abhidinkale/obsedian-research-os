"use client";

import React, { useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { SystemHealthCard } from "@/components/SystemHealthCard";
import { MarketGrid } from "@/components/MarketGrid";
import { ArchitectureMap } from "@/components/ArchitectureMap";
import { fetchSystemHealth, fetchMarketAdapters } from "@/lib/api";
import { HealthResponse, MarketAdapterInfo } from "@/types";

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [markets, setMarkets] = useState<MarketAdapterInfo[]>([]);
  const [loading, setLoading] = useState<boolean>(true);

  const loadData = async () => {
    setLoading(true);
    const [hData, mData] = await Promise.all([
      fetchSystemHealth(),
      fetchMarketAdapters(),
    ]);
    setHealth(hData);
    setMarkets(mData);
    setLoading(false);
  };

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 15000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar
        systemStatus={health?.status || "initializing"}
        dbConnected={health?.database_connected || false}
      />

      <main className="flex-1 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8 w-full">
        {/* System Overview & Health */}
        <SystemHealthCard
          health={health}
          loading={loading}
          onRefresh={loadData}
        />

        {/* Market Adapter Abstraction Layer */}
        <MarketGrid markets={markets} />

        {/* 12 Engine Architecture Matrix */}
        <ArchitectureMap />
      </main>

      <footer className="border-t border-obsidian-surfaceBorder bg-obsidian-surface/40 py-4 mt-12">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between text-xs font-mono text-obsidian-textMuted">
          <div>
            OBSEDIAN // AI-Native Investment Operating System (Milestone 1 Foundation)
          </div>
          <div className="mt-2 sm:mt-0">
            PostgreSQL 16 · FastAPI · Next.js 14 · Docker Ready
          </div>
        </div>
      </footer>
    </div>
  );
}
