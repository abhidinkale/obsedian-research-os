export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  database_connected: boolean;
  timestamp: string;
  components: Record<string, string>;
}

export interface MarketAdapterInfo {
  market_type: "INDIA" | "US" | "CRYPTO";
  display_name: string;
  base_currency: string;
  is_open: boolean;
  current_session: string;
  trading_hours_description: string;
  features: string[];
  exchange_identifiers: string[];
}

export interface EngineModule {
  id: number;
  name: string;
  category: "Intelligence" | "Execution" | "Core Data" | "Audit";
  description: string;
  status: "INITIALIZED" | "QUEUED_MILESTONE_2";
  iconName: string;
}
