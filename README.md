# OBSEDIAN

> **AI-Native Investment Operating System**  
> Autonomous multi-agent investment research, quantitative modeling, thesis generation, portfolio risk checks, and deterministic paper execution.

---

## 1. System Vision & Architecture

OBSEDIAN is built as an open, modular operating system for investment research and paper trading. It is designed to evaluate both **traditional stock markets (US & India)** and **crypto markets (24/7 liquid assets)** using an ensemble of specialized autonomous agents.

**Key Rule**: This system executes strictly in simulated/paper trading mode. No real capital is ever risked.

### Modular Components (Milestone Roadmap)

```
                                  +-----------------------------+
                                  |   Next.js 14 Web Cockpit    |
                                  |  (System & Portfolio Dash)  |
                                  +--------------+--------------+
                                                 | REST / WebSocket
                                                 v
+----------------------------------------------------------------------------------------------------+
|                                    FastAPI Application Server                                      |
|                                                                                                    |
|  +---------------------------+  +--------------------------------+  +---------------------------+  |
|  |       Core Engines        |  |     Multi-Agent Research       |  |     Execution & Audit     |  |
|  | - Market Data Engine      |  | - Fundamental Research Agent   |  | - Risk Engine             |  |
|  | - News / Event Engine     |  | - Quant Agent                  |  | - Paper Trading Engine    |  |
|  | - Thesis / Memory Engine  |  | - Bull Agent vs. Bear Agent    |  | - Decision Ledger         |  |
|  |                           |  | - Portfolio Manager            |  | - Portfolio Tracker       |  |
|  +-------------+-------------+  +---------------+----------------+  +-------------+-------------+  |
|                |                                |                                 |                |
|                +--------------------------------+---------------------------------+                |
|                                                 | Canonical Domain Models                          |
|                                                 | (Quote, Bar, Order, Position, Signal)            |
|                                                 v                                                  |
|                        +------------------------------------------------+                          |
|                        |      Market Adapter Layer (Ports & Adapters)   |                          |
|                        |  - Abstract Base: BaseMarketAdapter            |                          |
|                        |  - Registry: MarketAdapterRegistry             |                          |
|                        +--------+----------------+---------------+------+                          |
|                                 |                |               |                                 |
|                                 v                v               v                                 |
|                         +---------------+ +--------------+ +-----------+                           |
|                         | Indian Equity | |  US Equity   | |  Crypto   |                           |
|                         | (NSE / BSE)   | | (NYSE/NASDAQ)| | (24/7/365)|                           |
|                         | INR, IST hrs  | | USD, EST hrs | | Fractions |                           |
|                         +---------------+ +--------------+ +-----------+                           |
+-------------------------------------------------+--------------------------------------------------+
                                                  | Async SQLAlchemy 2.0
                                                  v
                                      +-----------------------+
                                      | PostgreSQL 16 Storage |
                                      | (Theses, Ledger, Pos) |
                                      +-----------------------+
```

### The 12 Independent Architectural Engines:

1. **Market Data Engine**: Ingestion, normalization, and caching of quotes, historical bars, and order books.
2. **News/Event Engine**: Real-time regulatory filings (SEC/MCA), earnings transcript parser, and financial news stream.
3. **Fundamental Research Agent**: Balance sheet, P&L, cash flow, unit economics, and management evaluation.
4. **Quant Agent**: Technical indicators, statistical arbitrage signals, factor models, and volatility regimes.
5. **Bull Agent**: Argues the investment upside, secular tailwinds, margin expansion, and optionality.
6. **Bear Agent**: Unpacks downside risks, valuation headwinds, competitive threats, and forensic red flags.
7. **Portfolio Manager**: Synthesizes agent research, sizes allocations, and produces rebalancing decisions.
8. **Risk Engine**: Enforces pre-trade and post-trade guardrails (max drawdown, VAR, position limits, sector caps).
9. **Paper Trading Engine**: Simulated fills, slippage modeling, commission accounting, and paper balance tracking.
10. **Investment Memory / Thesis Engine**: Stores thesis lifecycles, falsification conditions, and historical rationales.
11. **Decision Ledger**: Immutable cryptographic-style log recording every agent debate, risk check, and trade event.
12. **Portfolio Dashboard**: Real-time web visualization for active theses, allocation matrices, and agent deliberations.

---

## 2. Market Adapter Abstraction Layer

A core architectural principle of OBSEDIAN is the **strict separation between the market adapter layer and the core intelligence layer**:

- **Core agents are market-agnostic**: Agents generate signals, compute risk, debate theses, and submit orders using canonical models (`AssetClass`, `Quote`, `Order`, `Position`).
- **Market Adapters** (`BaseMarketAdapter` in `app/adapters/base.py`) translate between canonical concepts and exchange mechanics:
  - **Indian Equities (`app/adapters/india`)**: NSE/BSE rules, INR currency, Indian Standard Time (IST) 09:15 - 15:30 trading sessions, lot sizes, tick sizes (0.05 INR).
  - **US Equities (`app/adapters/us`)**: NYSE/NASDAQ rules, USD currency, US Eastern Time (ET) regular and extended hours, decimal lots.
  - **Crypto (`app/adapters/crypto`)**: Continuous 24/7/365 trading, pairing nomenclature (e.g. BTC/USDT), high decimal precision (up to 8-18 decimals), no market-closing hours.

Adapters are resolved through `MarketAdapterRegistry`, allowing new markets (e.g. commodities, European equities) to be plugged in without modifying research agents.

---

## 3. Tech Stack

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy 2.0 (asyncio), Pydantic v2, Alembic
- **Database**: PostgreSQL 16 (Relational schemas for Portfolios, Positions, Theses, and Decision Ledgers)
- **Frontend**: Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS, Lucide Icons
- **Infrastructure**: Docker & Docker Compose

---

## 4. Quickstart Guide

### Prerequisites
- Docker and Docker Compose (recommended) OR
- Python 3.10+ and Node.js 18+

### Running with Docker Compose (Fastest)

```bash
# 1. Clone & enter repository
git clone <repo-url>
cd OBSEDIAN

# 2. Setup environment variables
cp .env.example .env

# 3. Build & start all services (Postgres, FastAPI Backend, Next.js Frontend)
docker compose up --build
```

- **Frontend Cockpit**: [http://localhost:3000](http://localhost:3000)
- **Backend API**: [http://localhost:8000](http://localhost:8000)
- **Swagger / OpenAPI Documentation**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Health Check**: [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health)
- **Markets Discovery**: [http://localhost:8000/api/v1/markets](http://localhost:8000/api/v1/markets)

### Running Locally (Without Docker)

```bash
# Backend Setup
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]

# Start backend server
uvicorn app.main:app --reload --port 8000

# Run automated tests
pytest tests/ -v

# Frontend Setup (in a separate terminal)
cd ../frontend
npm install
npm run dev
```

---

## 5. Automated Tests

Run backend tests using pytest:

```bash
cd backend
pytest tests/ -v
```

Test suite covers:
- Configuration and environment settings validation
- API health check and database connectivity verification
- Market adapter contract compliance (Indian Equities, US Equities, Crypto)
- High-Frequency Market Making, Avellaneda-Stoikov Inventory Skewing & Jane Street Basket Arbitrage (Milestone 8)

---

## 6. High-Frequency Market Making & Basket Arbitrage (Milestone 8)

Inspired by Jane Street's Electronic Trading Challenge (ETC) and autonomous multi-agent quantitative workflows, OBSEDIAN includes a dedicated HFT and arbitrage module:

- **Avellaneda-Stoikov Quoting**: Computes reservation prices $r(s, q) = s - q \cdot \gamma \cdot \sigma^2$ with inventory skewing to prevent toxic position accumulation.
- **Jane Street Basket / ETF Arbitrage**: Evaluates synthetic NAVs against market prices, accounts for taker fees and slippage, and executes multi-leg arbitrage.
- **24/7 Agentic Guardian**: Monitors adverse selection rates and directional order flow cascades to trigger dynamic circuit breakers.
- **ETC Matching Sandbox**: Complete simulated exchange environment for backtesting and benchmarking HFT algorithms.

To run the interactive demonstration:
```bash
cd backend
python3 scripts/run_m8_jane_street_hft_demo.py
```
