from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class CardRow(Base):
    __tablename__ = "cards"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    game: Mapped[str] = mapped_column(String(50), nullable=False)
    name_en: Mapped[str] = mapped_column(String(500), nullable=False)
    name_pt: Mapped[str | None] = mapped_column(String(500))
    set_code: Mapped[str | None] = mapped_column(String(20))
    collector_number: Mapped[str | None] = mapped_column(String(20))
    rarity: Mapped[str | None] = mapped_column(String(5))
    color_identity: Mapped[str | None] = mapped_column(String(20))
    mana_cost: Mapped[str | None] = mapped_column(String(50))
    type_line: Mapped[str | None] = mapped_column(String(200))
    image_uri: Mapped[str | None] = mapped_column(String(500))
    oracle_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    __table_args__ = (
        UniqueConstraint("game", "set_code", "collector_number", name="uq_card_identity"),
        Index("ix_card_game_set", "game", "set_code"),
        Index("ix_card_name_en", "name_en"),
        Index("ix_card_rarity", "rarity"),
        Index("ix_card_color_identity", "color_identity"),
    )


class SourceCardRow(Base):
    __tablename__ = "source_cards"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    external_id: Mapped[str] = mapped_column(String(100), nullable=False)
    card_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("cards.id", ondelete="SET NULL")
    )
    sku: Mapped[str | None] = mapped_column(String(100))
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    name_en: Mapped[str | None] = mapped_column(String(500))
    name_pt: Mapped[str | None] = mapped_column(String(500))
    set_code: Mapped[str | None] = mapped_column(String(20))
    collector_number: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_source_card"),
        Index("ix_source_card_sku", "sku"),
        Index("ix_source_card_cardid_source", "card_id", "source"),
    )


class PriceObservationRow(Base):
    __tablename__ = "price_observations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    external_id: Mapped[str] = mapped_column(String(100), nullable=False)
    observed_at: Mapped[date] = mapped_column(Date, nullable=False)
    median_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    tcg_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    last_sold_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    quantity_available: Mapped[int | None] = mapped_column(Integer)
    last_sold_meta: Mapped[str | None] = mapped_column(String(200))
    currency: Mapped[str] = mapped_column(String(3), default="BRL")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        UniqueConstraint("source", "external_id", "observed_at", name="uq_price_observation"),
        Index("ix_price_obs_card_date", "source", "external_id", "observed_at"),
        Index("ix_price_obs_extid_date", "external_id", "observed_at"),
    )


class UserCollectionRow(Base):
    __tablename__ = "user_collection"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(100), nullable=False)
    card_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("cards.id", ondelete="SET NULL")
    )
    set_code: Mapped[str] = mapped_column(String(20), nullable=False)
    collector_number: Mapped[str] = mapped_column(String(20), nullable=False)
    name_en: Mapped[str | None] = mapped_column(String(500))
    name_pt: Mapped[str | None] = mapped_column(String(500))
    set_name_en: Mapped[str | None] = mapped_column(String(200))
    set_name_pt: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(String(500))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    quality: Mapped[str | None] = mapped_column(String(10))
    language: Mapped[str | None] = mapped_column(String(10))
    rarity: Mapped[str | None] = mapped_column(String(5))
    color: Mapped[str | None] = mapped_column(String(10))
    extras: Mapped[str | None] = mapped_column(String(200))
    acquisition_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    acquired_at: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        Index("ix_user_collection_user", "user_id"),
        Index("ix_user_collection_card", "card_id"),
        Index("ix_user_collection_user_card", "user_id", "card_id"),
    )


class CollectionSnapshotRow(Base):
    __tablename__ = "collection_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(100), nullable=False)
    snapshot_data: Mapped[str] = mapped_column(Text, nullable=False)  # JSON blob
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    reason: Mapped[str] = mapped_column(String(50), default="import_replace")

    __table_args__ = (Index("ix_snapshot_user", "user_id"),)


class CollectionErrorRow(Base):
    __tablename__ = "collection_errors"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(100))
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    error_type: Mapped[str] = mapped_column(String(100), nullable=False)
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer)
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    resolved: Mapped[int] = mapped_column(Integer, default=0)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (Index("ix_error_unresolved", "resolved", "source"),)


class ScanRunRow(Base):
    __tablename__ = "scan_runs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    scan_type: Mapped[str] = mapped_column(String(50), nullable=False)
    filters_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    cards_total: Mapped[int] = mapped_column(Integer, default=0)
    cards_processed: Mapped[int] = mapped_column(Integer, default=0)
    cards_failed: Mapped[int] = mapped_column(Integer, default=0)
    observations_saved: Mapped[int] = mapped_column(Integer, default=0)
    error_summary: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        Index("ix_scan_runs_status", "status"),
        Index("ix_scan_runs_type_date", "scan_type", "created_at"),
    )


class ScheduledScanRow(Base):
    __tablename__ = "scheduled_scans"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    cron_expression: Mapped[str] = mapped_column(String(100), nullable=False)
    scan_type: Mapped[str] = mapped_column(String(50), nullable=False)
    filters_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    last_run_id: Mapped[int | None] = mapped_column(Integer)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    __table_args__ = (
        Index("ix_scheduled_scans_status", "status"),
        Index("ix_scheduled_scans_user", "user_id"),
    )


class ExchangeRateRow(Base):
    __tablename__ = "exchange_rates"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    rate_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True)
    from_currency: Mapped[str] = mapped_column(String(3), default="USD")
    to_currency: Mapped[str] = mapped_column(String(3), default="BRL")
    rate: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    source: Mapped[str] = mapped_column(String(50), default="bcb_ptax")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (Index("ix_exchange_rate_date", "rate_date"),)


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(200))
    avatar_url: Mapped[str | None] = mapped_column(String(1000))
    auth_provider: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_id: Mapped[str | None] = mapped_column(String(200))
    password_hash: Mapped[str | None] = mapped_column(String(200))
    password_expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    preferred_currency: Mapped[str] = mapped_column(String(10), default="BRL")
    preferred_language: Mapped[str] = mapped_column(String(10), default="en")
    is_active: Mapped[int] = mapped_column(Integer, default=1)
    is_admin: Mapped[int] = mapped_column(Integer, default=0)
    role: Mapped[str] = mapped_column(String(20), default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    __table_args__ = (
        Index("ix_users_email", "email"),
        Index("ix_users_provider", "auth_provider"),
        UniqueConstraint("auth_provider", "provider_id", name="uq_user_provider"),
    )


class DeckRow(Base):
    __tablename__ = "decks"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    __table_args__ = (Index("ix_decks_user", "user_id"),)


class CardLegalityRow(Base):
    __tablename__ = "card_legalities"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    card_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("cards.id", ondelete="CASCADE"), nullable=False
    )
    format: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    effective_date: Mapped[date | None] = mapped_column(Date)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    __table_args__ = (
        UniqueConstraint("card_id", "format", name="uq_card_legality"),
        Index("ix_legality_format_status", "format", "status"),
    )


class LegalityHistoryRow(Base):
    __tablename__ = "legality_history"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    card_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("cards.id", ondelete="CASCADE"), nullable=False
    )
    format: Mapped[str] = mapped_column(String(50), nullable=False)
    old_status: Mapped[str | None] = mapped_column(String(20))
    new_status: Mapped[str] = mapped_column(String(20), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    source: Mapped[str] = mapped_column(String(50), default="scryfall_sync")

    __table_args__ = (Index("ix_legality_history_card_format", "card_id", "format", "changed_at"),)


class DeckCardRow(Base):
    __tablename__ = "deck_cards"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    deck_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("decks.id", ondelete="CASCADE"), nullable=False
    )
    set_code: Mapped[str | None] = mapped_column(String(20))
    collector_number: Mapped[str | None] = mapped_column(String(20))
    name_en: Mapped[str] = mapped_column(String(500), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    card_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("cards.id", ondelete="SET NULL")
    )

    __table_args__ = (
        Index("ix_deck_cards_deck", "deck_id"),
        Index("ix_deck_cards_card", "card_id"),
        Index("ix_deck_cards_deck_card", "deck_id", "card_id"),
    )


class CreditBalanceRow(Base):
    __tablename__ = "credit_balances"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_bonus_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_monthly_grant_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    __table_args__ = (Index("ix_credit_balance_user", "user_id"),)


class CreditTransactionRow(Base):
    __tablename__ = "credit_transactions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(50), nullable=False)
    reference_id: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        Index("ix_credit_tx_user", "user_id"),
        Index("ix_credit_tx_user_date", "user_id", "created_at"),
    )


class SharedCollectionRow(Base):
    __tablename__ = "shared_collections"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    is_shared: Mapped[int] = mapped_column(Integer, default=0)  # 0=private, 1=shared
    share_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    shared_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    __table_args__ = (
        Index("ix_shared_collection_user", "user_id"),
        Index("ix_shared_collection_code", "share_code"),
    )


class TradeInterestRow(Base):
    __tablename__ = "trade_interests"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    buyer_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    seller_user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    collection_entry_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("user_collection.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    # status: pending, accepted, rejected, completed, cancelled
    message: Mapped[str | None] = mapped_column(Text)
    estimated_fee: Mapped[int] = mapped_column(Integer, default=2)  # credits
    card_price_at_interest: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    __table_args__ = (
        Index("ix_trade_interest_buyer", "buyer_user_id"),
        Index("ix_trade_interest_seller", "seller_user_id"),
        Index("ix_trade_interest_status", "status"),
    )


class PortfolioSnapshotRow(Base):
    __tablename__ = "portfolio_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(100), nullable=False)
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_value_brl: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    priced_card_count: Mapped[int] = mapped_column(Integer, default=0)
    total_card_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        UniqueConstraint("user_id", "snapshot_date", name="uq_portfolio_snapshot"),
        Index("ix_portfolio_snapshots_user_date", "user_id", "snapshot_date"),
    )


class TradeAgreementRow(Base):
    __tablename__ = "trade_agreements"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    trade_interest_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("trade_interests.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    buyer_confirmed: Mapped[int] = mapped_column(Integer, default=0)
    seller_confirmed: Mapped[int] = mapped_column(Integer, default=0)
    buyer_fee_charged: Mapped[int] = mapped_column(Integer, default=0)  # credits charged
    seller_fee_charged: Mapped[int] = mapped_column(Integer, default=0)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (Index("ix_trade_agreement_interest", "trade_interest_id"),)


class EvaluationEntryRow(Base):
    __tablename__ = "evaluation_entries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    card_name: Mapped[str] = mapped_column(String(500), nullable=False)
    set_code: Mapped[str | None] = mapped_column(String(20))
    collector_number: Mapped[str | None] = mapped_column(String(20))
    liga_url: Mapped[str | None] = mapped_column(String(1000))
    source_data_json: Mapped[str | None] = mapped_column(Text)
    price_at_add: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    card_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("cards.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )

    __table_args__ = (
        Index("ix_evaluation_entries_user", "user_id"),
        Index("ix_evaluation_entries_card", "card_id"),
    )


class PriceAlertRow(Base):
    __tablename__ = "price_alerts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    card_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("cards.id", ondelete="CASCADE"), nullable=False
    )
    target_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    direction: Mapped[str] = mapped_column(String(10), nullable=False)  # "below" or "above"
    is_active: Mapped[int] = mapped_column(Integer, default=1)
    triggered_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        Index("ix_price_alerts_user", "user_id"),
        Index("ix_price_alerts_card_active", "card_id", "is_active"),
        Index("ix_price_alerts_user_active", "user_id", "is_active"),
    )


class AlertNotificationRow(Base):
    __tablename__ = "alert_notifications"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    alert_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("price_alerts.id", ondelete="CASCADE"), nullable=False
    )
    card_name: Mapped[str] = mapped_column(String(500), nullable=False)
    old_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    new_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    is_read: Mapped[int] = mapped_column(Integer, default=0)
    notified_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (Index("ix_alert_notifications_alert", "alert_id"),)


class AchievementRow(Base):
    __tablename__ = "achievements"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    achievement_key: Mapped[str] = mapped_column(String(50), nullable=False)
    unlocked_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        UniqueConstraint("user_id", "achievement_key", name="uq_user_achievement"),
        Index("ix_achievements_user", "user_id"),
    )


class AuditLogRow(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    actor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_email: Mapped[str] = mapped_column(String(320), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    target_type: Mapped[str | None] = mapped_column(String(50))
    target_id: Mapped[str | None] = mapped_column(String(100))
    details_json: Mapped[str | None] = mapped_column(Text)
    ip_address: Mapped[str | None] = mapped_column(String(45))

    __table_args__ = (
        Index("ix_audit_log_timestamp", "timestamp"),
        Index("ix_audit_log_actor", "actor_id"),
        Index("ix_audit_log_action", "action"),
    )


class ErrorLogRow(Base):
    __tablename__ = "error_log"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # UUID string
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    level: Mapped[str] = mapped_column(String(20), nullable=False)  # ERROR, CRITICAL, WARNING
    error_type: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    traceback: Mapped[str | None] = mapped_column(Text)
    module: Mapped[str | None] = mapped_column(String(300))
    function: Mapped[str | None] = mapped_column(String(200))
    line: Mapped[int | None] = mapped_column(Integer)
    request_method: Mapped[str | None] = mapped_column(String(10))
    request_path: Mapped[str | None] = mapped_column(String(500))
    request_user_id: Mapped[int | None] = mapped_column(Integer)
    request_id: Mapped[str | None] = mapped_column(String(36))
    request_params: Mapped[str | None] = mapped_column(Text)  # JSON string
    extra: Mapped[str | None] = mapped_column(Text)  # JSON string

    __table_args__ = (
        Index("ix_error_log_timestamp", "timestamp"),
        Index("ix_error_log_level", "level"),
    )


class WishlistRow(Base):
    __tablename__ = "wishlist"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    card_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("cards.id", ondelete="CASCADE"), nullable=False
    )
    name_en: Mapped[str] = mapped_column(String(500), nullable=False)
    name_pt: Mapped[str | None] = mapped_column(String(500))
    set_code: Mapped[str | None] = mapped_column(String(20))
    collector_number: Mapped[str | None] = mapped_column(String(20))
    notes: Mapped[str | None] = mapped_column(String(500))
    max_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    any_version: Mapped[int] = mapped_column(Integer, default=0)
    is_acquired: Mapped[int] = mapped_column(Integer, default=0)
    acquired_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        UniqueConstraint("user_id", "card_id", name="uq_wishlist_user_card"),
        Index("ix_wishlist_user", "user_id"),
        Index("ix_wishlist_card", "card_id"),
        Index("ix_wishlist_user_acquired", "user_id", "is_acquired"),
    )


class LigaCardUrlRow(Base):
    """URL of the LigaMagic page a Liga price observation was scraped from (F124).

    Keyed by the same external_id as PriceObservationRow (liga_{card_id} or
    liga_{card_id}_foil) so link and price always refer to the same page.
    """

    __tablename__ = "liga_card_urls"

    external_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now
    )


class PriceUpdateRequestRow(Base):
    """Persistent queue for price update requests (F130).

    Users submit requests on the Render server; a local processor with
    Liga/Playwright access picks them up and processes them later.
    """

    __tablename__ = "price_update_requests"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    card_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("cards.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    # status values: pending, processing, completed, failed
    requested_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime)
    result_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    error_message: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (
        Index("ix_price_update_req_status", "status"),
        Index("ix_price_update_req_card", "card_id"),
        Index("ix_price_update_req_user", "user_id"),
        Index("ix_price_update_req_requested", "requested_at"),
    )


class NewsItemRow(Base):
    __tablename__ = "news_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False, unique=True)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="other")
    image_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)

    __table_args__ = (
        Index("ix_news_items_published", "published_at"),
        Index("ix_news_items_category", "category"),
    )


class UserNewsReadRow(Base):
    __tablename__ = "user_news_reads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String, nullable=False)
    news_item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("news_items.id", ondelete="CASCADE"), nullable=False
    )
    read_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.now)

    __table_args__ = (
        UniqueConstraint("user_id", "news_item_id", name="uq_user_news_read"),
        Index("ix_user_news_reads_user", "user_id"),
    )


class GameResultRow(Base):
    __tablename__ = "game_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    # game_type: "duel", "ai_vs_ai", "tournament", "goldfish"
    game_type: Mapped[str] = mapped_column(String(30))
    deck_a_id: Mapped[int | None] = mapped_column(
        ForeignKey("decks.id", ondelete="SET NULL"), nullable=True
    )
    deck_b_id: Mapped[int | None] = mapped_column(
        ForeignKey("decks.id", ondelete="SET NULL"), nullable=True
    )
    deck_a_name: Mapped[str] = mapped_column(String(200))
    deck_b_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    winner_idx: Mapped[int | None] = mapped_column(nullable=True)  # 0 or 1
    kill_method: Mapped[str | None] = mapped_column(String(30), nullable=True)
    total_turns: Mapped[int] = mapped_column(default=0)
    difficulty: Mapped[str] = mapped_column(String(20), default="basic")
    played_at: Mapped[datetime] = mapped_column(server_default=func.now())


class GameBugReportRow(Base):
    __tablename__ = "game_bug_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    session_id: Mapped[str] = mapped_column(String(50), index=True)
    game_type: Mapped[str] = mapped_column(String(30))  # duel, goldfish, ai_vs_ai
    description: Mapped[str] = mapped_column(Text)
    step_index: Mapped[int | None] = mapped_column(nullable=True)  # action_log index
    step_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    action_log_snapshot: Mapped[str] = mapped_column(Text)  # JSON action_log
    game_state_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    deck_a_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    deck_b_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # status: open | investigating | resolved | wont_fix
    status: Mapped[str] = mapped_column(String(20), default="open")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
