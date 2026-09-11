from __future__ import annotations
import asyncio
import time
import uuid
import logging
from decimal import Decimal
from datetime import datetime, timezone
from typing import List, Optional, Dict, Tuple, Any
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.schemas.market import MarketType
from app.schemas.market_data import Timeframe
from app.schemas.surveillance import (
    SurveillanceAlert,
    SurveillanceCycleResult,
    SurveillanceStatusRead,
    AlertSeverity,
    AlertCategory,
)
from app.models.ledger import DecisionLedgerEntry
from app.models.portfolio import PaperPortfolio
from app.engines.market_data.engine import MarketDataEngine
from app.engines.quant.engine import quant_engine
from app.engines.research.evidence_service import evidence_service
from app.engines.research.quant_bridge import signal_batch_to_evidence_list
from app.engines.surveillance.watchdog import FalsificationWatchdog, falsification_watchdog
from app.engines.agents.debate.service import debate_service
from app.engines.portfolio.construction import portfolio_construction_engine
from app.engines.portfolio.execution import paper_trading_execution_engine
from app.engines.portfolio.service import portfolio_service

logger = logging.getLogger("obsedian.surveillance")


class SurveillanceOrchestrator:
    """
    Autonomous 24/7 Surveillance and Orchestration Engine.
    Executes the continuous 6-step investment intelligence & execution loop.
    """

    def __init__(
        self,
        market_data_engine: Optional[MarketDataEngine] = None,
        watchdog: Optional[FalsificationWatchdog] = None,
        default_universe: Optional[List[str]] = None,
    ):
        self.market_data_engine = market_data_engine or MarketDataEngine()
        self.watchdog = watchdog or falsification_watchdog
        self.tracked_universe: List[str] = default_universe or ["BTC/USDT", "ETH/USDT"]

        self.is_running: bool = False
        self.interval_seconds: int = 60
        self.total_cycles_completed: int = 0
        self.last_cycle_timestamp: Optional[datetime] = None
        self.last_cycle_duration_ms: Optional[float] = None
        self.last_cycle_status: str = "IDLE"
        self.recent_alerts: List[SurveillanceAlert] = []

        self._worker_task: Optional[asyncio.Task] = None
        self._session_factory: Optional[async_sessionmaker[AsyncSession]] = None

    def configure_session_factory(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = factory

    async def run_cycle(
        self,
        db: AsyncSession,
        universe: Optional[List[str]] = None,
        market_prices: Optional[Dict[str, Decimal]] = None,
    ) -> SurveillanceCycleResult:
        """
        Executes a single end-to-end surveillance cycle across the universe.
        """
        t_start = time.perf_counter()
        cycle_id = uuid.uuid4()
        started_at = datetime.now(timezone.utc)
        target_universe = universe or self.tracked_universe
        alerts: List[SurveillanceAlert] = []

        bars_ingested = 0
        evidence_created = 0
        theses_evaluated = 0
        theses_invalidated = 0
        debates_run = 0
        trades_executed = 0

        prices: Dict[str, Decimal] = dict(market_prices or {})

        logger.info(f"[SURVEILLANCE] Starting cycle {cycle_id} for universe {target_universe}")

        # ----------------------------------------------------------------------
        # STEP 1 & 2: Market Data Sync & Quant Evidence Ingestion
        # ----------------------------------------------------------------------
        for symbol in target_universe:
            try:
                # 1. Fetch live daily bars with timeout guard
                bars = await asyncio.wait_for(
                    self.market_data_engine.get_historical_bars(
                        symbol=symbol,
                        market_type=MarketType.CRYPTO,
                        timeframe=Timeframe.D1,
                        limit=60,
                    ),
                    timeout=2.5,
                )
                bars_ingested += len(bars)

                # Fetch or resolve latest quote
                if symbol not in prices:
                    quote = await asyncio.wait_for(
                        self.market_data_engine.get_latest_quote(symbol, MarketType.CRYPTO),
                        timeout=2.0,
                    )
                    prices[symbol] = quote.last_price

                # 2. Compute Quant Signals & Ingest Evidence
                batch = quant_engine.compute_signals(symbol=symbol, bars=bars)
                ev_items = signal_batch_to_evidence_list(
                    batch=batch,
                    market_type=MarketType.CRYPTO,
                    include_composite=True,
                    ingestion_time=started_at,
                )
                _, created_cnt, _ = await evidence_service.store_evidence_batch(db, ev_items)
                evidence_created += created_cnt

            except Exception as e:
                logger.warning(f"[SURVEILLANCE] Data refresh failed for {symbol}: {e}")
                alerts.append(
                    SurveillanceAlert(
                        severity=AlertSeverity.WARNING,
                        category=AlertCategory.MARKET_DATA,
                        symbol=symbol,
                        message=f"Market data/evidence refresh failed for {symbol}: {str(e)}",
                        timestamp=datetime.now(timezone.utc),
                    )
                )

        # ----------------------------------------------------------------------
        # STEP 3: Automated Falsification Watchdog
        # ----------------------------------------------------------------------
        try:
            inv_theses, f_alerts = await self.watchdog.evaluate_active_theses(db, current_prices=prices)
            theses_invalidated += len(inv_theses)
            alerts.extend(f_alerts)
        except Exception as e:
            logger.error(f"[SURVEILLANCE] Falsification watchdog error: {e}")
            alerts.append(
                SurveillanceAlert(
                    severity=AlertSeverity.CRITICAL,
                    category=AlertCategory.FALSIFICATION,
                    message=f"Watchdog scan failed: {str(e)}",
                    timestamp=datetime.now(timezone.utc),
                )
            )

        # ----------------------------------------------------------------------
        # STEP 4: Multi-Agent Debate Surveillance & Triggering
        # ----------------------------------------------------------------------
        try:
            # Check for active candidate theses that have not had a debate yet
            from app.models.thesis import InvestmentThesis
            from sqlalchemy import select
            stmt = select(InvestmentThesis).where(InvestmentThesis.status == "ACTIVE")
            active_theses = list((await db.execute(stmt)).scalars().all())
            theses_evaluated += len(active_theses)

            for t in active_theses:
                latest_deb = await debate_service.get_latest_debate_for_thesis(db, t.id)
                if not latest_deb:
                    # Run initial M5 debate
                    try:
                        await debate_service.start_debate(db, t.id, model_provider="MOCK")
                        debates_run += 1
                        alerts.append(
                            SurveillanceAlert(
                                severity=AlertSeverity.INFO,
                                category=AlertCategory.DEBATE,
                                symbol=t.symbol,
                                message=f"Autonomous M5 debate concluded for '{t.title}'",
                                timestamp=datetime.now(timezone.utc),
                                details={"thesis_id": str(t.id)},
                            )
                        )
                    except Exception as deb_err:
                        logger.warning(f"[SURVEILLANCE] Debate failed for thesis {t.id}: {deb_err}")
        except Exception as e:
            logger.error(f"[SURVEILLANCE] Debate surveillance error: {e}")

        # ----------------------------------------------------------------------
        # STEP 5: Risk Engine & Autonomous Paper Rebalancing
        # ----------------------------------------------------------------------
        try:
            portfolios = await portfolio_service.list_portfolios(db)
            for port in portfolios:
                if not port.is_active:
                    continue

                plan = await portfolio_construction_engine.generate_target_plan(
                    db=db,
                    portfolio_id=port.id,
                    market_prices=prices,
                )

                if plan.rebalance_orders:
                    trades = await paper_trading_execution_engine.execute_order_plan(
                        db=db,
                        portfolio_id=port.id,
                        orders=plan.rebalance_orders,
                        execution_prices=prices,
                    )
                    trades_executed += len(trades)

                    for tr in trades:
                        # Log to decision ledger
                        ledger_tr = DecisionLedgerEntry(
                            id=uuid.uuid4(),
                            action=f"REBALANCE_{tr.side.value}",
                            actor="SURVEILLANCE_ORCHESTRATOR",
                            market_type=tr.market_type.value,
                            symbol=tr.symbol,
                            status="EXECUTED",
                            reasoning=f"Autonomous rebalance order fill: {tr.quantity:.6f} {tr.symbol} @ ${tr.price:,.2f}",
                            metadata_payload={
                                "portfolio_id": str(port.id),
                                "trade_id": str(tr.id),
                                "total_cost": float(tr.total_cost),
                                "fee": float(tr.fee),
                            },
                        )
                        db.add(ledger_tr)

                    alerts.append(
                        SurveillanceAlert(
                            severity=AlertSeverity.INFO,
                            category=AlertCategory.REBALANCE,
                            message=f"Executed {len(trades)} autonomous rebalance trades for portfolio '{port.name}'",
                            timestamp=datetime.now(timezone.utc),
                            details={"portfolio_id": str(port.id), "orders_count": len(trades)},
                        )
                    )
            await db.commit()
        except Exception as e:
            logger.error(f"[SURVEILLANCE] Autonomous rebalance error: {e}")
            alerts.append(
                SurveillanceAlert(
                    severity=AlertSeverity.CRITICAL,
                    category=AlertCategory.REBALANCE,
                    message=f"Portfolio rebalance error: {str(e)}",
                    timestamp=datetime.now(timezone.utc),
                )
            )

        # ----------------------------------------------------------------------
        # STEP 6: Metrics & Health Recording
        # ----------------------------------------------------------------------
        t_end = time.perf_counter()
        elapsed_ms = round((t_end - t_start) * 1000.0, 2)
        completed_at = datetime.now(timezone.utc)

        # Update engine stats
        self.total_cycles_completed += 1
        self.last_cycle_timestamp = completed_at
        self.last_cycle_duration_ms = elapsed_ms
        self.last_cycle_status = "SUCCESS" if not any(a.severity == AlertSeverity.CRITICAL for a in alerts) else "DEGRADED"

        # Record recent alerts (keep last 50)
        self.recent_alerts = (alerts + self.recent_alerts)[:50]

        result = SurveillanceCycleResult(
            cycle_id=cycle_id,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=elapsed_ms,
            universe=target_universe,
            bars_ingested=bars_ingested,
            evidence_created=evidence_created,
            theses_evaluated=theses_evaluated,
            theses_invalidated=theses_invalidated,
            debates_run=debates_run,
            trades_executed=trades_executed,
            alerts=alerts,
        )

        logger.info(
            f"[SURVEILLANCE] Cycle {cycle_id} finished in {elapsed_ms}ms "
            f"(bars: {bars_ingested}, ev: {evidence_created}, inv: {theses_invalidated}, trades: {trades_executed})"
        )

        return result

    # --------------------------------------------------------------------------
    # Background Worker Loop Controls
    # --------------------------------------------------------------------------

    def start_loop(self, interval_seconds: int = 60, universe: Optional[List[str]] = None) -> None:
        """Starts the autonomous surveillance background worker loop."""
        if self.is_running:
            return

        self.interval_seconds = interval_seconds
        if universe:
            self.tracked_universe = universe

        self.is_running = True
        try:
            loop = asyncio.get_running_loop()
            self._worker_task = loop.create_task(self._run_loop_worker())
        except RuntimeError:
            self._worker_task = None
        logger.info(f"[SURVEILLANCE] Background loop started with {self.interval_seconds}s interval")

    def stop_loop(self) -> None:
        """Gracefully stops the autonomous surveillance background worker."""
        if not self.is_running:
            return

        self.is_running = False
        if self._worker_task:
            self._worker_task.cancel()
            self._worker_task = None
        logger.info("[SURVEILLANCE] Background loop stopped")

    async def _run_loop_worker(self) -> None:
        """Continuous background worker routine."""
        while self.is_running:
            try:
                if self._session_factory:
                    async with self._session_factory() as session:
                        await self.run_cycle(db=session)
                await asyncio.sleep(self.interval_seconds)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[SURVEILLANCE] Background worker cycle error: {e}", exc_info=True)
                await asyncio.sleep(min(10, self.interval_seconds))

    def get_status(self) -> SurveillanceStatusRead:
        """Returns the current status and metrics of the surveillance engine."""
        return SurveillanceStatusRead(
            is_running=self.is_running,
            interval_seconds=self.interval_seconds,
            total_cycles_completed=self.total_cycles_completed,
            last_cycle_timestamp=self.last_cycle_timestamp,
            last_cycle_duration_ms=self.last_cycle_duration_ms,
            last_cycle_status=self.last_cycle_status,
            tracked_universe=self.tracked_universe,
            recent_alerts=self.recent_alerts[:10],
        )


surveillance_orchestrator = SurveillanceOrchestrator()
