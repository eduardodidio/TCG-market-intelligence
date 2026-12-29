from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal

import structlog
from sqlalchemy import case, create_engine, event, func, inspect, or_, select, text, update
from sqlalchemy.orm import Session

from src.database.compat import dialect_insert, is_sqlite
from src.database.models import (
    AlertNotificationRow,  # noqa: F401 (needed for create_all)
    AuditLogRow,
    Base,
    CardLegalityRow,
    CardRow,
    CollectionErrorRow,
    CreditBalanceRow,
    CreditTransactionRow,
    DeckCardRow,
    DeckRow,
    ErrorLogRow,
    EvaluationEntryRow,
    ExchangeRateRow,
    GameBugReportRow,  # noqa: F401 (needed for create_all)
    GameResultRow,
    LegalityHistoryRow,
    LigaCardUrlRow,  # noqa: F401 (needed for create_all, table kept for data compat)
    NewsItemRow,  # noqa: F401 (needed for create_all)
    PortfolioSnapshotRow,
    PriceAlertRow,  # noqa: F401 (needed for create_all)
    PriceObservationRow,
    PriceUpdateRequestRow,
    ScanRunRow,
    ScheduledScanRow,
    SharedCollectionRow,
    SourceCardRow,
    TradeAgreementRow,
    TradeInterestRow,
    UserCollectionRow,
    UserNewsReadRow,  # noqa: F401 (needed for create_all)
    UserRow,
    WishlistRow,  # noqa: F401 (needed for create_all)
)
from src.database.trending_queries import load_market_trending_prices
from src.domain.models import (
    CardLegality,
    CollectionError,
    ExchangeRate,
    HistoricalPrice,
    LegalityChange,
    ScanFilter,
    SourceCard,
)

logger = structlog.get_logger()


class Repository:
    def __init__(self, db_url: str = "sqlite:///tcg_market.db"):
        kwargs: dict = {"echo": False}
        if not db_url.startswith("sqlite"):
            kwargs.update(
                {
                    "pool_size": 5,
                    "max_overflow": 10,
                    "pool_pre_ping": True,
                    "pool_recycle": 240,  # recycle connections before Neon 5min idle timeout
                    "connect_args": {"connect_timeout": 10},
                }
            )
        self.engine = create_engine(db_url, **kwargs)
        self._setup_sqlite_pragmas()
        Base.metadata.create_all(self.engine)
        with self.engine.begin() as conn:
            self._ensure_columns(conn)
        self._ensure_fk_constraints()

    def _setup_sqlite_pragmas(self) -> None:
        """Enable PRAGMA foreign_keys=ON for every SQLite connection."""
        if is_sqlite(self.engine):

            @event.listens_for(self.engine, "connect")
            def _set_sqlite_pragma(dbapi_connection, connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

    def _ensure_columns(self, conn) -> None:
        """Add missing columns to existing tables (SQLite migration).

        Receives an active connection (from engine.begin()) so all ALTERs
        run inside a single transaction.
        """
        insp = inspect(conn)
        if "users" in insp.get_table_names():
            columns = {col["name"] for col in insp.get_columns("users")}
            if "preferred_language" not in columns:
                conn.execute(
                    text("ALTER TABLE users ADD COLUMN preferred_language VARCHAR(10) DEFAULT 'en'")
                )
            if "is_admin" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN is_admin INTEGER DEFAULT 0"))
            if "password_expires_at" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN password_expires_at DATETIME"))
            if "role" not in columns:
                conn.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(20) DEFAULT 'admin'"))
        if "user_collection" in insp.get_table_names():
            columns = {col["name"] for col in insp.get_columns("user_collection")}
            if "set_name_pt" not in columns:
                conn.execute(
                    text("ALTER TABLE user_collection ADD COLUMN set_name_pt VARCHAR(200)")
                )
            if "notes" not in columns:
                conn.execute(text("ALTER TABLE user_collection ADD COLUMN notes VARCHAR(500)"))
            if "acquisition_price" not in columns:
                conn.execute(
                    text("ALTER TABLE user_collection ADD COLUMN acquisition_price NUMERIC(12,2)")
                )
            if "acquired_at" not in columns:
                conn.execute(text("ALTER TABLE user_collection ADD COLUMN acquired_at DATE"))
        if "cards" in insp.get_table_names():
            columns = {col["name"] for col in insp.get_columns("cards")}
            new_card_columns = {
                "rarity": "VARCHAR(5)",
                "color_identity": "VARCHAR(20)",
                "mana_cost": "VARCHAR(50)",
                "type_line": "VARCHAR(200)",
                "image_uri": "VARCHAR(500)",
                "oracle_text": "TEXT",
            }
            for col_name, col_type in new_card_columns.items():
                if col_name not in columns:
                    conn.execute(text(f"ALTER TABLE cards ADD COLUMN {col_name} {col_type}"))
            # Ensure indexes exist for new filter columns
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_card_rarity ON cards (rarity)"))
            conn.execute(
                text("CREATE INDEX IF NOT EXISTS ix_card_color_identity ON cards (color_identity)")
            )
        if "credit_balances" in insp.get_table_names():
            columns = {col["name"] for col in insp.get_columns("credit_balances")}
            if "last_monthly_grant_at" not in columns:
                conn.execute(
                    text("ALTER TABLE credit_balances ADD COLUMN last_monthly_grant_at DATETIME")
                )

    def _ensure_fk_constraints(self) -> None:
        """Add FK constraints to existing tables that lack them.

        SQLite does not support ALTER TABLE ADD CONSTRAINT. This method
        detects tables missing FK constraints and rebuilds them using the
        rename-create-copy-drop pattern. Idempotent -- skips tables that
        already have the expected FKs.
        """
        if not is_sqlite(self.engine):
            return

        insp = inspect(self.engine)
        table_names = set(insp.get_table_names())

        # Map: table_name -> set of columns that should have FKs
        expected_fks: dict[str, set[str]] = {
            "source_cards": {"card_id"},
            "user_collection": {"card_id"},
            "deck_cards": {"deck_id", "card_id"},
            "card_legalities": {"card_id"},
            "legality_history": {"card_id"},
            "evaluation_entries": {"card_id"},
            "credit_balances": {"user_id"},
            "credit_transactions": {"user_id"},
            "shared_collections": {"user_id"},
            "trade_interests": {"buyer_user_id", "seller_user_id", "collection_entry_id"},
            "trade_agreements": {"trade_interest_id"},
        }

        for table_name, expected_cols in expected_fks.items():
            if table_name not in table_names:
                continue

            # Check existing FK constraints via PRAGMA
            with self.engine.connect() as conn:
                fk_rows = conn.execute(text(f"PRAGMA foreign_key_list({table_name})")).fetchall()
                existing_fk_cols = {row[3] for row in fk_rows}  # column 3 = 'from'

            if expected_cols.issubset(existing_fk_cols):
                continue  # All FKs already present

            # Need to rebuild this table. Temporarily disable FK enforcement
            # so the rename/drop steps do not trigger constraint checks.
            with self.engine.connect() as conn:
                conn.execute(text("PRAGMA foreign_keys=OFF"))
                # Rename old table
                conn.execute(text(f"ALTER TABLE {table_name} RENAME TO _{table_name}_old"))
                conn.commit()

            # Create new table with FK constraints, copy data, drop old
            with self.engine.connect() as conn:
                conn.execute(text("PRAGMA foreign_keys=OFF"))
                model_table = Base.metadata.tables[table_name]
                model_table.create(conn)

                # Copy data from old to new
                columns = [col["name"] for col in insp.get_columns(f"_{table_name}_old")]
                new_columns = {c.name for c in model_table.columns}
                copy_cols = [c for c in columns if c in new_columns]
                cols_str = ", ".join(copy_cols)
                insert_sql = (
                    f"INSERT INTO {table_name} ({cols_str}) "
                    f"SELECT {cols_str} FROM _{table_name}_old"
                )
                conn.execute(text(insert_sql))

                # Drop old table
                conn.execute(text(f"DROP TABLE _{table_name}_old"))
                conn.commit()

            # Refresh inspector cache
            insp = inspect(self.engine)

    @contextmanager
    def transaction(self):
        """Yield a session that commits on success, rolls back on failure.

        Use this to wrap multiple repo operations in a single atomic
        transaction. The session is committed automatically if no
        exception occurs; rolled back otherwise.

        Usage::

            with repo.transaction() as session:
                card_id = repo.upsert_card(detailed, session=session)
                repo.upsert_source_card(detailed, card_id=card_id, session=session)
                repo.insert_price_observations(history, session=session)
        """
        with Session(self.engine) as session:
            try:
                yield session
                session.commit()
            except Exception:
                session.rollback()
                raise

    def upsert_source_card(
        self,
        card: SourceCard,
        card_id: int | None = None,
        *,
        session: Session | None = None,
    ) -> int:
        """Insert or update a source card. Returns the source_card id.

        If *session* is provided, uses it without committing (caller
        manages the transaction). Otherwise creates its own session.
        """

        def _do(s: Session) -> int:
            existing = s.execute(
                select(SourceCardRow).where(
                    SourceCardRow.source == card.source,
                    SourceCardRow.external_id == card.external_id,
                )
            ).scalar_one_or_none()

            if existing:
                if card.sku:
                    existing.sku = card.sku
                if card.url:
                    existing.url = card.url
                if card_id is not None:
                    existing.card_id = card_id
                if card.identity:
                    existing.name_en = card.identity.name_en
                    existing.name_pt = card.identity.name_pt
                    existing.set_code = card.identity.set_code
                    existing.collector_number = card.identity.collector_number
                s.flush()
                return existing.id

            row = SourceCardRow(
                source=card.source,
                external_id=card.external_id,
                card_id=card_id,
                sku=card.sku,
                url=card.url,
                name_en=card.identity.name_en if card.identity else None,
                name_pt=card.identity.name_pt if card.identity else None,
                set_code=card.identity.set_code if card.identity else None,
                collector_number=(card.identity.collector_number if card.identity else None),
            )
            s.add(row)
            s.flush()
            return row.id

        if session is not None:
            return _do(session)
        with Session(self.engine) as own_session:
            result = _do(own_session)
            own_session.commit()
            return result

    def create_canonical_card(
        self,
        game: str,
        name_en: str,
        name_pt: str | None,
        set_code: str,
        collector_number: str,
    ) -> int:
        """Create or find a canonical card row from basic fields. Returns card id."""
        with Session(self.engine) as session:
            existing = session.execute(
                select(CardRow).where(
                    CardRow.game == game,
                    CardRow.set_code == set_code,
                    CardRow.collector_number == collector_number,
                )
            ).scalar_one_or_none()

            if existing:
                if name_en and not existing.name_en:
                    existing.name_en = name_en
                if name_pt and not existing.name_pt:
                    existing.name_pt = name_pt
                session.commit()
                return existing.id

            row = CardRow(
                game=game,
                name_en=name_en,
                name_pt=name_pt,
                set_code=set_code,
                collector_number=collector_number,
            )
            session.add(row)
            session.commit()
            return row.id

    def upsert_card(self, card: SourceCard, *, session: Session | None = None) -> int | None:
        """Insert or update a canonical card row. Returns card id.

        If *session* is provided, uses it without committing.
        """
        if not card.identity or not card.identity.set_code or not card.identity.collector_number:
            return None

        def _do(s: Session) -> int:
            existing = s.execute(
                select(CardRow).where(
                    CardRow.game == card.identity.game,
                    CardRow.set_code == card.identity.set_code,
                    CardRow.collector_number == card.identity.collector_number,
                )
            ).scalar_one_or_none()

            if existing:
                if card.identity.name_en:
                    existing.name_en = card.identity.name_en
                if card.identity.name_pt:
                    existing.name_pt = card.identity.name_pt
                s.flush()
                return existing.id

            row = CardRow(
                game=card.identity.game,
                name_en=card.identity.name_en,
                name_pt=card.identity.name_pt,
                set_code=card.identity.set_code,
                collector_number=card.identity.collector_number,
            )
            s.add(row)
            s.flush()
            return row.id

        if session is not None:
            return _do(session)
        with Session(self.engine) as own_session:
            result = _do(own_session)
            own_session.commit()
            return result

    def insert_price_observations(
        self,
        prices: list[HistoricalPrice],
        *,
        session: Session | None = None,
    ) -> int:
        """Insert price observations, skipping duplicates. Returns count inserted.

        If *session* is provided, uses it without committing.
        """
        if not prices:
            return 0

        # Filter out records with invalid median_price (zero or negative)
        valid_prices: list[HistoricalPrice] = []
        for p in prices:
            if p.median_price is not None and p.median_price <= 0:
                logger.warning(
                    "skipping_invalid_price",
                    external_id=p.external_id,
                    median_price=float(p.median_price),
                )
                continue
            valid_prices.append(p)

        if not valid_prices:
            return 0

        def _do(s: Session) -> int:
            count = 0
            for batch_start in range(0, len(valid_prices), 500):
                batch = valid_prices[batch_start : batch_start + 500]
                for p in batch:
                    stmt = (
                        dialect_insert(self.engine, PriceObservationRow)
                        .values(
                            source=p.source,
                            external_id=p.external_id,
                            observed_at=p.observed_at,
                            median_price=p.median_price,
                            tcg_price=p.tcg_price,
                            last_sold_price=p.last_sold_price,
                            quantity_available=p.quantity_available,
                            last_sold_meta=p.last_sold_meta,
                            currency=p.currency,
                        )
                        .on_conflict_do_nothing(
                            index_elements=["source", "external_id", "observed_at"]
                        )
                    )
                    result = s.execute(stmt)
                    count += result.rowcount
            return count

        if session is not None:
            return _do(session)
        with Session(self.engine) as own_session:
            result = _do(own_session)
            own_session.commit()
            return result

    def upsert_manual_price(self, card_id: int, price_brl: Decimal, observed_date: date) -> int:
        """Insert or update a manual price observation for a card.

        Uses INSERT OR REPLACE semantics on (source, external_id, observed_at)
        so that setting price twice on the same day updates the existing row.
        external_id uses card_id to align with get_latest_prices_batch queries.
        Returns the PriceObservationRow id.
        """
        external_id = f"manual_{card_id}"
        with Session(self.engine) as session:
            stmt = (
                dialect_insert(self.engine, PriceObservationRow)
                .values(
                    source="manual",
                    external_id=external_id,
                    observed_at=observed_date,
                    median_price=price_brl,
                    currency="BRL",
                )
                .on_conflict_do_update(
                    index_elements=["source", "external_id", "observed_at"],
                    set_={"median_price": price_brl},
                )
            )
            session.execute(stmt)
            session.commit()

            # Fetch the row id
            row = session.execute(
                select(PriceObservationRow).where(
                    PriceObservationRow.source == "manual",
                    PriceObservationRow.external_id == external_id,
                    PriceObservationRow.observed_at == observed_date,
                )
            ).scalar_one()
            return row.id

    def insert_error(self, error: CollectionError) -> None:
        with Session(self.engine) as session:
            row = CollectionErrorRow(
                source=error.source,
                external_id=error.external_id,
                url=error.url,
                error_type=error.error_type,
                error_message=error.error_message,
                http_status=error.http_status,
                attempt=error.attempt,
                timestamp=error.timestamp,
            )
            session.add(row)
            session.commit()

    def get_unresolved_errors(self, source: str | None = None) -> list[CollectionErrorRow]:
        with Session(self.engine) as session:
            stmt = select(CollectionErrorRow).where(CollectionErrorRow.resolved == 0)
            if source:
                stmt = stmt.where(CollectionErrorRow.source == source)
            return list(session.execute(stmt).scalars().all())

    def mark_errors_resolved(
        self,
        source: str,
        external_id: str,
        *,
        session: Session | None = None,
    ) -> None:
        """Mark collection errors as resolved.

        If *session* is provided, uses it without committing.
        """

        def _do(s: Session) -> None:
            rows = (
                s.execute(
                    select(CollectionErrorRow).where(
                        CollectionErrorRow.source == source,
                        CollectionErrorRow.external_id == external_id,
                        CollectionErrorRow.resolved == 0,
                    )
                )
                .scalars()
                .all()
            )
            for r in rows:
                r.resolved = 1

        if session is not None:
            _do(session)
            return
        with Session(self.engine) as own_session:
            _do(own_session)
            own_session.commit()

    def link_orphan_source_cards(self) -> int:
        """Link source_cards with card_id=NULL to their canonical card.

        Uses a single correlated UPDATE instead of N+1 individual queries.
        Matches on (game='magic', set_code, collector_number). Returns count linked.
        """
        with Session(self.engine) as session:
            # Correlated subquery to find the matching card_id
            card_id_subquery = (
                select(CardRow.id)
                .where(
                    CardRow.game == "magic",
                    CardRow.set_code == SourceCardRow.set_code,
                    CardRow.collector_number == SourceCardRow.collector_number,
                )
                .correlate(SourceCardRow)
                .scalar_subquery()
            )

            # Existence check to only update rows that have a match
            match_exists = (
                select(CardRow.id)
                .where(
                    CardRow.game == "magic",
                    CardRow.set_code == SourceCardRow.set_code,
                    CardRow.collector_number == SourceCardRow.collector_number,
                )
                .correlate(SourceCardRow)
                .exists()
            )

            stmt = (
                update(SourceCardRow)
                .where(
                    SourceCardRow.card_id.is_(None),
                    SourceCardRow.set_code.is_not(None),
                    SourceCardRow.collector_number.is_not(None),
                    match_exists,
                )
                .values(card_id=card_id_subquery)
            )
            result = session.execute(stmt)
            linked = result.rowcount
            session.commit()
        return linked

    def get_all_source_cards(self, source: str) -> list[SourceCardRow]:
        with Session(self.engine) as session:
            return list(
                session.execute(select(SourceCardRow).where(SourceCardRow.source == source))
                .scalars()
                .all()
            )

    def get_price_series(
        self, source: str | list[str], external_id: str, days: int | None = None
    ) -> list[HistoricalPrice]:
        """Return price observations ordered by date ASC.

        ``source`` may be a single string or a list of strings.
        If days is set, filter to last N days from today.
        """
        with Session(self.engine) as session:
            if isinstance(source, list):
                source_filter = PriceObservationRow.source.in_(source)
            else:
                source_filter = PriceObservationRow.source == source
            stmt = (
                select(PriceObservationRow)
                .where(
                    source_filter,
                    PriceObservationRow.external_id == external_id,
                )
                .order_by(PriceObservationRow.observed_at.asc())
            )
            if days is not None:
                cutoff = date.today() - timedelta(days=days)
                stmt = stmt.where(PriceObservationRow.observed_at >= cutoff)
            rows = session.execute(stmt).scalars().all()
            return [
                HistoricalPrice(
                    source=r.source,
                    external_id=r.external_id,
                    observed_at=r.observed_at,
                    median_price=r.median_price,
                    tcg_price=r.tcg_price,
                    last_sold_price=r.last_sold_price,
                    quantity_available=r.quantity_available,
                    last_sold_meta=r.last_sold_meta,
                    currency=r.currency,
                )
                for r in rows
            ]

    def get_cards_with_observations(self, source: str) -> list[tuple[str, int]]:
        """Return (external_id, observation_count) for cards with data."""
        with Session(self.engine) as session:
            stmt = (
                select(
                    PriceObservationRow.external_id,
                    func.count(PriceObservationRow.id).label("obs_count"),
                )
                .where(PriceObservationRow.source == source)
                .group_by(PriceObservationRow.external_id)
                .order_by(PriceObservationRow.external_id)
            )
            results = session.execute(stmt).all()
            return [(row[0], row[1]) for row in results]

    def get_observation_count(self, source: str | None = None) -> int:
        with Session(self.engine) as session:
            stmt = select(func.count()).select_from(PriceObservationRow)
            if source:
                stmt = stmt.where(PriceObservationRow.source == source)
            return session.execute(stmt).scalar() or 0

    def list_cards(
        self,
        game: str | None = None,
        set_code: str | None = None,
        name_search: str | None = None,
        after_id: int | None = None,
        limit: int = 50,
        sort_by: str = "name",
        sort_dir: str = "asc",
    ) -> list[CardRow]:
        """List cards with optional filters, sorting, and cursor pagination."""
        from sqlalchemy import String as SAString
        from sqlalchemy import cast as sa_cast

        with Session(self.engine) as session:
            stmt = select(CardRow)
            if game:
                stmt = stmt.where(CardRow.game == game)
            if set_code:
                stmt = stmt.where(CardRow.set_code == set_code)
            if name_search:
                stmt = stmt.where(CardRow.name_en.ilike(f"%{name_search}%"))
            if after_id:
                stmt = stmt.where(CardRow.id > after_id)

            if sort_by == "price":
                latest = self._latest_price_subquery()
                myp_ext = func.concat("myp_", sa_cast(CardRow.id, SAString))
                stmt = stmt.outerjoin(latest, myp_ext == latest.c.external_id)
                null_flag = case((latest.c.median_price.is_(None), 1), else_=0)
                if sort_dir == "desc":
                    price_order = latest.c.median_price.desc()
                else:
                    price_order = latest.c.median_price.asc()
                stmt = stmt.order_by(null_flag, price_order, CardRow.id.asc())
            else:
                col = getattr(CardRow, "name_en") if sort_by == "name" else CardRow.id
                sort_expr = col.desc() if sort_dir == "desc" else col.asc()
                stmt = stmt.order_by(sort_expr, CardRow.id.asc())

            stmt = stmt.limit(limit + 1)
            return list(session.execute(stmt).scalars().all())

    def count_cards(
        self,
        game: str | None = None,
        set_code: str | None = None,
        name_search: str | None = None,
    ) -> int:
        """Count cards matching filters."""
        with Session(self.engine) as session:
            stmt = select(func.count()).select_from(CardRow)
            if game:
                stmt = stmt.where(CardRow.game == game)
            if set_code:
                stmt = stmt.where(CardRow.set_code == set_code)
            if name_search:
                stmt = stmt.where(CardRow.name_en.ilike(f"%{name_search}%"))
            return session.execute(stmt).scalar() or 0

    def get_card_by_id(self, card_id: int) -> CardRow | None:
        """Get a single card by ID."""
        with Session(self.engine) as session:
            return session.execute(
                select(CardRow).where(CardRow.id == card_id)
            ).scalar_one_or_none()

    def get_cards_by_ids(self, card_ids: list[int]) -> dict[int, CardRow]:
        """Get multiple cards by their IDs in a single query. Returns {id: CardRow}."""
        if not card_ids:
            return {}
        with Session(self.engine) as session:
            rows = session.execute(select(CardRow).where(CardRow.id.in_(card_ids))).scalars().all()
            return {row.id: row for row in rows}

    def get_source_cards_for_card(self, card_id: int) -> list[SourceCardRow]:
        """Get all source cards linked to a canonical card."""
        with Session(self.engine) as session:
            return list(
                session.execute(select(SourceCardRow).where(SourceCardRow.card_id == card_id))
                .scalars()
                .all()
            )

    # Source priority for same-date tiebreaking (lower = higher priority)
    SOURCE_PRIORITY: dict[str, int] = {
        "manual": 0,
        "myp": 1,
        "jsonld_snapshot": 2,
    }

    def get_latest_prices_batch(
        self,
        card_ids: list[int],
        foil_card_ids: set[int] | None = None,
    ) -> dict[int, PriceObservationRow | None]:
        """Get the latest price observation for each card_id.

        Priority logic:
        - Latest observation by date wins (newer data always beats older)
        - When multiple sources share the same date, SOURCE_PRIORITY decides:
          manual > myp > jsonld_snapshot
        - Checks source_cards (MYP/jsonld_snapshot), manual, and direct myp observations
        - For card_ids in *foil_card_ids*, also checks ``myp_{card_id}_foil``
          observations and prefers them over normal MYP observations.
          Manual prices still win regardless of foil status.

        Optimized: uses batch queries instead of per-card loops to avoid
        N+1 query issues on PostgreSQL (network latency per query).
        """
        if not card_ids:
            return {}
        _foil_ids = foil_card_ids or set()

        with Session(self.engine) as session:
            # Step 1: Batch-fetch all source_cards for all card_ids
            source_cards_all = (
                session.execute(select(SourceCardRow).where(SourceCardRow.card_id.in_(card_ids)))
                .scalars()
                .all()
            )

            # Build mapping: external_id -> set of card_ids, and card_id -> source_card ext_ids
            ext_id_to_card_ids: dict[str, set[int]] = {}
            sc_sources: dict[str, set[str]] = {}  # external_id -> set of sources to check

            for sc in source_cards_all:
                if sc.card_id is None:
                    continue
                ext_id_to_card_ids.setdefault(sc.external_id, set()).add(sc.card_id)
                sc_sources.setdefault(sc.external_id, set()).add(sc.source)
                sc_sources[sc.external_id].add("jsonld_snapshot")

            # Step 2: Build all direct external_ids (manual, myp, myp_foil)
            direct_ext_ids: set[str] = set()
            # Map: direct external_id -> (card_id, type)
            direct_ext_to_card: dict[str, tuple[int, str]] = {}

            for cid in card_ids:
                manual_eid = f"manual_{cid}"
                myp_eid = f"myp_{cid}"
                direct_ext_ids.add(manual_eid)
                direct_ext_ids.add(myp_eid)
                direct_ext_to_card[manual_eid] = (cid, "manual")
                direct_ext_to_card[myp_eid] = (cid, "myp")

                if cid in _foil_ids:
                    foil_eid = f"myp_{cid}_foil"
                    direct_ext_ids.add(foil_eid)
                    direct_ext_to_card[foil_eid] = (cid, "myp_foil")

            # Step 3: Collect all external_ids we need to query
            all_ext_ids = set(ext_id_to_card_ids.keys()) | direct_ext_ids
            if not all_ext_ids:
                return {cid: None for cid in card_ids}

            # Step 4: Batch-fetch latest observation per (source, external_id)
            # using a window function to get the latest per external_id+source
            # Query all observations for our external_ids, ordered by date desc
            # We batch in chunks to avoid overly large IN clauses
            all_obs: list[PriceObservationRow] = []
            ext_id_list = list(all_ext_ids)
            CHUNK_SIZE = 500
            for i in range(0, len(ext_id_list), CHUNK_SIZE):
                chunk = ext_id_list[i : i + CHUNK_SIZE]

                # Use a subquery to get the max observed_at per (source, external_id)
                latest_dates = (
                    select(
                        PriceObservationRow.source,
                        PriceObservationRow.external_id,
                        func.max(PriceObservationRow.observed_at).label("max_date"),
                    )
                    .where(PriceObservationRow.external_id.in_(chunk))
                    .group_by(PriceObservationRow.source, PriceObservationRow.external_id)
                    .subquery()
                )

                obs_rows = (
                    session.execute(
                        select(PriceObservationRow).join(
                            latest_dates,
                            (PriceObservationRow.source == latest_dates.c.source)
                            & (PriceObservationRow.external_id == latest_dates.c.external_id)
                            & (PriceObservationRow.observed_at == latest_dates.c.max_date),
                        )
                    )
                    .scalars()
                    .all()
                )
                all_obs.extend(obs_rows)

            # Index observations by (source, external_id)
            obs_index: dict[tuple[str, str], PriceObservationRow] = {}
            for obs in all_obs:
                key = (obs.source, obs.external_id)
                existing = obs_index.get(key)
                if existing is None or obs.observed_at > existing.observed_at:
                    obs_index[key] = obs

            # Step 5: For each card_id, gather candidates and pick winner
            result: dict[int, PriceObservationRow | None] = {}
            for card_id in card_ids:
                candidates: list[PriceObservationRow] = []

                # From source_cards
                for sc in source_cards_all:
                    if sc.card_id != card_id:
                        continue
                    for src_name in [sc.source, "jsonld_snapshot"]:
                        obs = obs_index.get((src_name, sc.external_id))
                        if obs and obs not in candidates:
                            candidates.append(obs)

                # Direct patterns: manual
                manual_obs = obs_index.get(("manual", f"manual_{card_id}"))
                if manual_obs:
                    candidates.append(manual_obs)

                # Direct patterns: myp
                myp_match = obs_index.get(("myp", f"myp_{card_id}"))
                if myp_match:
                    candidates.append(myp_match)

                # Direct patterns: myp foil
                if card_id in _foil_ids:
                    myp_foil_match = obs_index.get(("myp", f"myp_{card_id}_foil"))
                    if myp_foil_match:
                        # Remove normal myp match — foil-specific takes priority
                        if myp_match and myp_match in candidates:
                            candidates.remove(myp_match)
                        candidates.append(myp_foil_match)

                # Pick winner: latest date first, then source priority (lower = better)
                if candidates:
                    candidates.sort(
                        key=lambda o: (
                            -o.observed_at.toordinal(),
                            self.SOURCE_PRIORITY.get(o.source, 99),
                        ),
                    )
                    result[card_id] = candidates[0]
                else:
                    result[card_id] = None
            return result

    def get_price_series_batch(
        self, card_ids: list[int], days: int = 90
    ) -> dict[int, list[HistoricalPrice]]:
        """Batch-load price series for multiple card_ids in a single query.

        Returns dict keyed by card_id -> sorted list of HistoricalPrice.
        """
        if not card_ids:
            return {}

        from collections import defaultdict

        result: dict[int, list[HistoricalPrice]] = defaultdict(list)
        cutoff = date.today() - timedelta(days=days)

        with Session(self.engine) as session:
            # Get all source_cards for the given card_ids
            source_cards = (
                session.execute(select(SourceCardRow).where(SourceCardRow.card_id.in_(card_ids)))
                .scalars()
                .all()
            )

            if not source_cards:
                return dict(result)

            # Map external_id -> card_id for grouping
            ext_to_card: dict[str, int] = {}
            external_ids: list[str] = []
            for sc in source_cards:
                ext_to_card[sc.external_id] = sc.card_id
                external_ids.append(sc.external_id)

            # Fetch all observations in one query
            observations = (
                session.execute(
                    select(PriceObservationRow)
                    .where(
                        PriceObservationRow.external_id.in_(external_ids),
                        PriceObservationRow.observed_at >= cutoff,
                    )
                    .order_by(PriceObservationRow.observed_at.asc())
                )
                .scalars()
                .all()
            )

            for obs in observations:
                card_id = ext_to_card.get(obs.external_id)
                if card_id is None:
                    continue
                result[card_id].append(
                    HistoricalPrice(
                        source=obs.source,
                        external_id=obs.external_id,
                        observed_at=obs.observed_at,
                        median_price=obs.median_price,
                        tcg_price=obs.tcg_price,
                        last_sold_price=obs.last_sold_price,
                        quantity_available=obs.quantity_available,
                        last_sold_meta=obs.last_sold_meta,
                        currency=obs.currency,
                    )
                )

        return dict(result)

    def list_sets(self, game: str | None = None) -> list[tuple[str, str, int]]:
        """List distinct sets with card counts."""
        with Session(self.engine) as session:
            stmt = (
                select(
                    CardRow.game,
                    CardRow.set_code,
                    func.count(CardRow.id).label("card_count"),
                )
                .where(CardRow.set_code.isnot(None))
                .group_by(CardRow.game, CardRow.set_code)
                .order_by(CardRow.game, CardRow.set_code)
            )
            if game:
                stmt = stmt.where(CardRow.game == game)
            results = session.execute(stmt).all()
            return [(r[0], r[1], r[2]) for r in results]

    def get_movers(self, days: int, limit: int = 10) -> tuple[list[tuple], list[tuple]]:
        """Get top price gainers and losers over a period.

        Returns (gainers, losers) as lists of tuples:
        (card_id, name_en, name_pt, set_code, price_start, price_end, change_pct)

        Uses window functions to compute earliest price (after cutoff) and
        latest price (ever) per card in two CTEs, then JOINs to cards.
        This replaces the previous N+1 query pattern.
        """
        cutoff = date.today() - timedelta(days=days)

        with Session(self.engine) as session:
            if "postgresql" in str(self.engine.url):
                session.execute(text("SET LOCAL statement_timeout = '8s'"))

            # CTE 1: earliest price AFTER cutoff per card
            earliest_sub = (
                select(
                    SourceCardRow.card_id,
                    PriceObservationRow.median_price.label("price_start"),
                    func.row_number()
                    .over(
                        partition_by=SourceCardRow.card_id,
                        order_by=PriceObservationRow.observed_at.asc(),
                    )
                    .label("rn"),
                )
                .join(
                    PriceObservationRow,
                    (PriceObservationRow.external_id == SourceCardRow.external_id)
                    & PriceObservationRow.source.in_([SourceCardRow.source, "jsonld_snapshot"]),
                )
                .where(
                    PriceObservationRow.observed_at >= cutoff,
                    PriceObservationRow.median_price.isnot(None),
                    SourceCardRow.card_id.isnot(None),
                )
            ).cte("earliest_cte")

            earliest = (
                select(
                    earliest_sub.c.card_id,
                    earliest_sub.c.price_start,
                ).where(earliest_sub.c.rn == 1)
            ).cte("earliest")

            # CTE 2: latest price EVER per card (no cutoff)
            latest_sub = (
                select(
                    SourceCardRow.card_id,
                    PriceObservationRow.median_price.label("price_end"),
                    func.row_number()
                    .over(
                        partition_by=SourceCardRow.card_id,
                        order_by=PriceObservationRow.observed_at.desc(),
                    )
                    .label("rn"),
                )
                .join(
                    PriceObservationRow,
                    (PriceObservationRow.external_id == SourceCardRow.external_id)
                    & PriceObservationRow.source.in_([SourceCardRow.source, "jsonld_snapshot"]),
                )
                .where(
                    PriceObservationRow.median_price.isnot(None),
                    SourceCardRow.card_id.isnot(None),
                )
            ).cte("latest_cte")

            latest = (
                select(
                    latest_sub.c.card_id,
                    latest_sub.c.price_end,
                ).where(latest_sub.c.rn == 1)
            ).cte("latest")

            # Main query: join earliest + latest + cards, compute change_pct
            stmt = (
                select(
                    CardRow.id,
                    CardRow.name_en,
                    CardRow.name_pt,
                    CardRow.set_code,
                    earliest.c.price_start,
                    latest.c.price_end,
                    (
                        (latest.c.price_end - earliest.c.price_start) / earliest.c.price_start * 100
                    ).label("change_pct"),
                )
                .join(earliest, earliest.c.card_id == CardRow.id)
                .join(latest, latest.c.card_id == CardRow.id)
                .where(
                    earliest.c.price_start >= 0.5,
                    earliest.c.price_start != latest.c.price_end,
                )
            )

            rows = session.execute(stmt).all()
            movers = [(r[0], r[1], r[2], r[3], r[4], r[5], r[6]) for r in rows]
            movers = [m for m in movers if abs(m[6]) <= 1000.0]  # cap at +/-1000%

            gainers = sorted(movers, key=lambda x: x[6], reverse=True)[:limit]
            losers = sorted(movers, key=lambda x: x[6])[:limit]

            return gainers, losers

    def get_trending_price_data(self, period_days: int) -> dict[int, list[tuple[date, Decimal]]]:
        """Load price series for all cards with observations in the period.

        Returns a dict mapping card_id to a list of (date, median_price)
        tuples, sorted by date ascending. Only cards with at least one
        non-null median_price observation are included. Includes both
        source_cards-based prices and direct MYP/manual observations.
        """
        return load_market_trending_prices(self.engine, period_days)

    def get_trending_price_data_for_user(
        self, user_id: int, period_days: int
    ) -> dict[int, list[tuple[date, Decimal]]]:
        """Like get_trending_price_data but filtered to user's collection cards.

        Includes prices from both source_cards joins AND direct MYP/manual
        external_id patterns (``myp_{card_id}``, ``myp_{card_id}_foil``,
        ``manual_{card_id}``), so sweep-priced cards appear in movers.
        """
        cutoff = date.today() - timedelta(days=period_days)

        with Session(self.engine) as session:
            if "postgresql" in str(self.engine.url):
                session.execute(text("SET LOCAL statement_timeout = '12s'"))

            # 1. Source-cards-based prices (MYP, jsonld_snapshot, etc.)
            stmt = (
                select(
                    SourceCardRow.card_id,
                    PriceObservationRow.observed_at,
                    PriceObservationRow.median_price,
                )
                .join(
                    PriceObservationRow,
                    (PriceObservationRow.external_id == SourceCardRow.external_id)
                    & (PriceObservationRow.source.in_([SourceCardRow.source, "jsonld_snapshot"])),
                )
                .join(
                    UserCollectionRow,
                    (UserCollectionRow.card_id == SourceCardRow.card_id)
                    & (UserCollectionRow.user_id == str(user_id)),
                )
                .where(
                    SourceCardRow.card_id.isnot(None),
                    PriceObservationRow.observed_at >= cutoff,
                    PriceObservationRow.median_price.isnot(None),
                )
                .order_by(SourceCardRow.card_id, PriceObservationRow.observed_at.asc())
            )
            rows = session.execute(stmt).all()

            result: dict[int, list[tuple[date, Decimal]]] = {}
            for card_id, obs_date, median_price in rows:
                if card_id not in result:
                    result[card_id] = []
                result[card_id].append((obs_date, Decimal(str(median_price))))

            # 2. Direct MYP/manual pattern prices for user's collection cards
            user_card_ids = (
                session.execute(
                    select(func.distinct(UserCollectionRow.card_id)).where(
                        UserCollectionRow.user_id == str(user_id),
                        UserCollectionRow.card_id.isnot(None),
                    )
                )
                .scalars()
                .all()
            )

            if user_card_ids:
                direct_patterns: dict[str, int] = {}
                for cid in user_card_ids:
                    direct_patterns[f"myp_{cid}"] = cid
                    direct_patterns[f"myp_{cid}_foil"] = cid
                    direct_patterns[f"manual_{cid}"] = cid

                # Batch IN clause to avoid huge query plans on PostgreSQL
                all_keys = list(direct_patterns.keys())
                _CHUNK = 500
                for i in range(0, len(all_keys), _CHUNK):
                    chunk_keys = all_keys[i : i + _CHUNK]
                    direct_obs = session.execute(
                        select(
                            PriceObservationRow.external_id,
                            PriceObservationRow.observed_at,
                            PriceObservationRow.median_price,
                        )
                        .where(
                            PriceObservationRow.external_id.in_(chunk_keys),
                            PriceObservationRow.observed_at >= cutoff,
                            PriceObservationRow.median_price.isnot(None),
                        )
                        .order_by(PriceObservationRow.observed_at.asc())
                    ).all()

                    for ext_id, obs_date, median_price in direct_obs:
                        cid = direct_patterns.get(ext_id)
                        if cid is not None:
                            if cid not in result:
                                result[cid] = []
                            result[cid].append((obs_date, Decimal(str(median_price))))

        # Deduplicate within each card: same date keeps max price
        for card_id in result:
            by_date: dict[date, Decimal] = {}
            for d, p in result[card_id]:
                if d not in by_date or p > by_date[d]:
                    by_date[d] = p
            result[card_id] = sorted(by_date.items(), key=lambda x: x[0])

        return result

    def get_collection_movers_optimized(
        self,
        user_id: int,
        days: int,
        limit: int = 5,
        investment_only: bool = False,
    ) -> tuple[list[tuple], list[tuple]]:
        """Optimized collection movers using window functions.

        Returns (gainers, losers) as lists of tuples:
        (card_id, card_name, set_code, collector_number, image_uri,
         price_start, price_end, change_abs, change_pct)

        Uses CTEs with ROW_NUMBER() to find earliest/latest prices in SQL,
        avoiding the N+1 pattern of fetching all price history to Python.
        Includes both source_cards-based and direct MYP/manual prices.
        """
        from sqlalchemy import String as SAString
        from sqlalchemy import cast as sa_cast
        from sqlalchemy import union_all

        cutoff = date.today() - timedelta(days=days)

        with Session(self.engine) as session:
            if "postgresql" in str(self.engine.url):
                session.execute(text("SET LOCAL statement_timeout = '10s'"))

            # Subquery: user's collection card_ids
            uc_filter = select(
                func.distinct(UserCollectionRow.card_id).label("card_id"),
            ).where(
                UserCollectionRow.user_id == str(user_id),
                UserCollectionRow.card_id.isnot(None),
            )
            if investment_only:
                uc_filter = uc_filter.where(
                    UserCollectionRow.acquisition_price.isnot(None),
                )
            user_cards = uc_filter.cte("user_cards")

            # Union of two price sources for user's cards:
            # Source 1: source_cards -> price_observations
            source_prices = (
                select(
                    SourceCardRow.card_id.label("card_id"),
                    PriceObservationRow.observed_at.label("observed_at"),
                    PriceObservationRow.median_price.label("median_price"),
                )
                .join(
                    PriceObservationRow,
                    (PriceObservationRow.external_id == SourceCardRow.external_id)
                    & PriceObservationRow.source.in_([SourceCardRow.source, "jsonld_snapshot"]),
                )
                .join(user_cards, user_cards.c.card_id == SourceCardRow.card_id)
                .where(
                    SourceCardRow.card_id.isnot(None),
                    PriceObservationRow.median_price.isnot(None),
                )
            )

            # Source 2: direct MYP/manual patterns (myp_{id}, myp_{id}_foil, manual_{id})
            # Build external_id from card_id using concat
            myp_prefix = text("'myp_'")
            myp_foil_suffix = text("'_foil'")
            manual_prefix = text("'manual_'")

            card_id_str = sa_cast(user_cards.c.card_id, SAString)

            myp_ext = func.concat(myp_prefix, card_id_str)
            myp_foil_ext = func.concat(myp_prefix, card_id_str, myp_foil_suffix)
            manual_ext = func.concat(manual_prefix, card_id_str)

            direct_prices = (
                select(
                    user_cards.c.card_id.label("card_id"),
                    PriceObservationRow.observed_at.label("observed_at"),
                    PriceObservationRow.median_price.label("median_price"),
                )
                .join(
                    PriceObservationRow,
                    or_(
                        PriceObservationRow.external_id == myp_ext,
                        PriceObservationRow.external_id == myp_foil_ext,
                        PriceObservationRow.external_id == manual_ext,
                    ),
                )
                .where(
                    PriceObservationRow.median_price.isnot(None),
                )
            )

            all_prices = union_all(source_prices, direct_prices).cte("all_prices")

            # CTE: earliest price AFTER cutoff per card
            earliest_sub = (
                select(
                    all_prices.c.card_id,
                    all_prices.c.median_price.label("price_start"),
                    func.row_number()
                    .over(
                        partition_by=all_prices.c.card_id,
                        order_by=all_prices.c.observed_at.asc(),
                    )
                    .label("rn"),
                ).where(all_prices.c.observed_at >= cutoff)
            ).cte("earliest_cte")

            earliest = (
                select(
                    earliest_sub.c.card_id,
                    earliest_sub.c.price_start,
                ).where(earliest_sub.c.rn == 1)
            ).cte("earliest")

            # CTE: latest price per card (no cutoff)
            latest_sub = (
                select(
                    all_prices.c.card_id,
                    all_prices.c.median_price.label("price_end"),
                    func.row_number()
                    .over(
                        partition_by=all_prices.c.card_id,
                        order_by=all_prices.c.observed_at.desc(),
                    )
                    .label("rn"),
                )
            ).cte("latest_cte")

            latest = (
                select(
                    latest_sub.c.card_id,
                    latest_sub.c.price_end,
                ).where(latest_sub.c.rn == 1)
            ).cte("latest")

            # Main query: join earliest + latest + cards
            change_pct_expr = (
                (latest.c.price_end - earliest.c.price_start) / earliest.c.price_start * 100
            )
            change_abs_expr = latest.c.price_end - earliest.c.price_start

            stmt = (
                select(
                    CardRow.id,
                    CardRow.name_en,
                    CardRow.set_code,
                    CardRow.collector_number,
                    CardRow.image_uri,
                    earliest.c.price_start,
                    latest.c.price_end,
                    change_abs_expr.label("change_abs"),
                    change_pct_expr.label("change_pct"),
                )
                .join(earliest, earliest.c.card_id == CardRow.id)
                .join(latest, latest.c.card_id == CardRow.id)
                .where(
                    earliest.c.price_start >= 0.5,
                    earliest.c.price_start != latest.c.price_end,
                )
            )

            rows = session.execute(stmt).all()
            movers = [
                (r[0], r[1], r[2], r[3], r[4], float(r[5]), float(r[6]), float(r[7]), float(r[8]))
                for r in rows
            ]
            movers = [m for m in movers if abs(m[8]) <= 1000.0]

            gainers = sorted(
                [m for m in movers if m[8] > 0],
                key=lambda x: x[8],
                reverse=True,
            )[:limit]
            losers = sorted(
                [m for m in movers if m[8] < 0],
                key=lambda x: x[8],
            )[:limit]

            return gainers, losers

    def get_card_info_batch(
        self, card_ids: list[int]
    ) -> dict[int, tuple[str, str | None, str | None, str | None]]:
        """Load card metadata for a batch of card IDs.

        Returns dict mapping card_id to (name_en, name_pt, set_code,
        collector_number).
        """
        if not card_ids:
            return {}

        with Session(self.engine) as session:
            stmt = select(CardRow).where(CardRow.id.in_(card_ids))
            cards = session.execute(stmt).scalars().all()
            return {c.id: (c.name_en, c.name_pt, c.set_code, c.collector_number) for c in cards}

    def get_card_info_with_image_batch(
        self, card_ids: list[int]
    ) -> dict[int, tuple[str, str | None, str | None, str | None]]:
        """Load card metadata including image_uri for a batch of card IDs.

        Returns dict mapping card_id to (name_en, set_code, collector_number,
        image_uri).
        """
        if not card_ids:
            return {}

        with Session(self.engine) as session:
            stmt = select(CardRow).where(CardRow.id.in_(card_ids))
            cards = session.execute(stmt).scalars().all()
            return {c.id: (c.name_en, c.set_code, c.collector_number, c.image_uri) for c in cards}

    def get_market_stats(self, game: str | None = None) -> dict:
        """Get aggregate market statistics."""
        with Session(self.engine) as session:
            card_stmt = select(func.count()).select_from(CardRow)
            if game:
                card_stmt = card_stmt.where(CardRow.game == game)
            total_cards = session.execute(card_stmt).scalar() or 0

            total_obs = (
                session.execute(select(func.count()).select_from(PriceObservationRow)).scalar() or 0
            )

            date_range = session.execute(
                select(
                    func.min(PriceObservationRow.observed_at),
                    func.max(PriceObservationRow.observed_at),
                )
            ).one()

            avg_price = session.execute(
                select(func.avg(PriceObservationRow.median_price)).where(
                    PriceObservationRow.median_price.isnot(None)
                )
            ).scalar()

            # Normalize date fields (SQLite may return strings, PG returns date)
            def _to_date(val):
                if val is None:
                    return None
                if isinstance(val, str):
                    return date.fromisoformat(val)
                if hasattr(val, "date"):
                    return val.date()
                return val

            return {
                "total_cards": total_cards,
                "total_observations": total_obs,
                "avg_price": avg_price,
                "date_range_start": _to_date(date_range[0]),
                "date_range_end": _to_date(date_range[1]),
            }

    def resolve_external_ids_to_card_ids(self, external_ids: list[str]) -> list[int]:
        """Map source card external_ids to canonical card_ids."""
        if not external_ids:
            return []
        with Session(self.engine) as session:
            rows = (
                session.execute(
                    select(SourceCardRow.card_id)
                    .where(
                        SourceCardRow.external_id.in_(external_ids),
                        SourceCardRow.card_id.isnot(None),
                    )
                    .distinct()
                )
                .scalars()
                .all()
            )
            return list(rows)

    def get_latest_observation_date(self, source: str | None = None) -> date | None:
        """Return the most recent observation date, optionally filtered by source."""
        with Session(self.engine) as session:
            stmt = select(func.max(PriceObservationRow.observed_at))
            if source:
                stmt = stmt.where(PriceObservationRow.source == source)
            return session.execute(stmt).scalar()

    def get_stale_cards_count(self, source: str | None = None, stale_days: int = 14) -> int:
        """Count source cards whose latest observation is older than stale_days.

        Also counts source cards with zero observations as stale.
        """
        cutoff = date.today() - timedelta(days=stale_days)
        with Session(self.engine) as session:
            # Subquery: latest observation per (source, external_id)
            latest_obs = (
                select(
                    PriceObservationRow.source,
                    PriceObservationRow.external_id,
                    func.max(PriceObservationRow.observed_at).label("max_date"),
                )
                .group_by(PriceObservationRow.source, PriceObservationRow.external_id)
                .subquery()
            )

            # LEFT JOIN source_cards with latest observations
            stmt = (
                select(func.count())
                .select_from(SourceCardRow)
                .outerjoin(
                    latest_obs,
                    (SourceCardRow.source == latest_obs.c.source)
                    & (SourceCardRow.external_id == latest_obs.c.external_id),
                )
                .where((latest_obs.c.max_date < cutoff) | (latest_obs.c.max_date.is_(None)))
            )

            if source:
                stmt = stmt.where(SourceCardRow.source == source)

            return session.execute(stmt).scalar() or 0

    def get_recent_errors_count(self, source: str | None = None, days: int = 7) -> int:
        """Count unresolved collection errors from the last N days."""
        cutoff = datetime.now() - timedelta(days=days)
        with Session(self.engine) as session:
            stmt = (
                select(func.count())
                .select_from(CollectionErrorRow)
                .where(
                    CollectionErrorRow.resolved == 0,
                    CollectionErrorRow.timestamp >= cutoff,
                )
            )
            if source:
                stmt = stmt.where(CollectionErrorRow.source == source)
            return session.execute(stmt).scalar() or 0

    def get_source_card_count(self, source: str | None = None) -> int:
        """Count total source cards, optionally filtered by source."""
        with Session(self.engine) as session:
            stmt = select(func.count()).select_from(SourceCardRow)
            if source:
                stmt = stmt.where(SourceCardRow.source == source)
            return session.execute(stmt).scalar() or 0

    # ── User Collection ──────────────────────────────────────────────

    def get_collection_entry(self, entry_id: int) -> UserCollectionRow | None:
        """Get a single user_collection entry by ID."""
        with Session(self.engine) as session:
            return session.execute(
                select(UserCollectionRow).where(UserCollectionRow.id == entry_id)
            ).scalar_one_or_none()

    _EDITABLE_COLLECTION_FIELDS = {
        "quantity",
        "quality",
        "language",
        "extras",
        "acquisition_price",
        "acquired_at",
    }

    def update_collection_entry(
        self,
        entry_id: int,
        user_id: str,
        updates: dict,
        *,
        session: Session | None = None,
    ) -> UserCollectionRow | None:
        """Update a single collection entry. Returns updated row or None if not found.

        If *session* is provided, uses it without committing (caller
        manages the transaction). Otherwise creates its own session.

        Raises ValueError if the entry belongs to a different user.
        """

        def _do(s: Session) -> UserCollectionRow | None:
            row = s.execute(
                select(UserCollectionRow).where(UserCollectionRow.id == entry_id)
            ).scalar_one_or_none()
            if row is None:
                return None
            if row.user_id != user_id:
                msg = "Not authorized to modify this entry"
                raise ValueError(msg)
            for key, value in updates.items():
                if key in self._EDITABLE_COLLECTION_FIELDS:
                    setattr(row, key, value)
            s.flush()
            return row

        if session is not None:
            return _do(session)
        with Session(self.engine) as own_session:
            row = _do(own_session)
            own_session.commit()
            if row is not None:
                own_session.refresh(row)
                own_session.expunge(row)
            return row

    def delete_collection_entry(self, entry_id: int, user_id: str) -> bool:
        """Delete a single collection entry. Returns True if deleted.

        Raises ValueError if the entry belongs to a different user.
        """
        with Session(self.engine) as session:
            row = session.execute(
                select(UserCollectionRow).where(UserCollectionRow.id == entry_id)
            ).scalar_one_or_none()
            if row is None:
                return False
            if row.user_id != user_id:
                msg = "Not authorized to delete this entry"
                raise ValueError(msg)
            session.delete(row)
            session.commit()
            return True

    def bulk_update_collection_entries(
        self,
        ids: list[int],
        user_id: str,
        updates: dict,
    ) -> int:
        """Update multiple collection entries atomically.

        Returns number of affected rows.
        Raises ValueError if any entry doesn't belong to the user.
        """
        with Session(self.engine) as session:
            rows = (
                session.execute(select(UserCollectionRow).where(UserCollectionRow.id.in_(ids)))
                .scalars()
                .all()
            )
            # Check all IDs exist
            found_ids = {r.id for r in rows}
            missing = set(ids) - found_ids
            if missing:
                msg = f"Entries not found: {sorted(missing)}"
                raise ValueError(msg)
            # Check all belong to user
            for row in rows:
                if row.user_id != user_id:
                    msg = f"Not authorized to modify entry {row.id}"
                    raise ValueError(msg)
            # Apply updates
            for row in rows:
                for key, value in updates.items():
                    if key in self._EDITABLE_COLLECTION_FIELDS:
                        setattr(row, key, value)
            session.commit()
            return len(rows)

    def bulk_delete_collection_entries(
        self,
        ids: list[int],
        user_id: str,
    ) -> int:
        """Delete multiple collection entries atomically.

        Returns number of deleted rows.
        Raises ValueError if any entry doesn't belong to the user.
        """
        with Session(self.engine) as session:
            rows = (
                session.execute(select(UserCollectionRow).where(UserCollectionRow.id.in_(ids)))
                .scalars()
                .all()
            )
            # Check all IDs exist
            found_ids = {r.id for r in rows}
            missing = set(ids) - found_ids
            if missing:
                msg = f"Entries not found: {sorted(missing)}"
                raise ValueError(msg)
            # Check all belong to user
            for row in rows:
                if row.user_id != user_id:
                    msg = f"Not authorized to delete entry {row.id}"
                    raise ValueError(msg)
            # Delete all
            for row in rows:
                session.delete(row)
            session.commit()
            return len(rows)

    def get_collection_entry_id_by_card(self, user_id: str, card_id: int) -> int | None:
        """Return the first collection entry ID for a given user+card, or None."""
        with Session(self.engine) as session:
            return session.execute(
                select(UserCollectionRow.id)
                .where(
                    UserCollectionRow.user_id == user_id,
                    UserCollectionRow.card_id == card_id,
                )
                .limit(1)
            ).scalar_one_or_none()

    def link_collection_entry(
        self,
        entry_id: int,
        card_id: int,
        *,
        session: Session | None = None,
    ) -> None:
        """Set card_id on a user_collection entry.

        If *session* is provided, uses it without committing.
        """

        def _do(s: Session) -> None:
            entry = s.get(UserCollectionRow, entry_id)
            if entry:
                entry.card_id = card_id

        if session is not None:
            _do(session)
            return
        with Session(self.engine) as own_session:
            _do(own_session)
            own_session.commit()

    def get_all_collection_entries(self, batch_size: int = 5000) -> list[UserCollectionRow]:
        """Return all user_collection rows (all users). READ-ONLY helper
        used by the match-report CLI to iterate over the full collection.

        Uses server-side pagination to avoid loading the entire table into
        memory at once. ``batch_size`` controls the page size.
        """
        results: list[UserCollectionRow] = []
        last_id = 0
        with Session(self.engine) as session:
            while True:
                batch = list(
                    session.execute(
                        select(UserCollectionRow)
                        .where(UserCollectionRow.id > last_id)
                        .order_by(UserCollectionRow.id.asc())
                        .limit(batch_size)
                    )
                    .scalars()
                    .all()
                )
                if not batch:
                    break
                results.extend(batch)
                last_id = batch[-1].id
        return results

    _COLLECTION_SORT_COLUMNS = {
        "name": "name_en",
        "set": "set_code",
        "number": "collector_number",
        "added": "created_at",
        # "price" handled specially via subquery — see list_collection()
    }

    def _latest_price_subquery(self):
        """Subquery returning the latest median_price per external_id.

        Picks the most recent observation per external_id via ROW_NUMBER(),
        across all price sources (MYP, jsonld_snapshot, manual, etc.).
        """
        ranked = select(
            PriceObservationRow.external_id,
            PriceObservationRow.median_price,
            func.row_number()
            .over(
                partition_by=PriceObservationRow.external_id,
                order_by=PriceObservationRow.observed_at.desc(),
            )
            .label("rn"),
        ).subquery("ranked_prices")
        latest = (
            select(
                ranked.c.external_id,
                ranked.c.median_price,
            )
            .where(ranked.c.rn == 1)
            .subquery("latest_prices")
        )
        return latest

    def list_collection(
        self,
        user_id: str,
        name_search: str | None = None,
        set_code: str | None = None,
        sort_by: str = "name",
        sort_dir: str = "asc",
        offset: int = 0,
        limit: int = 50,
        after_id: int | None = None,
        has_acquisition_price: bool | None = None,
    ) -> list[UserCollectionRow]:
        from sqlalchemy import String as SAString
        from sqlalchemy import cast as sa_cast

        with Session(self.engine) as session:
            stmt = select(UserCollectionRow).where(UserCollectionRow.user_id == user_id)
            if name_search:
                pattern = f"%{name_search}%"
                stmt = stmt.where(
                    UserCollectionRow.name_en.ilike(pattern)
                    | UserCollectionRow.name_pt.ilike(pattern)
                )
            if set_code:
                stmt = stmt.where(UserCollectionRow.set_code == set_code)
            if has_acquisition_price is True:
                stmt = stmt.where(UserCollectionRow.acquisition_price.isnot(None))
            elif has_acquisition_price is False:
                stmt = stmt.where(UserCollectionRow.acquisition_price.is_(None))

            # Sorting
            if sort_by == "price":
                # Correlated scalar subquery: latest price (normal OR foil)
                myp_ext = func.concat("myp_", sa_cast(UserCollectionRow.card_id, SAString))
                myp_ext_foil = func.concat(myp_ext, "_foil")
                sort_price = (
                    select(PriceObservationRow.median_price)
                    .where(
                        (PriceObservationRow.external_id == myp_ext)
                        | (PriceObservationRow.external_id == myp_ext_foil),
                    )
                    .order_by(PriceObservationRow.observed_at.desc())
                    .limit(1)
                    .correlate(UserCollectionRow)
                    .scalar_subquery()
                )
                # Push NULLs to end regardless of direction
                null_flag = case((sort_price.is_(None), 1), else_=0)
                if sort_dir == "desc":
                    sort_expr = sort_price.desc()
                else:
                    sort_expr = sort_price.asc()
                stmt = stmt.order_by(null_flag, sort_expr, UserCollectionRow.id.asc())
            else:
                col_name = self._COLLECTION_SORT_COLUMNS.get(sort_by, "name_en")
                col = getattr(UserCollectionRow, col_name)
                # Handle NULLs: coalesce nullable string columns to '' so they sort last
                if col_name in ("name_en",):
                    sort_expr = func.coalesce(col, "")
                else:
                    sort_expr = col
                if sort_dir == "desc":
                    sort_expr = sort_expr.desc()
                else:
                    sort_expr = sort_expr.asc()
                stmt = stmt.order_by(sort_expr, UserCollectionRow.id.asc())

            # Pagination: cursor-based (after_id) takes precedence over offset
            if after_id is not None:
                stmt = stmt.where(UserCollectionRow.id > after_id)
            elif offset:
                stmt = stmt.offset(offset)

            stmt = stmt.limit(limit + 1)
            return list(session.execute(stmt).scalars().all())

    def count_collection(
        self,
        user_id: str,
        name_search: str | None = None,
        set_code: str | None = None,
        has_acquisition_price: bool | None = None,
    ) -> int:
        with Session(self.engine) as session:
            stmt = (
                select(func.count())
                .select_from(UserCollectionRow)
                .where(UserCollectionRow.user_id == user_id)
            )
            if name_search:
                pattern = f"%{name_search}%"
                stmt = stmt.where(
                    UserCollectionRow.name_en.ilike(pattern)
                    | UserCollectionRow.name_pt.ilike(pattern)
                )
            if set_code:
                stmt = stmt.where(UserCollectionRow.set_code == set_code)
            if has_acquisition_price is True:
                stmt = stmt.where(UserCollectionRow.acquisition_price.isnot(None))
            elif has_acquisition_price is False:
                stmt = stmt.where(UserCollectionRow.acquisition_price.is_(None))
            return session.execute(stmt).scalar() or 0

    def get_collection_summary(self, user_id: str) -> dict:
        with Session(self.engine) as session:
            total_unique = (
                session.execute(
                    select(func.count())
                    .select_from(UserCollectionRow)
                    .where(UserCollectionRow.user_id == user_id)
                ).scalar()
                or 0
            )
            total_cards = (
                session.execute(
                    select(func.coalesce(func.sum(UserCollectionRow.quantity), 0)).where(
                        UserCollectionRow.user_id == user_id
                    )
                ).scalar()
                or 0
            )
            linked_count = (
                session.execute(
                    select(func.count())
                    .select_from(UserCollectionRow)
                    .where(
                        UserCollectionRow.user_id == user_id,
                        UserCollectionRow.card_id.isnot(None),
                    )
                ).scalar()
                or 0
            )
            sets_count = (
                session.execute(
                    select(func.count(func.distinct(UserCollectionRow.set_code))).where(
                        UserCollectionRow.user_id == user_id
                    )
                ).scalar()
                or 0
            )
            # Count linked entries that have at least one price observation
            priced_count = 0
            if linked_count > 0:
                # Cards priced via source_cards (MYP, jsonld_snapshot, etc.)
                priced_via_source = (
                    select(func.distinct(SourceCardRow.card_id))
                    .join(
                        PriceObservationRow,
                        (PriceObservationRow.source == SourceCardRow.source)
                        & (PriceObservationRow.external_id == SourceCardRow.external_id),
                    )
                    .where(SourceCardRow.card_id.isnot(None))
                )

                # Cards priced via direct MYP/manual patterns
                # (myp_{id}, myp_{id}_foil, manual_{id})
                linked_card_ids_stmt = select(UserCollectionRow.card_id).where(
                    UserCollectionRow.user_id == user_id,
                    UserCollectionRow.card_id.isnot(None),
                )
                linked_card_ids = [r[0] for r in session.execute(linked_card_ids_stmt).all()]
                direct_priced_card_ids: set[int] = set()
                if linked_card_ids:
                    # Build all possible direct external_id patterns
                    direct_patterns = []
                    for cid in set(linked_card_ids):
                        direct_patterns.extend(
                            [
                                f"myp_{cid}",
                                f"myp_{cid}_foil",
                                f"manual_{cid}",
                            ]
                        )
                    # Check which patterns have price observations
                    if direct_patterns:
                        found_ext_ids = (
                            session.execute(
                                select(func.distinct(PriceObservationRow.external_id)).where(
                                    PriceObservationRow.external_id.in_(direct_patterns)
                                )
                            )
                            .scalars()
                            .all()
                        )
                        for ext_id in found_ext_ids:
                            # Extract card_id from pattern
                            parts = (
                                ext_id.replace("myp_", "")
                                .replace("manual_", "")
                                .replace("_foil", "")
                            )
                            try:
                                direct_priced_card_ids.add(int(parts))
                            except (ValueError, TypeError):
                                pass

                # Combine: cards priced via source_cards OR direct patterns
                priced_card_ids = priced_via_source
                if direct_priced_card_ids:
                    combined_filter = or_(
                        UserCollectionRow.card_id.in_(priced_card_ids),
                        UserCollectionRow.card_id.in_(list(direct_priced_card_ids)),
                    )
                else:
                    combined_filter = UserCollectionRow.card_id.in_(priced_card_ids)

                priced_count = (
                    session.execute(
                        select(func.count())
                        .select_from(UserCollectionRow)
                        .where(
                            UserCollectionRow.user_id == user_id,
                            UserCollectionRow.card_id.isnot(None),
                            combined_filter,
                        )
                    ).scalar()
                    or 0
                )

            return {
                "total_unique": total_unique,
                "total_cards": int(total_cards),
                "linked_count": linked_count,
                "priced_count": priced_count,
                "sets_count": sets_count,
            }

    def get_collection_sets(self, user_id: str) -> list[tuple[str, str | None, int]]:
        """Return distinct (set_code, set_name_en, count) for a user's collection."""
        with Session(self.engine) as session:
            stmt = (
                select(
                    UserCollectionRow.set_code,
                    func.max(UserCollectionRow.set_name_en),
                    func.count(UserCollectionRow.id),
                )
                .where(UserCollectionRow.user_id == user_id)
                .group_by(UserCollectionRow.set_code)
                .order_by(UserCollectionRow.set_code)
            )
            return [(r[0], r[1], r[2]) for r in session.execute(stmt).all()]

    def get_collection_total_value(self, user_id: str) -> Decimal | None:
        """Calculate the total portfolio value for linked collection entries.

        Sums (median_price * quantity) for each linked card. Returns None
        if there are no linked cards or none of them have prices.

        Foil entries get foil-specific prices when available.
        """
        from src.collection.converter import is_foil_entry

        with Session(self.engine) as session:
            linked_rows = (
                session.execute(
                    select(UserCollectionRow).where(
                        UserCollectionRow.user_id == user_id,
                        UserCollectionRow.card_id.isnot(None),
                    )
                )
                .scalars()
                .all()
            )
            if not linked_rows:
                return None

            foil_card_ids = {r.card_id for r in linked_rows if is_foil_entry(r.extras)}
            non_foil_card_ids = {r.card_id for r in linked_rows if not is_foil_entry(r.extras)}
            overlap_card_ids = foil_card_ids & non_foil_card_ids

            card_ids = list({r.card_id for r in linked_rows})
            prices = self.get_latest_prices_batch(card_ids, foil_card_ids=foil_card_ids)

            # For overlapping card_ids, also fetch non-foil prices
            non_foil_prices: dict = {}
            if overlap_card_ids:
                non_foil_prices = self.get_latest_prices_batch(list(overlap_card_ids))

            total = Decimal("0")
            for r in linked_rows:
                if r.card_id in overlap_card_ids:
                    if is_foil_entry(r.extras):
                        obs = prices.get(r.card_id)
                    else:
                        obs = non_foil_prices.get(r.card_id)
                else:
                    obs = prices.get(r.card_id)
                if obs and obs.median_price:
                    total += obs.median_price * r.quantity
            return total if total > 0 else None

    # ── Snapshot helpers ─────────────────────────────────────────

    def get_linked_collection_with_source(self, source: str = "myp") -> list[dict]:
        """Return linked collection entries with source_card info.

        Only returns entries where card_id IS NOT NULL and a matching
        source_card exists for the given source.

        Returns list of dicts with keys: entry_id, card_id,
        external_id, slug, url.
        """
        with Session(self.engine) as session:
            stmt = (
                select(
                    UserCollectionRow.id.label("entry_id"),
                    UserCollectionRow.card_id,
                    SourceCardRow.external_id,
                    SourceCardRow.url,
                )
                .join(
                    SourceCardRow,
                    SourceCardRow.card_id == UserCollectionRow.card_id,
                )
                .where(
                    UserCollectionRow.card_id.isnot(None),
                    SourceCardRow.source == source,
                )
                .order_by(UserCollectionRow.id.asc())
            )
            rows = session.execute(stmt).all()
            results = []
            for r in rows:
                url = r.url or ""
                slug = url.rsplit("/", 1)[-1] if "/" in url else ""
                results.append(
                    {
                        "entry_id": r.entry_id,
                        "card_id": r.card_id,
                        "external_id": r.external_id,
                        "slug": slug,
                        "url": url,
                    }
                )
            return results

    def get_all_latest_prices(self) -> list[tuple[str, str, Decimal]]:
        """Return (source, external_id, median_price) for every card with a price.

        Uses ROW_NUMBER() partitioned by external_id, ordered by observed_at DESC
        to pick the most recent non-null median_price per card.
        """
        from sqlalchemy import literal_column

        cte = (
            select(
                PriceObservationRow.source,
                PriceObservationRow.external_id,
                PriceObservationRow.median_price,
                func.row_number()
                .over(
                    partition_by=PriceObservationRow.external_id,
                    order_by=PriceObservationRow.observed_at.desc(),
                )
                .label("rn"),
            )
            .where(PriceObservationRow.median_price.is_not(None))
            .cte("latest")
        )

        stmt = select(
            cte.c.source,
            cte.c.external_id,
            cte.c.median_price,
        ).where(cte.c.rn == literal_column("1"))

        with Session(self.engine) as session:
            rows = session.execute(stmt).all()
            return [(r[0], r[1], r[2]) for r in rows]

    def get_external_ids_with_source(self, source: str) -> set[str]:
        """Return set of external_ids that have at least one observation for the given source."""
        with Session(self.engine) as session:
            stmt = (
                select(PriceObservationRow.external_id)
                .where(PriceObservationRow.source == source)
                .distinct()
            )
            rows = session.execute(stmt).all()
            return {r[0] for r in rows}

    def has_snapshot_for_date(self, external_id: str, obs_date: date) -> bool:
        """Check if a jsonld_snapshot observation exists for this card+date."""
        with Session(self.engine) as session:
            stmt = (
                select(PriceObservationRow.id)
                .where(
                    PriceObservationRow.source == "jsonld_snapshot",
                    PriceObservationRow.external_id == external_id,
                    PriceObservationRow.observed_at == obs_date,
                )
                .limit(1)
            )
            return session.execute(stmt).scalar_one_or_none() is not None

    # ── Scan Runs ────────────────────────────────────────────────

    def create_scan_run(self, scan_type: str, filters_json: str = "{}") -> int:
        """Insert a new scan run row and return its ID."""
        with Session(self.engine) as session:
            row = ScanRunRow(scan_type=scan_type, filters_json=filters_json)
            session.add(row)
            session.commit()
            session.refresh(row)
            return row.id

    def update_scan_run(self, run_id: int, **fields) -> None:
        """Update a scan run with the given fields."""
        from sqlalchemy import update

        with Session(self.engine) as session:
            stmt = update(ScanRunRow).where(ScanRunRow.id == run_id).values(**fields)
            session.execute(stmt)
            session.commit()

    def get_scan_run(self, run_id: int) -> dict | None:
        """Return a scan run as a dict, or None if not found."""
        with Session(self.engine) as session:
            row = session.execute(
                select(ScanRunRow).where(ScanRunRow.id == run_id)
            ).scalar_one_or_none()
            if row is None:
                return None
            return {
                "id": row.id,
                "scan_type": row.scan_type,
                "filters_json": row.filters_json,
                "status": row.status,
                "cards_total": row.cards_total,
                "cards_processed": row.cards_processed,
                "cards_failed": row.cards_failed,
                "observations_saved": row.observations_saved,
                "error_summary": row.error_summary,
                "started_at": row.started_at,
                "finished_at": row.finished_at,
                "created_at": row.created_at,
            }

    def list_scan_runs(
        self,
        limit: int = 20,
        offset: int = 0,
        scan_type: str | None = None,
        status: str | None = None,
    ) -> list[dict]:
        """List scan runs with optional filters, ordered by created_at desc."""
        with Session(self.engine) as session:
            stmt = select(ScanRunRow).order_by(ScanRunRow.created_at.desc())
            if scan_type is not None:
                stmt = stmt.where(ScanRunRow.scan_type == scan_type)
            if status is not None:
                stmt = stmt.where(ScanRunRow.status == status)
            stmt = stmt.offset(offset).limit(limit)
            rows = session.execute(stmt).scalars().all()
            return [
                {
                    "id": r.id,
                    "scan_type": r.scan_type,
                    "filters_json": r.filters_json,
                    "status": r.status,
                    "cards_total": r.cards_total,
                    "cards_processed": r.cards_processed,
                    "cards_failed": r.cards_failed,
                    "observations_saved": r.observations_saved,
                    "error_summary": r.error_summary,
                    "started_at": r.started_at,
                    "finished_at": r.finished_at,
                    "created_at": r.created_at,
                }
                for r in rows
            ]

    def get_cards_for_scan(self, scan_filter: ScanFilter) -> list[dict]:
        """Return cards matching the scan filter.

        Returns list of {external_id, slug, card_id, set_code, name_en}.
        """
        with Session(self.engine) as session:
            stmt = (
                select(
                    SourceCardRow.external_id,
                    SourceCardRow.url,
                    UserCollectionRow.card_id,
                    UserCollectionRow.set_code,
                    UserCollectionRow.name_en,
                )
                .join(
                    SourceCardRow,
                    SourceCardRow.card_id == UserCollectionRow.card_id,
                )
                .where(
                    UserCollectionRow.card_id.isnot(None),
                    SourceCardRow.source == "myp",
                )
                .order_by(UserCollectionRow.id.asc())
            )

            if scan_filter.set_codes:
                stmt = stmt.where(UserCollectionRow.set_code.in_(scan_filter.set_codes))
            if scan_filter.rarities:
                stmt = stmt.where(UserCollectionRow.rarity.in_(scan_filter.rarities))
            if scan_filter.card_ids:
                stmt = stmt.where(UserCollectionRow.card_id.in_(scan_filter.card_ids))
            if scan_filter.limit:
                stmt = stmt.limit(scan_filter.limit)

            rows = session.execute(stmt).all()
            results = []
            for r in rows:
                url = r.url or ""
                slug = url.rsplit("/", 1)[-1] if "/" in url else ""
                results.append(
                    {
                        "external_id": r.external_id,
                        "slug": slug,
                        "card_id": r.card_id,
                        "set_code": r.set_code,
                        "name_en": r.name_en,
                    }
                )
            return results

    def get_cards_for_sweep(
        self,
        scan_filter: ScanFilter,
        user_id: str | None = None,
        max_age_days: int | None = None,
    ) -> list[dict]:
        """Return collection entries eligible for price sweeping.

        Does NOT require a source_card — returns entries with
        card_id + name_en/name_pt for name-based search.
        Optionally filters by set_codes, rarities, card_ids, limit.
        When max_age_days is set, excludes cards that have a recent
        MYP price observation within the last N days.
        """
        with Session(self.engine) as session:
            stmt = select(
                UserCollectionRow.id.label("entry_id"),
                UserCollectionRow.card_id,
                UserCollectionRow.name_en,
                UserCollectionRow.name_pt,
                UserCollectionRow.set_code,
                UserCollectionRow.collector_number,
                UserCollectionRow.extras,
            ).where(UserCollectionRow.card_id.isnot(None))

            if user_id is not None:
                stmt = stmt.where(UserCollectionRow.user_id == user_id)

            if scan_filter.set_codes:
                stmt = stmt.where(UserCollectionRow.set_code.in_(scan_filter.set_codes))
            if scan_filter.rarities:
                stmt = stmt.where(UserCollectionRow.rarity.in_(scan_filter.rarities))
            if scan_filter.card_ids:
                stmt = stmt.where(UserCollectionRow.card_id.in_(scan_filter.card_ids))

            if max_age_days is not None:
                cutoff = date.today() - timedelta(days=max_age_days)
                # Subquery: external_ids that have a recent MYP observation
                recent_myp = (
                    select(PriceObservationRow.external_id)
                    .where(
                        PriceObservationRow.source == "myp",
                        PriceObservationRow.observed_at >= cutoff,
                    )
                    .distinct()
                    .subquery()
                )
                from sqlalchemy import String as SAString
                from sqlalchemy import cast as sa_cast

                myp_ext_id = func.concat("myp_", sa_cast(UserCollectionRow.card_id, SAString))
                myp_ext_id_foil = func.concat(
                    "myp_", sa_cast(UserCollectionRow.card_id, SAString), "_foil"
                )
                # Exclude entries that have a recent observation for EITHER normal or foil variant
                stmt = stmt.where(
                    myp_ext_id.notin_(select(recent_myp.c.external_id)),
                    myp_ext_id_foil.notin_(select(recent_myp.c.external_id)),
                )

            stmt = stmt.order_by(UserCollectionRow.id.asc())

            if scan_filter.limit:
                stmt = stmt.limit(scan_filter.limit)

            rows = session.execute(stmt).all()
            return [
                {
                    "entry_id": r.entry_id,
                    "card_id": r.card_id,
                    "name_en": r.name_en,
                    "name_pt": r.name_pt,
                    "set_code": r.set_code,
                    "collector_number": r.collector_number,
                    "extras": r.extras,
                }
                for r in rows
            ]

    # Keep old name as alias for backward compatibility
    get_cards_for_liga_scan = get_cards_for_sweep

    def get_catalog_cards_for_sweep(
        self,
        set_codes: list[str] | None = None,
        max_age_days: int = 7,
        limit: int | None = None,
    ) -> list[dict]:
        """Return catalog cards (cards + source_cards) eligible for price sweeping.

        Queries the cards/source_cards tables instead of user_collection,
        allowing price sweeps for cards not in any user's collection.

        Args:
            set_codes: Only include cards from these set codes (recommended).
            max_age_days: Exclude cards with an MYP price observation newer than N days.
            limit: Max cards to return.

        Returns:
            List of dicts: {card_id, name_en, name_pt, set_code, collector_number, extras}.
        """
        with Session(self.engine) as session:
            stmt = (
                select(
                    CardRow.id.label("card_id"),
                    CardRow.name_en,
                    CardRow.name_pt,
                    CardRow.set_code,
                    CardRow.collector_number,
                    SourceCardRow.external_id,
                )
                .join(SourceCardRow, SourceCardRow.card_id == CardRow.id)
                .where(
                    CardRow.game == "magic",
                )
            )

            if set_codes:
                stmt = stmt.where(CardRow.set_code.in_(set_codes))

            if max_age_days is not None:
                cutoff = date.today() - timedelta(days=max_age_days)
                recent_myp = (
                    select(PriceObservationRow.external_id)
                    .where(
                        PriceObservationRow.source == "myp",
                        PriceObservationRow.observed_at >= cutoff,
                    )
                    .distinct()
                    .subquery()
                )
                from sqlalchemy import String as SAString
                from sqlalchemy import cast as sa_cast

                myp_ext_id = func.concat("myp_", sa_cast(CardRow.id, SAString))
                stmt = stmt.where(
                    myp_ext_id.notin_(select(recent_myp.c.external_id)),
                )

            stmt = stmt.order_by(CardRow.id.asc())

            if limit:
                stmt = stmt.limit(limit)

            rows = session.execute(stmt).all()
            return [
                {
                    "card_id": r.card_id,
                    "name_en": r.name_en,
                    "name_pt": r.name_pt,
                    "set_code": r.set_code,
                    "collector_number": r.collector_number,
                    "extras": None,
                }
                for r in rows
            ]

    # Keep old name as alias for backward compatibility
    get_catalog_cards_for_liga_scan = get_catalog_cards_for_sweep

    # ── Exchange Rates ──────────────────────────────────────────

    def upsert_exchange_rate(self, rate: ExchangeRate) -> None:
        """Insert or update an exchange rate by rate_date."""
        with Session(self.engine) as session:
            stmt = (
                dialect_insert(self.engine, ExchangeRateRow)
                .values(
                    rate_date=rate.rate_date,
                    from_currency=rate.from_currency,
                    to_currency=rate.to_currency,
                    rate=rate.rate,
                    source=rate.source,
                )
                .on_conflict_do_update(
                    index_elements=["rate_date"],
                    set_={
                        "rate": rate.rate,
                        "from_currency": rate.from_currency,
                        "to_currency": rate.to_currency,
                        "source": rate.source,
                    },
                )
            )
            session.execute(stmt)
            session.commit()

    def get_exchange_rate(self, rate_date: date) -> ExchangeRateRow | None:
        """Get an exchange rate for an exact date."""
        with Session(self.engine) as session:
            return session.execute(
                select(ExchangeRateRow).where(ExchangeRateRow.rate_date == rate_date)
            ).scalar_one_or_none()

    def get_closest_rate(
        self, target_date: date, *, max_gap_days: int = 7
    ) -> ExchangeRateRow | None:
        """Get the closest exchange rate within *max_gap_days* of target_date.

        Looks on or before target_date first. If none found within the gap,
        looks after target_date (for dates before the earliest stored rate).
        Returns None if no rate exists within the gap in either direction.
        """
        with Session(self.engine) as session:
            # Try on or before target_date
            row = session.execute(
                select(ExchangeRateRow)
                .where(ExchangeRateRow.rate_date <= target_date)
                .order_by(ExchangeRateRow.rate_date.desc())
                .limit(1)
            ).scalar_one_or_none()

            if row is not None:
                gap = (target_date - row.rate_date).days
                if gap <= max_gap_days:
                    # Detach from session before returning
                    session.expunge(row)
                    return row

            # Try after target_date (within max_gap_days)
            upper_bound = target_date + timedelta(days=max_gap_days)
            row = session.execute(
                select(ExchangeRateRow)
                .where(
                    ExchangeRateRow.rate_date > target_date,
                    ExchangeRateRow.rate_date <= upper_bound,
                )
                .order_by(ExchangeRateRow.rate_date.asc())
                .limit(1)
            ).scalar_one_or_none()

            if row is not None:
                session.expunge(row)
            return row

    def get_latest_rate(self) -> ExchangeRateRow | None:
        """Get the most recent exchange rate."""
        with Session(self.engine) as session:
            return session.execute(
                select(ExchangeRateRow).order_by(ExchangeRateRow.rate_date.desc()).limit(1)
            ).scalar_one_or_none()

    def get_rate_history(self, days: int = 30) -> list[ExchangeRateRow]:
        """Get exchange rates for the last N days."""
        cutoff = date.today() - timedelta(days=days)
        with Session(self.engine) as session:
            return list(
                session.execute(
                    select(ExchangeRateRow)
                    .where(ExchangeRateRow.rate_date >= cutoff)
                    .order_by(ExchangeRateRow.rate_date.desc())
                )
                .scalars()
                .all()
            )

    def bulk_upsert_rates(self, rates: list[ExchangeRate]) -> None:
        """Bulk insert or update exchange rates."""
        for rate in rates:
            self.upsert_exchange_rate(rate)

    # ── Users ───────────────────────────────────────────────────────

    def create_user(
        self,
        email: str,
        display_name: str | None = None,
        auth_provider: str = "email",
        provider_id: str | None = None,
        password_hash: str | None = None,
    ) -> UserRow:
        """Create a new user. Returns the created UserRow."""
        with Session(self.engine) as session:
            user = UserRow(
                email=email,
                display_name=display_name,
                auth_provider=auth_provider,
                provider_id=provider_id,
                password_hash=password_hash,
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            # Expunge so the object is usable outside the session
            session.expunge(user)
            return user

    def get_user_by_id(self, user_id: int) -> UserRow | None:
        """Get a user by ID."""
        with Session(self.engine) as session:
            user = session.execute(
                select(UserRow).where(UserRow.id == user_id)
            ).scalar_one_or_none()
            if user:
                session.expunge(user)
            return user

    def get_user_by_email(self, email: str) -> UserRow | None:
        """Get a user by email address."""
        with Session(self.engine) as session:
            user = session.execute(
                select(UserRow).where(UserRow.email == email)
            ).scalar_one_or_none()
            if user:
                session.expunge(user)
            return user

    def get_user_by_provider(self, provider: str, provider_id: str) -> UserRow | None:
        """Get a user by OAuth provider and provider ID."""
        with Session(self.engine) as session:
            user = session.execute(
                select(UserRow).where(
                    UserRow.auth_provider == provider,
                    UserRow.provider_id == provider_id,
                )
            ).scalar_one_or_none()
            if user:
                session.expunge(user)
            return user

    def update_user(self, user_id: int, **kwargs) -> UserRow | None:
        """Update a user with the given fields. Returns updated UserRow or None."""
        with Session(self.engine) as session:
            user = session.execute(
                select(UserRow).where(UserRow.id == user_id)
            ).scalar_one_or_none()
            if user is None:
                return None
            for key, value in kwargs.items():
                if hasattr(user, key):
                    setattr(user, key, value)
            session.commit()
            session.refresh(user)
            session.expunge(user)
            return user

    def reset_user_password(
        self,
        email: str,
        password_hash: str,
        expires_at,
    ):
        """Reset a user's password by email.

        Looks up the user by email, sets the new password hash and
        expiration timestamp.  Returns the updated UserRow.

        Raises ValueError if the user is not found.
        """
        user = self.get_user_by_email(email)
        if user is None:
            raise ValueError(f"User not found: {email}")
        updated = self.update_user(
            user.id,
            password_hash=password_hash,
            password_expires_at=expires_at,
        )
        return updated

    def migrate_collection_user(self, old_user_id: str, new_user_id: str) -> int:
        """Migrate collection entries from old_user_id to new_user_id.

        Returns the number of rows updated.
        """
        from sqlalchemy import update

        with Session(self.engine) as session:
            result = session.execute(
                update(UserCollectionRow)
                .where(UserCollectionRow.user_id == old_user_id)
                .values(user_id=new_user_id)
            )
            session.commit()
            return result.rowcount

    # --- Deck methods ---

    def create_deck(self, user_id: str, name: str, description: str | None = None) -> DeckRow:
        """Create a new deck and return it."""
        with Session(self.engine) as session:
            deck = DeckRow(user_id=user_id, name=name, description=description)
            session.add(deck)
            session.commit()
            session.refresh(deck)
            session.expunge(deck)
            return deck

    def update_deck(
        self,
        deck_id: int,
        *,
        name: str | None = None,
        description: str | None = None,
    ) -> DeckRow | None:
        """Update a deck's name and/or description. Returns updated deck or None."""
        with Session(self.engine) as session:
            deck = session.execute(
                select(DeckRow).where(DeckRow.id == deck_id)
            ).scalar_one_or_none()
            if not deck:
                return None
            if name is not None:
                deck.name = name
            if description is not None:
                deck.description = description
            session.commit()
            session.refresh(deck)
            session.expunge(deck)
            return deck

    def add_deck_cards(self, deck_id: int, cards: list[dict]) -> int:
        """Bulk insert cards into a deck. Returns the count inserted."""
        if not cards:
            return 0
        with Session(self.engine) as session:
            rows = []
            for c in cards:
                rows.append(
                    DeckCardRow(
                        deck_id=deck_id,
                        name_en=c["name_en"],
                        set_code=c.get("set_code"),
                        collector_number=c.get("collector_number"),
                        quantity=c.get("quantity", 1),
                        card_id=c.get("card_id"),
                    )
                )
            session.add_all(rows)
            session.commit()
            return len(rows)

    def get_deck(self, deck_id: int) -> DeckRow | None:
        """Get a single deck by ID."""
        with Session(self.engine) as session:
            deck = session.execute(
                select(DeckRow).where(DeckRow.id == deck_id)
            ).scalar_one_or_none()
            if deck:
                session.expunge(deck)
            return deck

    def list_decks(self, user_id: str) -> list[DeckRow]:
        """List all decks for a user, newest first."""
        with Session(self.engine) as session:
            rows = (
                session.execute(
                    select(DeckRow)
                    .where(DeckRow.user_id == user_id)
                    .order_by(DeckRow.created_at.desc())
                )
                .scalars()
                .all()
            )
            for r in rows:
                session.expunge(r)
            return list(rows)

    def delete_deck(self, deck_id: int, user_id: str) -> bool:
        """Delete a deck and its cards. Only if user_id matches.

        Returns True if the deck was deleted, False otherwise.
        """
        with Session(self.engine) as session:
            deck = session.execute(
                select(DeckRow).where(DeckRow.id == deck_id, DeckRow.user_id == user_id)
            ).scalar_one_or_none()
            if not deck:
                return False
            # Delete cards first
            session.query(DeckCardRow).filter(DeckCardRow.deck_id == deck_id).delete()
            session.delete(deck)
            session.commit()
            return True

    def get_deck_cards(self, deck_id: int) -> list[DeckCardRow]:
        """Get all cards for a deck."""
        with Session(self.engine) as session:
            rows = (
                session.execute(select(DeckCardRow).where(DeckCardRow.deck_id == deck_id))
                .scalars()
                .all()
            )
            for r in rows:
                session.expunge(r)
            return list(rows)

    def get_deck_cards_with_ownership(self, deck_id: int, user_id: str) -> list[dict]:
        """Get deck cards with ownership info from user_collection.

        Uses 3-tier matching:
        (a) card_id match
        (b) set_code + collector_number match
        (c) name_en case-insensitive match
        """
        with Session(self.engine) as session:
            deck_cards = (
                session.execute(select(DeckCardRow).where(DeckCardRow.deck_id == deck_id))
                .scalars()
                .all()
            )

            # Pre-load user collection for matching
            collection = (
                session.execute(
                    select(UserCollectionRow).where(UserCollectionRow.user_id == user_id)
                )
                .scalars()
                .all()
            )

            # Build lookup indexes
            by_card_id: dict[int, UserCollectionRow] = {}
            by_set_num: dict[tuple[str, str], UserCollectionRow] = {}
            by_name: dict[str, list[UserCollectionRow]] = {}
            for uc in collection:
                if uc.card_id is not None:
                    by_card_id[uc.card_id] = uc
                if uc.set_code and uc.collector_number:
                    by_set_num[(uc.set_code.lower(), uc.collector_number.lower())] = uc
                if uc.name_en:
                    key = uc.name_en.lower()
                    by_name.setdefault(key, []).append(uc)

            results = []
            for dc in deck_cards:
                match: UserCollectionRow | None = None

                # Tier (a): card_id match
                if dc.card_id is not None and dc.card_id in by_card_id:
                    match = by_card_id[dc.card_id]

                # Tier (b): set_code + collector_number
                if match is None and dc.set_code and dc.collector_number:
                    key = (dc.set_code.lower(), dc.collector_number.lower())
                    if key in by_set_num:
                        match = by_set_num[key]

                # Tier (c): name_en case-insensitive
                if match is None and dc.name_en:
                    candidates = by_name.get(dc.name_en.lower(), [])
                    if len(candidates) == 1:
                        match = candidates[0]

                results.append(
                    {
                        "id": dc.id,
                        "deck_id": dc.deck_id,
                        "name_en": dc.name_en,
                        "set_code": dc.set_code,
                        "collector_number": dc.collector_number,
                        "quantity": dc.quantity,
                        "card_id": dc.card_id,
                        "in_collection": match is not None,
                        "owned_quantity": match.quantity if match else 0,
                        "collection_entry_id": match.id if match else None,
                    }
                )

            return results

    def get_deck_summary(self, deck_id: int, user_id: str) -> dict:
        """Get aggregated deck summary with ownership stats."""
        cards_with_ownership = self.get_deck_cards_with_ownership(deck_id, user_id)
        total_cards = sum(c["quantity"] for c in cards_with_ownership)
        unique_cards = len(cards_with_ownership)
        owned_cards = sum(1 for c in cards_with_ownership if c["in_collection"])
        ownership_pct = round(owned_cards / unique_cards * 100, 2) if unique_cards > 0 else 0.0
        return {
            "total_cards": total_cards,
            "unique_cards": unique_cards,
            "owned_cards": owned_cards,
            "ownership_pct": ownership_pct,
        }

    def link_deck_card(self, deck_card_id: int, card_id: int) -> None:
        """Link a deck card to a canonical card."""
        from sqlalchemy import update

        with Session(self.engine) as session:
            session.execute(
                update(DeckCardRow).where(DeckCardRow.id == deck_card_id).values(card_id=card_id)
            )
            session.commit()

    # --- Legality / ban list methods ---

    def upsert_legalities(self, legalities: list[CardLegality]) -> int:
        """Bulk upsert card legalities. Returns count of rows affected."""
        if not legalities:
            return 0
        with Session(self.engine) as session:
            count = 0
            for leg in legalities:
                stmt = dialect_insert(self.engine, CardLegalityRow).values(
                    card_id=leg.card_id,
                    format=leg.format,
                    status=leg.status,
                    effective_date=leg.effective_date,
                    updated_at=datetime.now(),
                )
                stmt = stmt.on_conflict_do_update(
                    index_elements=["card_id", "format"],
                    set_={
                        "status": stmt.excluded.status,
                        "effective_date": stmt.excluded.effective_date,
                        "updated_at": stmt.excluded.updated_at,
                    },
                )
                session.execute(stmt)
                count += 1
            session.commit()
            return count

    def insert_legality_changes(self, changes: list[LegalityChange]) -> int:
        """Bulk insert legality change history. Returns count inserted."""
        if not changes:
            return 0
        with Session(self.engine) as session:
            rows = [
                LegalityHistoryRow(
                    card_id=c.card_id,
                    format=c.format,
                    old_status=c.old_status,
                    new_status=c.new_status,
                    changed_at=c.changed_at,
                    source=c.source,
                )
                for c in changes
            ]
            session.add_all(rows)
            session.commit()
            return len(rows)

    def get_legalities_by_format(
        self,
        format: str,
        status: str | None = None,
        search: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[dict]:
        """Get legalities for a format, joined with card info."""
        with Session(self.engine) as session:
            stmt = (
                select(
                    CardLegalityRow.card_id,
                    CardLegalityRow.format,
                    CardLegalityRow.status,
                    CardLegalityRow.effective_date,
                    CardRow.name_en,
                    CardRow.name_pt,
                    CardRow.set_code,
                    CardRow.collector_number,
                )
                .join(CardRow, CardRow.id == CardLegalityRow.card_id)
                .where(CardLegalityRow.format == format)
            )
            if status:
                stmt = stmt.where(CardLegalityRow.status == status)
            if search:
                pattern = f"%{search}%"
                stmt = stmt.where(CardRow.name_en.ilike(pattern) | CardRow.name_pt.ilike(pattern))
            stmt = stmt.order_by(CardRow.name_en).offset(offset).limit(limit)
            rows = session.execute(stmt).all()
            return [
                {
                    "card_id": r.card_id,
                    "format": r.format,
                    "status": r.status,
                    "effective_date": r.effective_date,
                    "name_en": r.name_en,
                    "name_pt": r.name_pt,
                    "set_code": r.set_code,
                    "collector_number": r.collector_number,
                }
                for r in rows
            ]

    def get_legalities_for_card(self, card_id: int) -> list[dict]:
        """All format legalities for a given card."""
        with Session(self.engine) as session:
            stmt = (
                select(CardLegalityRow)
                .where(CardLegalityRow.card_id == card_id)
                .order_by(CardLegalityRow.format)
            )
            rows = session.execute(stmt).scalars().all()
            return [
                {
                    "format": r.format,
                    "status": r.status,
                    "effective_date": r.effective_date,
                }
                for r in rows
            ]

    def get_legality_history(
        self,
        card_id: int | None = None,
        format: str | None = None,
        limit: int = 50,
    ) -> list[dict]:
        """Get legality change history with optional filters."""
        with Session(self.engine) as session:
            stmt = select(
                LegalityHistoryRow.card_id,
                LegalityHistoryRow.format,
                LegalityHistoryRow.old_status,
                LegalityHistoryRow.new_status,
                LegalityHistoryRow.changed_at,
                CardRow.name_en,
            ).join(CardRow, CardRow.id == LegalityHistoryRow.card_id)
            if card_id is not None:
                stmt = stmt.where(LegalityHistoryRow.card_id == card_id)
            if format is not None:
                stmt = stmt.where(LegalityHistoryRow.format == format)
            stmt = stmt.order_by(LegalityHistoryRow.changed_at.desc()).limit(limit)
            rows = session.execute(stmt).all()
            return [
                {
                    "card_id": r.card_id,
                    "name_en": r.name_en,
                    "format": r.format,
                    "old_status": r.old_status,
                    "new_status": r.new_status,
                    "changed_at": r.changed_at,
                }
                for r in rows
            ]

    def get_known_formats(self) -> list[str]:
        """Get distinct formats from card_legalities."""
        with Session(self.engine) as session:
            stmt = select(CardLegalityRow.format).distinct().order_by(CardLegalityRow.format)
            return [r[0] for r in session.execute(stmt).all()]

    def get_legalities_for_cards_batch(self, card_ids: list[int]) -> dict[int, list[dict]]:
        """Batch fetch legalities for multiple cards."""
        if not card_ids:
            return {}
        with Session(self.engine) as session:
            stmt = (
                select(CardLegalityRow)
                .where(CardLegalityRow.card_id.in_(card_ids))
                .order_by(CardLegalityRow.card_id, CardLegalityRow.format)
            )
            rows = session.execute(stmt).scalars().all()
            result: dict[int, list[dict]] = {}
            for r in rows:
                result.setdefault(r.card_id, []).append(
                    {
                        "format": r.format,
                        "status": r.status,
                        "effective_date": r.effective_date,
                    }
                )
            return result

    def get_legality_history_paginated(
        self,
        card_id: int | None = None,
        format: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """Get paginated legality change history with date filters and card info."""
        with Session(self.engine) as session:
            base = select(
                LegalityHistoryRow.id,
                LegalityHistoryRow.card_id,
                LegalityHistoryRow.format,
                LegalityHistoryRow.old_status,
                LegalityHistoryRow.new_status,
                LegalityHistoryRow.changed_at,
                LegalityHistoryRow.source,
                CardRow.name_en,
                CardRow.name_pt,
                CardRow.set_code,
                CardRow.collector_number,
            ).join(CardRow, CardRow.id == LegalityHistoryRow.card_id)
            if card_id is not None:
                base = base.where(LegalityHistoryRow.card_id == card_id)
            if format is not None:
                base = base.where(LegalityHistoryRow.format == format)
            if date_from is not None:
                dt_from = datetime.combine(date_from, datetime.min.time())
                base = base.where(LegalityHistoryRow.changed_at >= dt_from)
            if date_to is not None:
                dt_to = datetime.combine(date_to, datetime.max.time())
                base = base.where(LegalityHistoryRow.changed_at <= dt_to)

            # Total count (same filters, no limit/offset)
            count_stmt = select(func.count()).select_from(base.subquery())
            total = session.execute(count_stmt).scalar() or 0

            # Paginated results
            stmt = base.order_by(LegalityHistoryRow.changed_at.desc()).offset(offset).limit(limit)
            rows = session.execute(stmt).all()
            items = [
                {
                    "id": r.id,
                    "card_id": r.card_id,
                    "name_en": r.name_en,
                    "name_pt": r.name_pt,
                    "set_code": r.set_code,
                    "collector_number": r.collector_number,
                    "format": r.format,
                    "old_status": r.old_status,
                    "new_status": r.new_status,
                    "changed_at": r.changed_at,
                    "source": r.source,
                }
                for r in rows
            ]
            return items, total

    def get_card_ban_history(self, card_id: int) -> list[dict]:
        """Get all legality history for a specific card (all formats)."""
        with Session(self.engine) as session:
            stmt = (
                select(LegalityHistoryRow)
                .where(LegalityHistoryRow.card_id == card_id)
                .order_by(LegalityHistoryRow.changed_at.desc(), LegalityHistoryRow.format)
            )
            rows = session.execute(stmt).scalars().all()
            return [
                {
                    "id": r.id,
                    "format": r.format,
                    "old_status": r.old_status,
                    "new_status": r.new_status,
                    "changed_at": r.changed_at,
                    "source": r.source,
                }
                for r in rows
            ]

    def get_ban_events_for_impact(self, card_id: int) -> list[dict]:
        """Get ban/unban transition events for impact analysis."""
        ban_statuses = {"banned", "restricted"}
        with Session(self.engine) as session:
            stmt = (
                select(LegalityHistoryRow)
                .where(LegalityHistoryRow.card_id == card_id)
                .where(
                    LegalityHistoryRow.new_status.in_(ban_statuses)
                    | LegalityHistoryRow.old_status.in_(ban_statuses)
                )
                .order_by(LegalityHistoryRow.changed_at.asc())
            )
            rows = session.execute(stmt).scalars().all()
            return [
                {
                    "id": r.id,
                    "format": r.format,
                    "old_status": r.old_status,
                    "new_status": r.new_status,
                    "changed_at": r.changed_at,
                    "source": r.source,
                }
                for r in rows
            ]

    # --- Scheduled scan methods ---

    def _scheduled_scan_to_dict(self, row: ScheduledScanRow) -> dict:
        """Convert a ScheduledScanRow to a plain dict."""
        return {
            "id": row.id,
            "user_id": row.user_id,
            "name": row.name,
            "description": row.description,
            "cron_expression": row.cron_expression,
            "scan_type": row.scan_type,
            "filters_json": row.filters_json,
            "status": row.status,
            "last_run_id": row.last_run_id,
            "last_run_at": row.last_run_at,
            "next_run_at": row.next_run_at,
            "error_count": row.error_count,
            "max_retries": row.max_retries,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }

    def create_scheduled_scan(
        self,
        user_id: str,
        name: str,
        cron_expression: str,
        scan_type: str,
        filters_json: str = "{}",
        description: str | None = None,
        max_retries: int = 3,
    ) -> int:
        """Insert a new scheduled scan and return its ID."""
        with Session(self.engine) as session:
            row = ScheduledScanRow(
                user_id=user_id,
                name=name,
                cron_expression=cron_expression,
                scan_type=scan_type,
                filters_json=filters_json,
                description=description,
                max_retries=max_retries,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return row.id

    def get_scheduled_scan(self, schedule_id: int) -> dict | None:
        """Get a single scheduled scan by ID."""
        with Session(self.engine) as session:
            row = session.execute(
                select(ScheduledScanRow).where(ScheduledScanRow.id == schedule_id)
            ).scalar_one_or_none()
            if row is None:
                return None
            return self._scheduled_scan_to_dict(row)

    def list_scheduled_scans(
        self,
        user_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        """List scheduled scans with optional status filter."""
        with Session(self.engine) as session:
            stmt = select(ScheduledScanRow).order_by(ScheduledScanRow.created_at.desc())
            if user_id is not None:
                stmt = stmt.where(ScheduledScanRow.user_id == user_id)
            if status is not None:
                stmt = stmt.where(ScheduledScanRow.status == status)
            stmt = stmt.offset(offset).limit(limit)
            rows = session.execute(stmt).scalars().all()
            return [self._scheduled_scan_to_dict(r) for r in rows]

    def count_scheduled_scans(self, user_id: str, status: str | None = None) -> int:
        """Count scheduled scans for a user, optionally by status."""
        with Session(self.engine) as session:
            stmt = select(func.count(ScheduledScanRow.id)).where(
                ScheduledScanRow.user_id == user_id
            )
            if status is not None:
                stmt = stmt.where(ScheduledScanRow.status == status)
            return session.execute(stmt).scalar_one()

    def update_scheduled_scan(self, schedule_id: int, **kwargs) -> None:
        """Update fields on a scheduled scan row."""
        from sqlalchemy import update

        with Session(self.engine) as session:
            stmt = (
                update(ScheduledScanRow).where(ScheduledScanRow.id == schedule_id).values(**kwargs)
            )
            session.execute(stmt)
            session.commit()

    def delete_scheduled_scan(self, schedule_id: int) -> bool:
        """Delete a scheduled scan. Returns True if deleted."""
        with Session(self.engine) as session:
            row = session.execute(
                select(ScheduledScanRow).where(ScheduledScanRow.id == schedule_id)
            ).scalar_one_or_none()
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    def get_active_schedules(self) -> list[dict]:
        """Get all schedules with status='active'. Used by scheduler on startup."""
        with Session(self.engine) as session:
            stmt = (
                select(ScheduledScanRow)
                .where(ScheduledScanRow.status == "active")
                .order_by(ScheduledScanRow.id)
            )
            rows = session.execute(stmt).scalars().all()
            return [self._scheduled_scan_to_dict(r) for r in rows]

    def get_admin_user_ids(self) -> list[int]:
        """Return IDs of all users with is_admin=1."""
        with Session(self.engine) as session:
            stmt = select(UserRow.id).where(UserRow.is_admin == 1)
            return list(session.execute(stmt).scalars().all())

    def seed_default_myp_schedules(self, system_user_id: str = "system") -> int:
        """Seed default MYP scheduled scans if none exist.

        Creates up to two schedules:
        - MYP Daily Partial: 3 AM daily, 50 cards, max_age_days=1
        - Admin Daily MYP: 6 AM daily, admin collections, max_age_days=1

        Returns the number of schedules created (0 if already seeded).
        """
        created = 0
        with Session(self.engine) as session:
            # Check if MYP partial schedule already exists
            existing_myp = session.execute(
                select(func.count(ScheduledScanRow.id)).where(
                    ScheduledScanRow.scan_type.in_(["myp_partial", "collection"])
                )
            ).scalar_one()

            if existing_myp == 0:
                defaults = [
                    ScheduledScanRow(
                        user_id=system_user_id,
                        name="MYP Daily Partial",
                        cron_expression="0 3 * * *",
                        scan_type="collection",
                        filters_json=(
                            '{"scan_type": "collection", "limit": 50,'
                            ' "provider": "myp", "max_age_days": 1}'
                        ),
                        status="active",
                    ),
                ]
                session.add_all(defaults)
                created += len(defaults)

            # Check if admin daily schedule already exists
            existing_admin = session.execute(
                select(func.count(ScheduledScanRow.id)).where(
                    ScheduledScanRow.scan_type == "admin_daily_myp"
                )
            ).scalar_one()

            if existing_admin == 0:
                admin_schedule = ScheduledScanRow(
                    user_id=system_user_id,
                    name="Admin Daily MYP",
                    cron_expression="0 6 * * *",
                    scan_type="admin_daily_myp",
                    filters_json='{"provider": "myp", "max_age_days": 1}',
                    status="active",
                )
                session.add(admin_schedule)
                created += 1

            session.commit()
            return created

    # Keep old name as alias for backward compatibility
    seed_default_liga_schedules = seed_default_myp_schedules

    # --- Ban engine (collection) methods ---

    def get_banned_collection_cards(
        self,
        user_id: str,
        format_filter: str | None = None,
        statuses: list[str] | None = None,
    ) -> list[dict]:
        """Get collection cards that are banned/restricted, via single JOIN query.

        Only includes cards with card_id IS NOT NULL (linked cards).
        """
        if statuses is None:
            statuses = ["banned", "restricted"]
        with Session(self.engine) as session:
            stmt = (
                select(
                    UserCollectionRow.id.label("entry_id"),
                    UserCollectionRow.card_id,
                    UserCollectionRow.name_en,
                    UserCollectionRow.name_pt,
                    UserCollectionRow.set_code,
                    UserCollectionRow.collector_number,
                    UserCollectionRow.quantity,
                    CardLegalityRow.format,
                    CardLegalityRow.status,
                    CardLegalityRow.effective_date,
                )
                .join(
                    CardLegalityRow,
                    CardLegalityRow.card_id == UserCollectionRow.card_id,
                )
                .where(
                    UserCollectionRow.user_id == user_id,
                    UserCollectionRow.card_id.isnot(None),
                    CardLegalityRow.status.in_(statuses),
                )
            )
            if format_filter:
                stmt = stmt.where(CardLegalityRow.format == format_filter)
            stmt = stmt.order_by(
                CardLegalityRow.status,
                UserCollectionRow.name_en,
                CardLegalityRow.format,
            )
            rows = session.execute(stmt).all()
            return [
                {
                    "entry_id": r.entry_id,
                    "card_id": r.card_id,
                    "name_en": r.name_en,
                    "name_pt": r.name_pt,
                    "set_code": r.set_code,
                    "collector_number": r.collector_number,
                    "quantity": r.quantity,
                    "format": r.format,
                    "status": r.status,
                    "effective_date": r.effective_date,
                }
                for r in rows
            ]

    def get_collection_ban_summary(self, user_id: str) -> dict:
        """Count distinct banned/restricted cards in the user's collection.

        Returns dict: {"banned_count": int, "restricted_count": int}
        """
        with Session(self.engine) as session:
            stmt = (
                select(
                    CardLegalityRow.status,
                    func.count(func.distinct(UserCollectionRow.card_id)),
                )
                .join(
                    CardLegalityRow,
                    CardLegalityRow.card_id == UserCollectionRow.card_id,
                )
                .where(
                    UserCollectionRow.user_id == user_id,
                    UserCollectionRow.card_id.isnot(None),
                    CardLegalityRow.status.in_(["banned", "restricted"]),
                )
                .group_by(CardLegalityRow.status)
            )
            rows = session.execute(stmt).all()
            result = {"banned_count": 0, "restricted_count": 0}
            for status, count in rows:
                if status == "banned":
                    result["banned_count"] = count
                elif status == "restricted":
                    result["restricted_count"] = count
            return result

    def get_card_legalities_with_history(self, card_id: int, days: int = 30) -> list[dict]:
        """Fetch all legalities for a card, enriched with recent change info.

        LEFT JOINs legality_history to detect changes within the last N days.
        """
        cutoff = datetime.now() - timedelta(days=days)
        with Session(self.engine) as session:
            # Subquery: most recent change per (card_id, format)
            recent_change = (
                select(
                    LegalityHistoryRow.format,
                    LegalityHistoryRow.old_status,
                    LegalityHistoryRow.changed_at,
                )
                .where(
                    LegalityHistoryRow.card_id == card_id,
                    LegalityHistoryRow.changed_at >= cutoff,
                )
                .order_by(LegalityHistoryRow.changed_at.desc())
                .subquery()
            )

            stmt = (
                select(
                    CardLegalityRow.format,
                    CardLegalityRow.status,
                    CardLegalityRow.effective_date,
                    recent_change.c.changed_at.label("change_date"),
                    recent_change.c.old_status.label("old_status"),
                )
                .outerjoin(
                    recent_change,
                    CardLegalityRow.format == recent_change.c.format,
                )
                .where(CardLegalityRow.card_id == card_id)
                .order_by(CardLegalityRow.format)
            )
            rows = session.execute(stmt).all()
            return [
                {
                    "format": r.format,
                    "status": r.status,
                    "effective_date": r.effective_date,
                    "recently_changed": r.change_date is not None,
                    "change_date": r.change_date,
                    "old_status": r.old_status,
                }
                for r in rows
            ]

    # ── Price Coverage ─────────────────────────────────────────

    def get_price_coverage_stats(self, user_id: str, stale_days: int = 7) -> dict:
        """Count cards with/without/stale prices for a user's collection."""
        cutoff = date.today() - timedelta(days=stale_days)
        with Session(self.engine) as session:
            # Total entries with card_id
            total_cards = (
                session.execute(
                    select(func.count())
                    .select_from(UserCollectionRow)
                    .where(
                        UserCollectionRow.user_id == user_id,
                        UserCollectionRow.card_id.isnot(None),
                    )
                ).scalar()
                or 0
            )

            # Unlinked entries (card_id IS NULL)
            unlinked = (
                session.execute(
                    select(func.count())
                    .select_from(UserCollectionRow)
                    .where(
                        UserCollectionRow.user_id == user_id,
                        UserCollectionRow.card_id.is_(None),
                    )
                ).scalar()
                or 0
            )

            # MYP external_ids follow pattern "myp_{card_id}"
            # Use a single query with LEFT JOIN for efficiency
            from sqlalchemy import String as SAString
            from sqlalchemy import cast as sa_cast

            myp_obs_sub = (
                select(
                    PriceObservationRow.external_id,
                    func.max(PriceObservationRow.observed_at).label("latest"),
                )
                .where(PriceObservationRow.source == "myp")
                .group_by(PriceObservationRow.external_id)
                .subquery()
            )

            myp_ext = func.concat("myp_", sa_cast(UserCollectionRow.card_id, SAString))

            rows = session.execute(
                select(
                    UserCollectionRow.id,
                    myp_obs_sub.c.latest,
                )
                .outerjoin(
                    myp_obs_sub,
                    myp_obs_sub.c.external_id == myp_ext,
                )
                .where(
                    UserCollectionRow.user_id == user_id,
                    UserCollectionRow.card_id.isnot(None),
                )
            ).all()

            priced = 0
            stale = 0
            missing = 0

            for row in rows:
                latest_obs = row.latest
                if latest_obs is None:
                    missing += 1
                elif latest_obs < cutoff:
                    stale += 1
                else:
                    priced += 1

            coverage_pct = (priced / total_cards * 100) if total_cards > 0 else 0.0

            # Last scan: most recent MYP observation timestamp
            last_obs = session.execute(
                select(PriceObservationRow.observed_at)
                .where(PriceObservationRow.source == "myp")
                .order_by(PriceObservationRow.observed_at.desc())
                .limit(1)
            ).scalar_one_or_none()

            last_scan = str(last_obs) if last_obs else None

            return {
                "total_cards": total_cards,
                "liga_priced": priced,
                "liga_stale": stale,
                "liga_missing": missing,
                "unlinked": unlinked,
                "coverage_pct": round(coverage_pct, 1),
                "last_liga_scan": last_scan,
            }

    # Keep old name as alias for backward compatibility
    get_liga_coverage_stats = get_price_coverage_stats

    def get_missing_price_cards(
        self,
        user_id: str,
        stale_days: int = 7,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """Return collection entries missing or with stale prices.

        Returns (list_of_card_dicts, total_count).
        """
        cutoff = date.today() - timedelta(days=stale_days)
        with Session(self.engine) as session:
            from sqlalchemy import String as SAString
            from sqlalchemy import cast as sa_cast

            myp_obs_sub = (
                select(
                    PriceObservationRow.external_id,
                    func.max(PriceObservationRow.observed_at).label("latest"),
                )
                .where(PriceObservationRow.source == "myp")
                .group_by(PriceObservationRow.external_id)
                .subquery()
            )

            myp_ext = func.concat("myp_", sa_cast(UserCollectionRow.card_id, SAString))

            # Get entries where price is missing or stale
            stmt = (
                select(UserCollectionRow)
                .outerjoin(
                    myp_obs_sub,
                    myp_obs_sub.c.external_id == myp_ext,
                )
                .where(
                    UserCollectionRow.user_id == user_id,
                    UserCollectionRow.card_id.isnot(None),
                )
                .where((myp_obs_sub.c.latest.is_(None)) | (myp_obs_sub.c.latest < cutoff))
                .order_by(UserCollectionRow.id.asc())
            )

            all_missing = session.execute(stmt).scalars().all()
            total_count = len(all_missing)
            paginated = all_missing[offset : offset + limit]

            results = []
            for e in paginated:
                results.append(
                    {
                        "id": e.id,
                        "card_id": e.card_id,
                        "set_code": e.set_code,
                        "collector_number": e.collector_number,
                        "name_en": e.name_en,
                        "name_pt": e.name_pt,
                        "set_name_en": e.set_name_en,
                        "quantity": e.quantity,
                        "quality": e.quality,
                        "language": e.language,
                        "rarity": e.rarity,
                        "color": e.color,
                        "extras": e.extras,
                    }
                )

            return results, total_count

    # Keep old name as alias for backward compatibility
    get_liga_missing_cards = get_missing_price_cards

    def get_recently_changed_card_ids(self, user_id: str, days: int = 7) -> set[int]:
        """Find card_ids in the user's collection that had legality changes recently.

        Returns a set for O(1) lookup.
        """
        cutoff = datetime.now() - timedelta(days=days)
        with Session(self.engine) as session:
            stmt = (
                select(func.distinct(UserCollectionRow.card_id))
                .join(
                    LegalityHistoryRow,
                    LegalityHistoryRow.card_id == UserCollectionRow.card_id,
                )
                .where(
                    UserCollectionRow.user_id == user_id,
                    UserCollectionRow.card_id.isnot(None),
                    LegalityHistoryRow.changed_at >= cutoff,
                )
            )
            rows = session.execute(stmt).all()
            return {r[0] for r in rows}

    # --- Credit system methods ---

    def get_credit_balance(self, user_id: int) -> CreditBalanceRow | None:
        """Get the credit balance row for a user, or None if not yet created."""
        with Session(self.engine) as session:
            row = session.execute(
                select(CreditBalanceRow).where(CreditBalanceRow.user_id == user_id)
            ).scalar_one_or_none()
            if row:
                session.expunge(row)
            return row

    def ensure_credit_balance(self, user_id: int) -> CreditBalanceRow:
        """Get or create a credit balance row for a user (default balance=0)."""
        with Session(self.engine) as session:
            row = session.execute(
                select(CreditBalanceRow).where(CreditBalanceRow.user_id == user_id)
            ).scalar_one_or_none()
            if row is None:
                row = CreditBalanceRow(user_id=user_id, balance=0)
                session.add(row)
                session.commit()
                session.refresh(row)
            session.expunge(row)
            return row

    def update_credit_balance(
        self,
        user_id: int,
        delta: int,
        reason: str,
        reference_id: str | None = None,
    ) -> CreditBalanceRow:
        """Update a user's credit balance by delta and log a transaction.

        Args:
            user_id: The user whose balance to update.
            delta: Amount to add (positive) or subtract (negative).
            reason: Transaction reason (e.g. "card_refresh", "bonus_claim").
            reference_id: Optional reference (e.g. card ID, scan ID).

        Returns:
            The updated CreditBalanceRow.

        Raises:
            ValueError: If the resulting balance would be negative.
        """
        with Session(self.engine) as session:
            row = session.execute(
                select(CreditBalanceRow).where(CreditBalanceRow.user_id == user_id)
            ).scalar_one_or_none()
            if row is None:
                row = CreditBalanceRow(user_id=user_id, balance=0)
                session.add(row)
                session.flush()

            new_balance = row.balance + delta
            if new_balance < 0:
                raise ValueError(f"Insufficient credits: balance={row.balance}, delta={delta}")

            row.balance = new_balance
            tx = CreditTransactionRow(
                user_id=user_id,
                amount=delta,
                reason=reason,
                reference_id=reference_id,
            )
            session.add(tx)
            session.commit()
            session.refresh(row)
            session.expunge(row)
            return row

    def get_credit_transactions(
        self, user_id: int, limit: int = 50, offset: int = 0
    ) -> list[CreditTransactionRow]:
        """Get credit transactions for a user, newest first."""
        with Session(self.engine) as session:
            stmt = (
                select(CreditTransactionRow)
                .where(CreditTransactionRow.user_id == user_id)
                .order_by(CreditTransactionRow.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            rows = session.execute(stmt).scalars().all()
            for r in rows:
                session.expunge(r)
            return list(rows)

    def update_last_bonus_at(self, user_id: int, timestamp: datetime) -> None:
        """Update last_bonus_at on a user's credit balance row."""
        with Session(self.engine) as session:
            row = session.execute(
                select(CreditBalanceRow).where(CreditBalanceRow.user_id == user_id)
            ).scalar_one_or_none()
            if row is not None:
                row.last_bonus_at = timestamp
                session.commit()

    def update_last_monthly_grant_at(self, user_id: int, timestamp: datetime) -> None:
        """Update last_monthly_grant_at on a user's credit balance row."""
        with Session(self.engine) as session:
            row = session.execute(
                select(CreditBalanceRow).where(CreditBalanceRow.user_id == user_id)
            ).scalar_one_or_none()
            if row is not None:
                row.last_monthly_grant_at = timestamp
                session.commit()

    # --- Admin methods ---

    def list_users_with_balances(self, limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
        """Return all users joined with credit_balances, plus total count.

        Each dict: {id, email, display_name, is_admin, is_active,
                    credit_balance, created_at}
        Uses LEFT JOIN so users without a credit_balances row get balance=0.
        """
        with Session(self.engine) as session:
            # Total count
            total = session.execute(select(func.count()).select_from(UserRow)).scalar() or 0

            # LEFT JOIN users with credit_balances
            stmt = (
                select(
                    UserRow.id,
                    UserRow.email,
                    UserRow.display_name,
                    UserRow.is_admin,
                    UserRow.is_active,
                    func.coalesce(CreditBalanceRow.balance, 0).label("credit_balance"),
                    UserRow.created_at,
                )
                .outerjoin(CreditBalanceRow, UserRow.id == CreditBalanceRow.user_id)
                .order_by(UserRow.id)
                .limit(limit)
                .offset(offset)
            )
            rows = session.execute(stmt).all()
            users = [
                {
                    "id": r.id,
                    "email": r.email,
                    "display_name": r.display_name,
                    "is_admin": bool(r.is_admin),
                    "is_active": bool(r.is_active),
                    "credit_balance": r.credit_balance,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]
            return users, total

    def get_platform_stats(self) -> dict:
        """Aggregate stats for the admin dashboard.

        Returns: total_users, active_users, admin_users,
        total_credits_in_circulation (sum of balances),
        total_credits_granted (sum of positive transactions),
        total_credits_spent (sum of negative transactions),
        total_collection_entries (count of collection_entries),
        total_scans (count of scan_runs).
        """
        with Session(self.engine) as session:
            total_users = session.execute(select(func.count()).select_from(UserRow)).scalar() or 0

            active_users = (
                session.execute(
                    select(func.count()).select_from(UserRow).where(UserRow.is_active == 1)
                ).scalar()
                or 0
            )

            admin_users = (
                session.execute(
                    select(func.count()).select_from(UserRow).where(UserRow.is_admin == 1)
                ).scalar()
                or 0
            )

            total_credits_in_circulation = (
                session.execute(
                    select(func.coalesce(func.sum(CreditBalanceRow.balance), 0))
                ).scalar()
                or 0
            )

            total_credits_granted = (
                session.execute(
                    select(func.coalesce(func.sum(CreditTransactionRow.amount), 0)).where(
                        CreditTransactionRow.amount > 0
                    )
                ).scalar()
                or 0
            )

            total_credits_spent = (
                session.execute(
                    select(func.coalesce(func.sum(func.abs(CreditTransactionRow.amount)), 0)).where(
                        CreditTransactionRow.amount < 0
                    )
                ).scalar()
                or 0
            )

            total_collection_entries = (
                session.execute(select(func.count()).select_from(UserCollectionRow)).scalar() or 0
            )

            total_scans = (
                session.execute(select(func.count()).select_from(ScanRunRow)).scalar() or 0
            )

            return {
                "total_users": total_users,
                "active_users": active_users,
                "admin_users": admin_users,
                "total_credits_in_circulation": total_credits_in_circulation,
                "total_credits_granted": total_credits_granted,
                "total_credits_spent": total_credits_spent,
                "total_collection_entries": total_collection_entries,
                "total_scans": total_scans,
            }

    def get_db_stats(self) -> dict:
        """Return table row counts and last-sync timestamps for admin dashboard.

        Counts: cards, user_collection, price_observations, source_cards,
        decks, wishlists.
        Last sync: latest price_observation timestamp, latest legality_history timestamp.
        """
        with Session(self.engine) as session:
            cards_count = session.execute(select(func.count()).select_from(CardRow)).scalar() or 0
            collection_count = (
                session.execute(select(func.count()).select_from(UserCollectionRow)).scalar() or 0
            )
            observations_count = (
                session.execute(select(func.count()).select_from(PriceObservationRow)).scalar() or 0
            )
            source_cards_count = (
                session.execute(select(func.count()).select_from(SourceCardRow)).scalar() or 0
            )
            decks_count = session.execute(select(func.count()).select_from(DeckRow)).scalar() or 0
            wishlists_count = (
                session.execute(select(func.count()).select_from(WishlistRow)).scalar() or 0
            )

            # Last sync timestamps
            latest_price_obs = session.execute(
                select(func.max(PriceObservationRow.observed_at))
            ).scalar()
            latest_legality = session.execute(
                select(func.max(LegalityHistoryRow.changed_at))
            ).scalar()

            return {
                "table_counts": {
                    "cards": cards_count,
                    "user_collection": collection_count,
                    "price_observations": observations_count,
                    "source_cards": source_cards_count,
                    "decks": decks_count,
                    "wishlists": wishlists_count,
                },
                "last_sync": {
                    "latest_price_observation": (
                        latest_price_obs.isoformat() if latest_price_obs else None
                    ),
                    "latest_legality_history": (
                        latest_legality.isoformat() if latest_legality else None
                    ),
                },
            }

    # ── Marketplace / Trading ────────────────────────────────────────────

    def get_shared_collection(self, user_id: int) -> SharedCollectionRow | None:
        """Get the shared collection row for a user, or None."""
        with Session(self.engine) as session:
            row = session.execute(
                select(SharedCollectionRow).where(SharedCollectionRow.user_id == user_id)
            ).scalar_one_or_none()
            if row:
                session.expunge(row)
            return row

    def set_sharing(self, user_id: int, is_shared: bool) -> SharedCollectionRow:
        """Enable or disable sharing for a user's collection.

        Creates the row on first call, auto-generating a unique share_code.
        Returns the updated SharedCollectionRow.
        """
        import secrets

        with Session(self.engine) as session:
            row = session.execute(
                select(SharedCollectionRow).where(SharedCollectionRow.user_id == user_id)
            ).scalar_one_or_none()

            now = datetime.now()

            if row is None:
                share_code = secrets.token_urlsafe(12)[:16]
                row = SharedCollectionRow(
                    user_id=user_id,
                    is_shared=1 if is_shared else 0,
                    share_code=share_code,
                    shared_at=now if is_shared else None,
                )
                session.add(row)
            else:
                row.is_shared = 1 if is_shared else 0
                if is_shared and row.shared_at is None:
                    row.shared_at = now

            session.commit()
            session.refresh(row)
            session.expunge(row)
            return row

    def list_shared_collections(self, limit: int = 50, offset: int = 0) -> list[dict]:
        """List publicly shared collections (anonymized — no user_id or email).

        Returns dicts with: id, share_code, shared_at, updated_at.
        Only rows with is_shared=1 are returned.
        """
        with Session(self.engine) as session:
            stmt = (
                select(SharedCollectionRow)
                .where(SharedCollectionRow.is_shared == 1)
                .order_by(SharedCollectionRow.shared_at.desc())
                .limit(limit)
                .offset(offset)
            )
            rows = session.execute(stmt).scalars().all()
            return [
                {
                    "id": r.id,
                    "share_code": r.share_code,
                    "shared_at": r.shared_at.isoformat() if r.shared_at else None,
                    "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                }
                for r in rows
            ]

    def get_shared_collection_by_code(self, share_code: str) -> SharedCollectionRow | None:
        """Look up a shared collection by its share_code."""
        with Session(self.engine) as session:
            row = session.execute(
                select(SharedCollectionRow).where(
                    SharedCollectionRow.share_code == share_code,
                    SharedCollectionRow.is_shared == 1,
                )
            ).scalar_one_or_none()
            if row:
                session.expunge(row)
            return row

    def get_shared_collection_stats(self, user_id: int) -> dict:
        """Return collection stats for a shared collection owner.

        Returns dict with total_cards (int) and sets (list[str]).
        """
        with Session(self.engine) as session:
            total = (
                session.execute(
                    select(func.coalesce(func.sum(UserCollectionRow.quantity), 0)).where(
                        UserCollectionRow.user_id == str(user_id)
                    )
                ).scalar()
                or 0
            )

            set_rows = (
                session.execute(
                    select(UserCollectionRow.set_code)
                    .where(UserCollectionRow.user_id == str(user_id))
                    .group_by(UserCollectionRow.set_code)
                    .order_by(UserCollectionRow.set_code)
                )
                .scalars()
                .all()
            )

            return {
                "total_cards": int(total),
                "sets": list(set_rows),
            }

    def create_trade_interest(
        self,
        buyer_user_id: int,
        seller_user_id: int,
        collection_entry_id: int,
        message: str | None = None,
        estimated_fee: int = 2,
        card_price_at_interest: Decimal | None = None,
    ) -> TradeInterestRow:
        """Create a new trade interest. Returns the created row."""
        with Session(self.engine) as session:
            row = TradeInterestRow(
                buyer_user_id=buyer_user_id,
                seller_user_id=seller_user_id,
                collection_entry_id=collection_entry_id,
                message=message,
                estimated_fee=estimated_fee,
                card_price_at_interest=card_price_at_interest,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            session.expunge(row)
            return row

    def get_trade_interest(self, trade_interest_id: int) -> TradeInterestRow | None:
        """Get a trade interest by ID."""
        with Session(self.engine) as session:
            row = session.execute(
                select(TradeInterestRow).where(TradeInterestRow.id == trade_interest_id)
            ).scalar_one_or_none()
            if row:
                session.expunge(row)
            return row

    def update_trade_interest_status(
        self, trade_interest_id: int, status: str
    ) -> TradeInterestRow | None:
        """Update the status of a trade interest. Returns updated row or None."""
        valid_statuses = {"pending", "accepted", "rejected", "completed", "cancelled"}
        if status not in valid_statuses:
            raise ValueError(f"Invalid trade interest status: {status}")

        with Session(self.engine) as session:
            row = session.execute(
                select(TradeInterestRow).where(TradeInterestRow.id == trade_interest_id)
            ).scalar_one_or_none()
            if row is None:
                return None
            row.status = status
            session.commit()
            session.refresh(row)
            session.expunge(row)
            return row

    def get_user_trades(
        self, user_id: int, limit: int = 50, offset: int = 0
    ) -> list[TradeInterestRow]:
        """Get trade interests where the user is buyer or seller, newest first."""
        with Session(self.engine) as session:
            stmt = (
                select(TradeInterestRow)
                .where(
                    (TradeInterestRow.buyer_user_id == user_id)
                    | (TradeInterestRow.seller_user_id == user_id)
                )
                .order_by(TradeInterestRow.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            rows = session.execute(stmt).scalars().all()
            for r in rows:
                session.expunge(r)
            return list(rows)

    def create_trade_agreement(self, trade_interest_id: int) -> TradeAgreementRow:
        """Create a trade agreement for an accepted trade interest."""
        with Session(self.engine) as session:
            row = TradeAgreementRow(trade_interest_id=trade_interest_id)
            session.add(row)
            session.commit()
            session.refresh(row)
            session.expunge(row)
            return row

    def get_trade_agreement(self, agreement_id: int) -> TradeAgreementRow | None:
        """Get a trade agreement by ID."""
        with Session(self.engine) as session:
            row = session.execute(
                select(TradeAgreementRow).where(TradeAgreementRow.id == agreement_id)
            ).scalar_one_or_none()
            if row:
                session.expunge(row)
            return row

    def get_trade_agreement_by_interest(self, trade_interest_id: int) -> TradeAgreementRow | None:
        """Get a trade agreement by trade interest ID."""
        with Session(self.engine) as session:
            row = session.execute(
                select(TradeAgreementRow).where(
                    TradeAgreementRow.trade_interest_id == trade_interest_id
                )
            ).scalar_one_or_none()
            if row:
                session.expunge(row)
            return row

    def atomic_confirm_agreement(self, agreement_id: int, field: str) -> bool:
        """Atomically set buyer_confirmed or seller_confirmed to 1.

        Uses UPDATE ... WHERE field=0 to prevent double-confirm race.
        Returns True if the row was updated (i.e. not already confirmed).
        """
        if field not in ("buyer_confirmed", "seller_confirmed"):
            raise ValueError(f"Invalid confirmation field: {field}")

        from sqlalchemy import update

        col = getattr(TradeAgreementRow, field)
        with Session(self.engine) as session:
            result = session.execute(
                update(TradeAgreementRow)
                .where(TradeAgreementRow.id == agreement_id, col == 0)
                .values({field: 1})
            )
            session.commit()
            return result.rowcount > 0

    def update_trade_agreement(self, agreement_id: int, **kwargs) -> TradeAgreementRow | None:
        """Update a trade agreement with the given fields. Returns updated row or None."""
        with Session(self.engine) as session:
            row = session.execute(
                select(TradeAgreementRow).where(TradeAgreementRow.id == agreement_id)
            ).scalar_one_or_none()
            if row is None:
                return None
            for key, value in kwargs.items():
                if hasattr(row, key):
                    setattr(row, key, value)
            session.commit()
            session.refresh(row)
            session.expunge(row)
            return row

    def list_marketplace_entries(
        self,
        limit: int = 20,
        offset: int = 0,
        set_code: str | None = None,
        search: str | None = None,
        exclude_user_id: int | None = None,
        share_code: str | None = None,
    ) -> list[dict]:
        """List cards from shared collections for the marketplace.

        Returns anonymized card data with share_code (no user_id/email).
        Joins shared_collections -> user_collection to get card details.
        """
        from sqlalchemy import String as SAString
        from sqlalchemy import cast as sa_cast

        with Session(self.engine) as session:
            stmt = (
                select(
                    SharedCollectionRow.share_code,
                    UserCollectionRow.id.label("entry_id"),
                    UserCollectionRow.name_en,
                    UserCollectionRow.name_pt,
                    UserCollectionRow.set_code,
                    UserCollectionRow.collector_number,
                    UserCollectionRow.rarity,
                    UserCollectionRow.quantity,
                    UserCollectionRow.card_id,
                )
                .join(
                    UserCollectionRow,
                    sa_cast(SharedCollectionRow.user_id, SAString) == UserCollectionRow.user_id,
                )
                .where(SharedCollectionRow.is_shared == 1)
            )

            if share_code is not None:
                stmt = stmt.where(SharedCollectionRow.share_code == share_code)

            if exclude_user_id is not None:
                stmt = stmt.where(SharedCollectionRow.user_id != exclude_user_id)

            if set_code:
                stmt = stmt.where(UserCollectionRow.set_code == set_code)

            if search:
                pattern = f"%{search}%"
                stmt = stmt.where(
                    UserCollectionRow.name_en.ilike(pattern)
                    | UserCollectionRow.name_pt.ilike(pattern)
                )

            stmt = stmt.order_by(UserCollectionRow.name_en.asc())
            stmt = stmt.limit(limit).offset(offset)

            rows = session.execute(stmt).all()

            # Batch-fetch latest prices for cards that have card_id
            card_ids = [r.card_id for r in rows if r.card_id is not None]
            prices: dict = {}
            if card_ids:
                prices = self.get_latest_prices_batch(card_ids)

            from src.marketplace.fees import calculate_trade_fee

            result = []
            for r in rows:
                price = None
                if r.card_id is not None:
                    obs = prices.get(r.card_id)
                    if obs is not None:
                        price = obs.median_price

                result.append(
                    {
                        "share_code": r.share_code,
                        "entry_id": r.entry_id,
                        "card_name_en": r.name_en or "",
                        "card_name_pt": r.name_pt,
                        "set_code": r.set_code,
                        "collector_number": r.collector_number,
                        "rarity": r.rarity,
                        "quantity": r.quantity,
                        "latest_price": price,
                        "estimated_fee": calculate_trade_fee(price),
                    }
                )
            return result

    # ------------------------------------------------------------------
    # Scan hygiene
    # ------------------------------------------------------------------

    def delete_all_scan_runs(self) -> int:
        """Delete all scan run records. Returns the number of rows deleted."""
        from sqlalchemy import delete

        with Session(self.engine) as session:
            result = session.execute(delete(ScanRunRow))
            session.commit()
            return result.rowcount  # type: ignore[return-value]

    def mark_stale_scans_as_error(self, before: datetime) -> int:
        """Mark running scans started before *before* as error (stale).

        Returns the number of rows updated.
        """
        from sqlalchemy import update

        with Session(self.engine) as session:
            stmt = (
                update(ScanRunRow)
                .where(ScanRunRow.status == "running")
                .where(ScanRunRow.started_at < before)
                .values(
                    status="error",
                    error_summary="Auto-marked: scan was running at startup (stale)",
                    finished_at=datetime.now(),
                )
            )
            result = session.execute(stmt)
            session.commit()
            return result.rowcount  # type: ignore[return-value]

    # ── Portfolio Snapshots ──────────────────────────────────────

    def upsert_portfolio_snapshot(
        self,
        user_id: str,
        snapshot_date: date,
        total_value_brl: Decimal,
        priced_card_count: int,
        total_card_count: int,
    ) -> int:
        """Insert or update a daily portfolio snapshot for a user.

        Returns the row id.
        """
        with Session(self.engine) as session:
            stmt = dialect_insert(self.engine, PortfolioSnapshotRow).values(
                user_id=user_id,
                snapshot_date=snapshot_date,
                total_value_brl=total_value_brl,
                priced_card_count=priced_card_count,
                total_card_count=total_card_count,
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=["user_id", "snapshot_date"],
                set_={
                    "total_value_brl": stmt.excluded.total_value_brl,
                    "priced_card_count": stmt.excluded.priced_card_count,
                    "total_card_count": stmt.excluded.total_card_count,
                },
            )
            result = session.execute(stmt)
            session.commit()
            return result.lastrowid or 0  # type: ignore[return-value]

    def get_portfolio_snapshots(self, user_id: str, days: int = 30) -> list[PortfolioSnapshotRow]:
        """Return portfolio snapshots for a user, ordered by date descending.

        Args:
            user_id: The user ID to query.
            days: Number of days of history to return (default 30).

        Returns:
            List of PortfolioSnapshotRow ordered by snapshot_date DESC.
        """
        cutoff = date.today() - timedelta(days=days)
        with Session(self.engine) as session:
            stmt = (
                select(PortfolioSnapshotRow)
                .where(
                    PortfolioSnapshotRow.user_id == user_id,
                    PortfolioSnapshotRow.snapshot_date >= cutoff,
                )
                .order_by(PortfolioSnapshotRow.snapshot_date.desc())
            )
            return list(session.execute(stmt).scalars().all())

    def get_portfolio_invested_total(self, user_id: str) -> tuple[Decimal, int]:
        """Return (total_invested, count) for entries that have acquisition_price set.

        total_invested = SUM(acquisition_price * quantity).
        """
        with Session(self.engine) as session:
            stmt = select(
                func.sum(UserCollectionRow.acquisition_price * UserCollectionRow.quantity),
                func.count(),
            ).where(
                UserCollectionRow.user_id == user_id,
                UserCollectionRow.acquisition_price.isnot(None),
            )
            row = session.execute(stmt).one()
            total = row[0] or Decimal("0")
            count = row[1] or 0
            return (Decimal(str(total)), count)

    def count_entries_without_acquisition(self, user_id: str) -> int:
        """Count collection entries where acquisition_price IS NULL."""
        with Session(self.engine) as session:
            stmt = (
                select(func.count())
                .select_from(UserCollectionRow)
                .where(
                    UserCollectionRow.user_id == user_id,
                    UserCollectionRow.acquisition_price.is_(None),
                )
            )
            return session.execute(stmt).scalar() or 0

    def get_collection_entries_with_acquisition(self, user_id: str) -> list[UserCollectionRow]:
        """Return collection entries that have acquisition_price set."""
        with Session(self.engine) as session:
            stmt = select(UserCollectionRow).where(
                UserCollectionRow.user_id == user_id,
                UserCollectionRow.acquisition_price.isnot(None),
            )
            rows = list(session.execute(stmt).scalars().all())
            for row in rows:
                session.expunge(row)
            return rows

    def delete_all_price_observations(self, source: str | None = None) -> int:
        """Delete price observations, optionally filtered by source.

        Unlike ``clear_prices_by_source`` in ``cleanup.py``, this method has
        **no** PROTECTED_SOURCES check — the caller is responsible for safety
        gates (e.g. a CLI ``--confirm`` flag).

        Args:
            source: If provided, only delete rows with this source value.
                    If None, delete ALL price observations.

        Returns:
            Number of rows deleted.
        """
        from sqlalchemy import delete

        with Session(self.engine) as session:
            stmt = delete(PriceObservationRow)
            if source is not None:
                stmt = stmt.where(PriceObservationRow.source == source)
            result = session.execute(stmt)
            session.commit()
            return result.rowcount

    # ── Error Logs ───────────────────────────────────────────────────

    def insert_error_log(self, row_dict: dict) -> None:
        """Insert a single error log entry."""
        with Session(self.engine) as session:
            session.add(ErrorLogRow(**row_dict))
            session.commit()

    def list_error_logs(
        self,
        *,
        level: str | None = None,
        module: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """Return paginated error logs with optional filters."""
        with Session(self.engine) as session:
            base = select(ErrorLogRow)
            count_base = select(func.count()).select_from(ErrorLogRow)

            if level:
                base = base.where(ErrorLogRow.level == level)
                count_base = count_base.where(ErrorLogRow.level == level)
            if module:
                base = base.where(ErrorLogRow.module.contains(module))
                count_base = count_base.where(ErrorLogRow.module.contains(module))
            if date_from:
                base = base.where(ErrorLogRow.timestamp >= date_from)
                count_base = count_base.where(ErrorLogRow.timestamp >= date_from)
            if date_to:
                base = base.where(ErrorLogRow.timestamp <= date_to)
                count_base = count_base.where(ErrorLogRow.timestamp <= date_to)

            total = session.execute(count_base).scalar() or 0

            rows = (
                session.execute(
                    base.order_by(ErrorLogRow.timestamp.desc()).limit(limit).offset(offset)
                )
                .scalars()
                .all()
            )

            results = []
            for row in rows:
                results.append(
                    {
                        "id": row.id,
                        "timestamp": row.timestamp,
                        "level": row.level,
                        "error_type": row.error_type,
                        "message": row.message,
                        "traceback": row.traceback,
                        "module": row.module,
                        "function": row.function,
                        "line": row.line,
                        "request_method": row.request_method,
                        "request_path": row.request_path,
                        "request_user_id": row.request_user_id,
                        "request_id": row.request_id,
                        "request_params": row.request_params,
                        "extra": row.extra,
                    }
                )

            return results, total

    def get_error_log(self, error_id: str) -> dict | None:
        """Return a single error log by ID, or None."""
        with Session(self.engine) as session:
            row = session.execute(
                select(ErrorLogRow).where(ErrorLogRow.id == error_id)
            ).scalar_one_or_none()
            if row is None:
                return None
            return {
                "id": row.id,
                "timestamp": row.timestamp,
                "level": row.level,
                "error_type": row.error_type,
                "message": row.message,
                "traceback": row.traceback,
                "module": row.module,
                "function": row.function,
                "line": row.line,
                "request_method": row.request_method,
                "request_path": row.request_path,
                "request_user_id": row.request_user_id,
                "request_id": row.request_id,
                "request_params": row.request_params,
                "extra": row.extra,
            }

    def delete_error_logs_before(self, before: datetime) -> int:
        """Delete error logs older than *before*. Return count deleted."""
        from sqlalchemy import delete

        with Session(self.engine) as session:
            result = session.execute(delete(ErrorLogRow).where(ErrorLogRow.timestamp < before))
            session.commit()
            return result.rowcount

    def delete_error_logs_excess(self, max_entries: int) -> int:
        """Keep only the *max_entries* newest entries. Return count deleted."""
        from sqlalchemy import delete

        with Session(self.engine) as session:
            total = session.execute(select(func.count()).select_from(ErrorLogRow)).scalar() or 0

            if total <= max_entries:
                return 0

            # Find the timestamp of the Nth newest entry
            cutoff_row = session.execute(
                select(ErrorLogRow.timestamp)
                .order_by(ErrorLogRow.timestamp.desc())
                .offset(max_entries - 1)
                .limit(1)
            ).scalar_one()

            result = session.execute(delete(ErrorLogRow).where(ErrorLogRow.timestamp < cutoff_row))
            session.commit()
            return result.rowcount

    # ── Evaluation entries ───────────────────────────────────────────────

    def count_evaluation_entries(self, user_id: int) -> int:
        """Count evaluation entries for a user."""
        with Session(self.engine) as session:
            return (
                session.execute(
                    select(func.count())
                    .select_from(EvaluationEntryRow)
                    .where(EvaluationEntryRow.user_id == user_id)
                ).scalar()
                or 0
            )

    def create_evaluation_entry(
        self,
        user_id: int,
        card_name: str,
        set_code: str | None = None,
        collector_number: str | None = None,
        liga_url: str | None = None,
        source_data_json: str | None = None,
        price_at_add: float | None = None,
        card_id: int | None = None,
    ) -> int:
        """Insert a new evaluation entry. Returns the entry id."""
        row = EvaluationEntryRow(
            user_id=user_id,
            card_name=card_name,
            set_code=set_code,
            collector_number=collector_number,
            liga_url=liga_url,
            source_data_json=source_data_json,
            price_at_add=Decimal(str(price_at_add)) if price_at_add is not None else None,
            card_id=card_id,
        )
        with Session(self.engine) as session:
            session.add(row)
            session.commit()
            return row.id

    def list_evaluation_entries(self, user_id: int) -> list[dict]:
        """List all evaluation entries for a user, newest first."""
        with Session(self.engine) as session:
            rows = (
                session.execute(
                    select(EvaluationEntryRow)
                    .where(EvaluationEntryRow.user_id == user_id)
                    .order_by(EvaluationEntryRow.created_at.desc())
                )
                .scalars()
                .all()
            )
            return [
                {
                    "id": r.id,
                    "user_id": r.user_id,
                    "card_name": r.card_name,
                    "set_code": r.set_code,
                    "collector_number": r.collector_number,
                    "liga_url": r.liga_url,
                    "source_data_json": r.source_data_json,
                    "price_at_add": float(r.price_at_add) if r.price_at_add is not None else None,
                    "card_id": r.card_id,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                }
                for r in rows
            ]

    def get_evaluation_entry(self, entry_id: int) -> dict | None:
        """Get a single evaluation entry by id."""
        with Session(self.engine) as session:
            r = session.get(EvaluationEntryRow, entry_id)
            if r is None:
                return None
            return {
                "id": r.id,
                "user_id": r.user_id,
                "card_name": r.card_name,
                "set_code": r.set_code,
                "collector_number": r.collector_number,
                "liga_url": r.liga_url,
                "source_data_json": r.source_data_json,
                "price_at_add": float(r.price_at_add) if r.price_at_add is not None else None,
                "card_id": r.card_id,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }

    def delete_evaluation_entry(self, entry_id: int) -> bool:
        """Hard-delete an evaluation entry. Returns True if deleted."""
        from sqlalchemy import delete as sa_delete

        with Session(self.engine) as session:
            result = session.execute(
                sa_delete(EvaluationEntryRow).where(EvaluationEntryRow.id == entry_id)
            )
            session.commit()
            return (result.rowcount or 0) > 0

    # ── Audit log methods (F100) ─────────────────────────────────────

    def log_audit(
        self,
        actor_id: int,
        actor_email: str,
        action: str,
        target_type: str | None = None,
        target_id: str | None = None,
        details: dict | None = None,
        ip_address: str | None = None,
    ) -> int:
        """Insert a new audit log entry. Returns the row id."""
        import json

        with Session(self.engine) as session:
            row = AuditLogRow(
                actor_id=actor_id,
                actor_email=actor_email,
                action=action,
                target_type=target_type,
                target_id=target_id,
                details_json=json.dumps(details) if details else None,
                ip_address=ip_address,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return row.id

    def list_audit_logs(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        action: str | None = None,
        actor_id: int | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> tuple[list[dict], int]:
        """Return paginated audit logs with optional filters.

        Returns (list_of_dicts, total_count).
        """
        with Session(self.engine) as session:
            base = select(AuditLogRow)
            count_base = select(func.count()).select_from(AuditLogRow)

            if action:
                base = base.where(AuditLogRow.action == action)
                count_base = count_base.where(AuditLogRow.action == action)
            if actor_id is not None:
                base = base.where(AuditLogRow.actor_id == actor_id)
                count_base = count_base.where(AuditLogRow.actor_id == actor_id)
            if date_from:
                base = base.where(AuditLogRow.timestamp >= date_from)
                count_base = count_base.where(AuditLogRow.timestamp >= date_from)
            if date_to:
                base = base.where(AuditLogRow.timestamp <= date_to)
                count_base = count_base.where(AuditLogRow.timestamp <= date_to)

            total = session.execute(count_base).scalar() or 0

            rows = (
                session.execute(
                    base.order_by(AuditLogRow.timestamp.desc()).limit(limit).offset(offset)
                )
                .scalars()
                .all()
            )

            results = []
            for row in rows:
                results.append(
                    {
                        "id": row.id,
                        "timestamp": row.timestamp.isoformat() if row.timestamp else None,
                        "actor_id": row.actor_id,
                        "actor_email": row.actor_email,
                        "action": row.action,
                        "target_type": row.target_type,
                        "target_id": row.target_id,
                        "details_json": row.details_json,
                        "ip_address": row.ip_address,
                    }
                )

            return results, total

    # --- Wishlist methods (F110) ---

    def add_wishlist_item(
        self,
        user_id: int,
        card_id: int,
        name_en: str,
        name_pt: str | None = None,
        set_code: str | None = None,
        collector_number: str | None = None,
        notes: str | None = None,
        max_price: Decimal | None = None,
        any_version: bool = False,
    ) -> WishlistRow | None:
        """Add a card to the user's wishlist. Returns None if already exists."""
        with Session(self.engine) as session:
            existing = session.execute(
                select(WishlistRow).where(
                    WishlistRow.user_id == user_id,
                    WishlistRow.card_id == card_id,
                )
            ).scalar_one_or_none()
            if existing is not None:
                return None
            row = WishlistRow(
                user_id=user_id,
                card_id=card_id,
                name_en=name_en,
                name_pt=name_pt,
                set_code=set_code,
                collector_number=collector_number,
                notes=notes,
                max_price=max_price,
                any_version=1 if any_version else 0,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return row

    def remove_wishlist_item(self, user_id: int, card_id: int) -> bool:
        """Remove a card from the user's wishlist. Returns True if removed."""
        from sqlalchemy import delete as sa_delete

        with Session(self.engine) as session:
            result = session.execute(
                sa_delete(WishlistRow).where(
                    WishlistRow.user_id == user_id,
                    WishlistRow.card_id == card_id,
                )
            )
            session.commit()
            return (result.rowcount or 0) > 0

    def get_wishlist(
        self,
        user_id: int,
        include_acquired: bool = True,
        acquired_only: bool = False,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[WishlistRow], int]:
        """Return the user's wishlist items and total count."""
        with Session(self.engine) as session:
            query = select(WishlistRow).where(WishlistRow.user_id == user_id)
            if acquired_only:
                query = query.where(WishlistRow.is_acquired == 1)
            elif not include_acquired:
                query = query.where(WishlistRow.is_acquired == 0)
            if search:
                pattern = f"%{search}%"
                query = query.where(
                    WishlistRow.name_en.ilike(pattern) | WishlistRow.name_pt.ilike(pattern)
                )
            total = session.scalar(select(func.count()).select_from(query.subquery()))
            rows = session.scalars(
                query.order_by(WishlistRow.created_at.desc()).limit(limit).offset(offset)
            ).all()
            for row in rows:
                session.expunge(row)
            return list(rows), total or 0

    def mark_wishlist_acquired(self, user_id: int, card_id: int) -> bool:
        """Mark a wishlist item as acquired. Returns True if updated."""
        with Session(self.engine) as session:
            row = session.execute(
                select(WishlistRow).where(
                    WishlistRow.user_id == user_id,
                    WishlistRow.card_id == card_id,
                )
            ).scalar_one_or_none()
            if row is None:
                return False
            row.is_acquired = 1
            row.acquired_at = datetime.now()
            session.commit()
            return True

    def is_in_wishlist(self, user_id: int, card_id: int) -> bool:
        """Check if a card is in the user's wishlist."""
        with Session(self.engine) as session:
            return (
                session.execute(
                    select(WishlistRow.id).where(
                        WishlistRow.user_id == user_id,
                        WishlistRow.card_id == card_id,
                    )
                ).scalar_one_or_none()
                is not None
            )

    def get_wishlist_card_ids(self, user_id: int) -> set[int]:
        """Return set of card_ids in the user's wishlist."""
        with Session(self.engine) as session:
            rows = session.scalars(
                select(WishlistRow.card_id).where(WishlistRow.user_id == user_id)
            ).all()
            return set(rows)

    def get_user_duplicates(
        self,
        user_id: int | str,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """Return collection entries with quantity > 1 and total count."""
        with Session(self.engine) as session:
            base = (
                select(
                    UserCollectionRow.card_id,
                    UserCollectionRow.name_en,
                    UserCollectionRow.name_pt,
                    UserCollectionRow.set_code,
                    UserCollectionRow.collector_number,
                    UserCollectionRow.quantity,
                    UserCollectionRow.quality,
                    CardRow.image_uri,
                    CardRow.rarity,
                )
                .outerjoin(CardRow, UserCollectionRow.card_id == CardRow.id)
                .where(
                    UserCollectionRow.user_id == str(user_id),
                    UserCollectionRow.quantity > 1,
                    UserCollectionRow.card_id.isnot(None),
                )
            )
            total = session.scalar(select(func.count()).select_from(base.subquery()))
            rows = session.execute(
                base.order_by(UserCollectionRow.quantity.desc(), UserCollectionRow.name_en)
                .limit(limit)
                .offset(offset)
            ).all()
            return [
                {
                    "card_id": r.card_id,
                    "name_en": r.name_en,
                    "name_pt": r.name_pt,
                    "set_code": r.set_code,
                    "collector_number": r.collector_number,
                    "quantity": r.quantity,
                    "surplus": r.quantity - 1,
                    "quality": r.quality,
                    "image_uri": r.image_uri,
                    "rarity": r.rarity,
                }
                for r in rows
            ], total or 0

    # --- Liga card URLs (F124) — DEPRECATED, kept for data compat ---

    def upsert_liga_card_url(self, external_id: str, url: str) -> None:
        """Insert or update a stored card URL (deprecated, was Liga-specific).

        Keyed by external_id. Kept for backward compatibility with
        existing data in the liga_card_urls table.
        """
        if not external_id:
            raise ValueError("external_id must not be empty")
        if not url:
            raise ValueError("url must not be empty")
        if len(url) > 1000:
            raise ValueError("url must not exceed 1000 characters")

        with Session(self.engine) as session:
            now = datetime.now()
            stmt = (
                dialect_insert(self.engine, LigaCardUrlRow)
                .values(external_id=external_id, url=url, updated_at=now)
                .on_conflict_do_update(
                    index_elements=["external_id"],
                    set_={"url": url, "updated_at": now},
                )
            )
            session.execute(stmt)
            session.commit()

    def get_liga_card_url(self, external_id: str) -> str | None:
        """Return the stored card URL for external_id, or None (deprecated)."""
        with Session(self.engine) as session:
            return session.execute(
                select(LigaCardUrlRow.url).where(LigaCardUrlRow.external_id == external_id)
            ).scalar_one_or_none()

    def get_user_duplicate_card_ids(self, user_id: int | str) -> dict[int, int]:
        """Return {card_id: surplus_quantity} for cards with quantity > 1."""
        with Session(self.engine) as session:
            rows = session.execute(
                select(UserCollectionRow.card_id, UserCollectionRow.quantity).where(
                    UserCollectionRow.user_id == str(user_id),
                    UserCollectionRow.quantity > 1,
                    UserCollectionRow.card_id.isnot(None),
                )
            ).all()
            return {r.card_id: r.quantity - 1 for r in rows}

    # ── Price Update Requests (F130) ─────────────────────────────

    def create_price_update_request(self, card_id: int, user_id: int) -> PriceUpdateRequestRow:
        """Create a price update request, deduplicating within 24h.

        If a pending request for the same card_id already exists and was
        created within the last 24 hours, return the existing one instead
        of creating a duplicate.
        """
        cutoff = datetime.now() - timedelta(hours=24)
        with Session(self.engine) as session:
            existing = session.execute(
                select(PriceUpdateRequestRow).where(
                    PriceUpdateRequestRow.card_id == card_id,
                    PriceUpdateRequestRow.status == "pending",
                    PriceUpdateRequestRow.requested_at >= cutoff,
                )
            ).scalar_one_or_none()
            if existing:
                session.expunge(existing)
                return existing

            row = PriceUpdateRequestRow(
                card_id=card_id,
                user_id=user_id,
                status="pending",
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            session.expunge(row)
            return row

    def get_pending_price_requests(self, limit: int = 50) -> list[PriceUpdateRequestRow]:
        """Return oldest pending requests with fewer than 3 attempts."""
        with Session(self.engine) as session:
            stmt = (
                select(PriceUpdateRequestRow)
                .where(
                    PriceUpdateRequestRow.status == "pending",
                    PriceUpdateRequestRow.attempts < 3,
                )
                .order_by(PriceUpdateRequestRow.requested_at.asc())
                .limit(limit)
            )
            rows = session.execute(stmt).scalars().all()
            for r in rows:
                session.expunge(r)
            return list(rows)

    def update_price_request_status(
        self,
        request_id: int,
        status: str,
        result_price: Decimal | None = None,
        error_message: str | None = None,
    ) -> None:
        """Update a price request's status and increment its attempt counter."""
        with Session(self.engine) as session:
            row = session.execute(
                select(PriceUpdateRequestRow).where(PriceUpdateRequestRow.id == request_id)
            ).scalar_one_or_none()
            if row is None:
                return
            row.status = status
            row.attempts = row.attempts + 1
            if status in ("completed", "failed"):
                row.processed_at = datetime.now()
            if result_price is not None:
                row.result_price = result_price
            if error_message is not None:
                row.error_message = error_message
            session.commit()

    def get_price_requests(
        self,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[PriceUpdateRequestRow], int]:
        """List price requests with optional status filter. Returns (rows, total)."""
        with Session(self.engine) as session:
            base = select(PriceUpdateRequestRow)
            count_stmt = select(func.count(PriceUpdateRequestRow.id))
            if status is not None:
                base = base.where(PriceUpdateRequestRow.status == status)
                count_stmt = count_stmt.where(PriceUpdateRequestRow.status == status)

            total = session.execute(count_stmt).scalar_one()

            stmt = (
                base.order_by(PriceUpdateRequestRow.requested_at.desc()).offset(offset).limit(limit)
            )
            rows = session.execute(stmt).scalars().all()
            for r in rows:
                session.expunge(r)
            return list(rows), total

    def get_user_price_request_for_card(
        self, user_id: int, card_id: int
    ) -> PriceUpdateRequestRow | None:
        """Get the latest price request for a specific user+card combo."""
        with Session(self.engine) as session:
            row = session.execute(
                select(PriceUpdateRequestRow)
                .where(
                    PriceUpdateRequestRow.user_id == user_id,
                    PriceUpdateRequestRow.card_id == card_id,
                )
                .order_by(PriceUpdateRequestRow.requested_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            if row:
                session.expunge(row)
            return row

    def count_price_requests_by_status(self) -> dict[str, int]:
        """Return request counts grouped by status."""
        with Session(self.engine) as session:
            rows = session.execute(
                select(
                    PriceUpdateRequestRow.status,
                    func.count(PriceUpdateRequestRow.id),
                ).group_by(PriceUpdateRequestRow.status)
            ).all()
            counts = {status: cnt for status, cnt in rows}
            # Ensure all known statuses appear in the result
            for s in ("pending", "processing", "completed", "failed"):
                counts.setdefault(s, 0)
            return counts

    # ── News feed (F166) ──────────────────────────────────────────

    def list_news_items(
        self,
        user_id: int | str,
        *,
        filter: str = "all",
        limit: int = 20,
        offset: int = 0,
        category: str | None = None,
    ) -> list[dict]:
        """Return news items with is_read flag for the given user.

        filter: "all" | "unread" | "read"
        """
        uid = str(user_id)
        with Session(self.engine) as session:
            query = select(
                NewsItemRow,
                UserNewsReadRow.id.label("read_id"),
            ).outerjoin(
                UserNewsReadRow,
                (UserNewsReadRow.news_item_id == NewsItemRow.id) & (UserNewsReadRow.user_id == uid),
            )

            if filter == "unread":
                query = query.where(UserNewsReadRow.id.is_(None))
            elif filter == "read":
                query = query.where(UserNewsReadRow.id.isnot(None))

            if category and category != "all":
                query = query.where(NewsItemRow.category == category)

            query = (
                query.order_by(NewsItemRow.published_at.desc().nullslast())
                .offset(offset)
                .limit(limit)
            )

            rows = session.execute(query).all()
            return [
                {
                    "id": item.id,
                    "title": item.title,
                    "summary": item.summary,
                    "source_url": item.source_url,
                    "source_name": item.source_name,
                    "category": item.category,
                    "image_url": item.image_url,
                    "published_at": item.published_at.isoformat() if item.published_at else None,
                    "fetched_at": item.fetched_at.isoformat() if item.fetched_at else None,
                    "is_read": read_id is not None,
                }
                for item, read_id in rows
            ]

    def count_news_items(
        self,
        user_id: int | str,
        *,
        filter: str = "all",
        category: str | None = None,
    ) -> int:
        """Count news items matching the filter."""
        uid = str(user_id)
        with Session(self.engine) as session:
            query = select(func.count(NewsItemRow.id)).select_from(NewsItemRow)

            if filter in ("unread", "read"):
                query = select(func.count(NewsItemRow.id)).outerjoin(
                    UserNewsReadRow,
                    (UserNewsReadRow.news_item_id == NewsItemRow.id)
                    & (UserNewsReadRow.user_id == uid),
                )
                if filter == "unread":
                    query = query.where(UserNewsReadRow.id.is_(None))
                elif filter == "read":
                    query = query.where(UserNewsReadRow.id.isnot(None))

            if category and category != "all":
                query = query.where(NewsItemRow.category == category)

            return session.scalar(query) or 0

    def mark_news_read(self, user_id: int | str, news_item_id: int) -> None:
        """Mark a news item as read for the given user (idempotent)."""
        uid = str(user_id)
        with Session(self.engine) as session:
            existing = session.scalar(
                select(UserNewsReadRow.id).where(
                    UserNewsReadRow.user_id == uid,
                    UserNewsReadRow.news_item_id == news_item_id,
                )
            )
            if existing is None:
                session.add(
                    UserNewsReadRow(
                        user_id=uid,
                        news_item_id=news_item_id,
                        read_at=datetime.now(),
                    )
                )
                session.commit()

    def mark_news_unread(self, user_id: int | str, news_item_id: int) -> None:
        """Remove the read mark for a news item (idempotent)."""
        uid = str(user_id)
        with Session(self.engine) as session:
            row = session.scalar(
                select(UserNewsReadRow).where(
                    UserNewsReadRow.user_id == uid,
                    UserNewsReadRow.news_item_id == news_item_id,
                )
            )
            if row is not None:
                session.delete(row)
                session.commit()

    def upsert_news_item(self, data: dict) -> bool:
        """Insert a news item if source_url doesn't exist. Return True if new."""
        with Session(self.engine) as session:
            existing = session.scalar(
                select(NewsItemRow.id).where(NewsItemRow.source_url == data["source_url"])
            )
            if existing is not None:
                return False
            session.add(NewsItemRow(**data))
            session.commit()
            return True

    def get_news_status(self) -> dict:
        """Return {total_items, last_fetched_at, newest_published_at} (ISO or None)."""
        with Session(self.engine) as session:
            total, last_fetched_at, newest_published_at = session.execute(
                select(
                    func.count(NewsItemRow.id),
                    func.max(NewsItemRow.fetched_at),
                    func.max(NewsItemRow.published_at),
                )
            ).one()
            return {
                "total_items": total or 0,
                "last_fetched_at": last_fetched_at.isoformat() if last_fetched_at else None,
                "newest_published_at": (
                    newest_published_at.isoformat() if newest_published_at else None
                ),
            }

    # ── Card URL records (deprecated, was Liga F169) ────────────

    def get_all_liga_card_urls(self) -> list[LigaCardUrlRow]:
        """Return all stored card URL records (deprecated)."""
        with Session(self.engine) as session:
            rows = session.execute(select(LigaCardUrlRow)).scalars().all()
            for r in rows:
                session.expunge(r)
            return list(rows)

    def get_card_name_by_liga_external_id(self, external_id: str) -> str | None:
        """Resolve an external_id (liga_{card_id}, myp_{card_id}, etc.) to a card name.

        The external_id encodes our database card_id directly, so we parse it
        and look up cards.name_en. Kept for backward compatibility.
        """
        # Parse card_id from external_id: liga_42 -> 42, myp_42_foil -> 42
        stripped = external_id
        for prefix in ("liga_", "myp_", "manual_"):
            if stripped.startswith(prefix):
                stripped = stripped[len(prefix) :]
                break
        stripped = stripped.removesuffix("_foil")
        try:
            card_id = int(stripped)
        except (ValueError, TypeError):
            return None

        with Session(self.engine) as session:
            return session.execute(
                select(CardRow.name_en).where(CardRow.id == card_id)
            ).scalar_one_or_none()

    def count_unread_news(self, user_id: int | str) -> int:
        """Count unread news items for the given user."""
        uid = str(user_id)
        with Session(self.engine) as session:
            total = session.scalar(select(func.count(NewsItemRow.id))) or 0
            read = (
                session.scalar(
                    select(func.count(UserNewsReadRow.id)).where(UserNewsReadRow.user_id == uid)
                )
                or 0
            )
            return max(total - read, 0)

    def get_collection_duplicates_with_deck_usage(
        self,
        user_id: int | str,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        """Return collection cards where owned qty > needed qty (deck usage).

        needed_qty = max(1, sum of deck_cards.quantity for that card across user decks).
        surplus = owned_qty - needed_qty.
        Only returns cards with surplus > 0.
        Sorted by estimated_value DESC (surplus * latest price).
        """
        from sqlalchemy import case, literal_column

        str_uid = str(user_id)
        with Session(self.engine) as session:
            deck_usage_sq = (
                select(
                    DeckCardRow.card_id,
                    func.sum(DeckCardRow.quantity).label("deck_qty"),
                )
                .join(DeckRow, DeckCardRow.deck_id == DeckRow.id)
                .where(
                    DeckRow.user_id == str_uid,
                    DeckCardRow.card_id.isnot(None),
                )
                .group_by(DeckCardRow.card_id)
                .subquery()
            )

            latest_price_sq = (
                select(
                    SourceCardRow.card_id,
                    func.max(PriceObservationRow.median_price).label("current_price"),
                )
                .join(
                    PriceObservationRow,
                    SourceCardRow.external_id == PriceObservationRow.external_id,
                )
                .where(SourceCardRow.card_id.isnot(None))
                .group_by(SourceCardRow.card_id)
                .subquery()
            )

            surplus_expr = (
                UserCollectionRow.quantity
                - func.coalesce(
                    case(
                        (deck_usage_sq.c.deck_qty > 1, deck_usage_sq.c.deck_qty),
                        else_=literal_column("1"),
                    ),
                    literal_column("1"),
                )
            ).label("surplus")

            base = (
                select(
                    UserCollectionRow.card_id,
                    UserCollectionRow.name_en,
                    UserCollectionRow.name_pt,
                    UserCollectionRow.set_code,
                    UserCollectionRow.collector_number,
                    UserCollectionRow.quantity.label("owned_qty"),
                    func.coalesce(
                        case(
                            (deck_usage_sq.c.deck_qty > 1, deck_usage_sq.c.deck_qty),
                            else_=literal_column("1"),
                        ),
                        literal_column("1"),
                    ).label("needed_qty"),
                    surplus_expr,
                    latest_price_sq.c.current_price,
                    CardRow.image_uri,
                )
                .outerjoin(CardRow, UserCollectionRow.card_id == CardRow.id)
                .outerjoin(deck_usage_sq, UserCollectionRow.card_id == deck_usage_sq.c.card_id)
                .outerjoin(latest_price_sq, UserCollectionRow.card_id == latest_price_sq.c.card_id)
                .where(
                    UserCollectionRow.user_id == str_uid,
                    UserCollectionRow.card_id.isnot(None),
                    UserCollectionRow.quantity > 1,
                )
            )

            base_sq = base.subquery()
            filtered = select(base_sq).where(base_sq.c.surplus > 0)

            total = session.scalar(select(func.count()).select_from(filtered.subquery()))

            est_value = (base_sq.c.surplus * func.coalesce(base_sq.c.current_price, 0)).label(
                "estimated_value"
            )
            rows = session.execute(
                select(base_sq, est_value)
                .where(base_sq.c.surplus > 0)
                .order_by(est_value.desc(), base_sq.c.name_en)
                .limit(limit)
                .offset(offset)
            ).all()

            return [
                {
                    "card_id": r.card_id,
                    "name_en": r.name_en,
                    "name_pt": r.name_pt,
                    "set_code": r.set_code,
                    "collector_number": r.collector_number,
                    "owned_qty": r.owned_qty,
                    "needed_qty": r.needed_qty,
                    "surplus": r.surplus,
                    "current_price": float(r.current_price) if r.current_price else None,
                    "estimated_value": float(r.estimated_value) if r.estimated_value else 0.0,
                    "image_uri": r.image_uri,
                }
                for r in rows
            ], total or 0

    # ------------------------------------------------------------------
    # Game results (F215)
    # ------------------------------------------------------------------

    def save_game_result(self, **kwargs) -> GameResultRow:
        """Save a game result."""
        with Session(self.engine) as session:
            row = GameResultRow(**kwargs)
            session.add(row)
            session.commit()
            session.refresh(row)
            # Detach from session so caller can read attributes freely
            session.expunge(row)
            return row

    def get_game_results(
        self,
        user_id: int,
        game_type: str | None = None,
        deck_id: int | None = None,
        limit: int = 50,
    ) -> list[GameResultRow]:
        """Get game results for a user, optionally filtered."""
        with Session(self.engine) as session:
            stmt = select(GameResultRow).where(GameResultRow.user_id == user_id)
            if game_type is not None:
                stmt = stmt.where(GameResultRow.game_type == game_type)
            if deck_id is not None:
                stmt = stmt.where(
                    or_(
                        GameResultRow.deck_a_id == deck_id,
                        GameResultRow.deck_b_id == deck_id,
                    )
                )
            stmt = stmt.order_by(GameResultRow.played_at.desc()).limit(limit)
            rows = list(session.execute(stmt).scalars().all())
            for r in rows:
                session.expunge(r)
            return rows

    # ------------------------------------------------------------------
    # F219: Bug reports
    # ------------------------------------------------------------------

    def save_bug_report(self, **kwargs) -> GameBugReportRow:
        """Save a game bug report."""
        with Session(self.engine) as session:
            row = GameBugReportRow(**kwargs)
            session.add(row)
            session.commit()
            session.refresh(row)
            session.expunge(row)
            return row

    def get_bug_reports(
        self,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[GameBugReportRow]:
        """List bug reports, optionally filtered by status."""
        with Session(self.engine) as session:
            stmt = select(GameBugReportRow).order_by(GameBugReportRow.created_at.desc())
            if status:
                stmt = stmt.where(GameBugReportRow.status == status)
            stmt = stmt.offset(offset).limit(limit)
            rows = list(session.execute(stmt).scalars().all())
            for r in rows:
                session.expunge(r)
            return rows

    def get_bug_report_by_id(self, report_id: int) -> GameBugReportRow | None:
        """Get a single bug report by ID."""
        with Session(self.engine) as session:
            row = session.get(GameBugReportRow, report_id)
            if row:
                session.expunge(row)
            return row

    def update_bug_report_status(self, report_id: int, status: str) -> GameBugReportRow | None:
        """Update bug report status."""
        with Session(self.engine) as session:
            row = session.get(GameBugReportRow, report_id)
            if row:
                row.status = status
                session.commit()
                session.refresh(row)
                session.expunge(row)
            return row

    def get_deck_win_rates(self, user_id: int) -> list[dict]:
        """Get win/loss/rate per deck for a user.

        Uses a UNION ALL to combine deck_a and deck_b perspectives, then
        aggregates with CASE WHEN (compatible with both SQLite and PostgreSQL).
        """
        sql = text("""
            SELECT deck_id, deck_name,
                   SUM(CASE WHEN winner_idx = player_position THEN 1 ELSE 0 END) AS wins,
                   SUM(CASE WHEN winner_idx IS NOT NULL
                       AND winner_idx != player_position
                       THEN 1 ELSE 0 END) AS losses,
                   COUNT(*) AS total
            FROM (
                SELECT deck_a_id AS deck_id, deck_a_name AS deck_name,
                       winner_idx, 0 AS player_position
                FROM game_results WHERE user_id = :uid
                UNION ALL
                SELECT deck_b_id, deck_b_name, winner_idx, 1
                FROM game_results WHERE user_id = :uid AND deck_b_id IS NOT NULL
            ) sub
            WHERE deck_id IS NOT NULL
            GROUP BY deck_id, deck_name
            ORDER BY CAST(SUM(CASE WHEN winner_idx = player_position THEN 1 ELSE 0 END) AS REAL)
                     / CASE WHEN COUNT(*) = 0 THEN 1 ELSE COUNT(*) END DESC
        """)
        with Session(self.engine) as session:
            rows = session.execute(sql, {"uid": user_id}).all()
            return [
                {
                    "deck_id": r.deck_id,
                    "deck_name": r.deck_name,
                    "wins": r.wins,
                    "losses": r.losses,
                    "total": r.total,
                    "win_rate": round(r.wins / r.total, 4) if r.total else 0.0,
                }
                for r in rows
            ]

    def get_deck_leaderboard(self, user_id: int, limit: int = 20) -> list[dict]:
        """Get deck leaderboard sorted by win_rate DESC."""
        rates = self.get_deck_win_rates(user_id)
        # Sort by win_rate descending, then by total games descending as tiebreaker
        rates.sort(key=lambda d: (-d["win_rate"], -d["total"]))
        return rates[:limit]
