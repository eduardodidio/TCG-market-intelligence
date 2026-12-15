import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../hooks/useAuth";
import {
  fetchWishlist,
  markWishlistAcquired,
  removeFromWishlist,
} from "../api/wishlist";
import { Breadcrumb } from "../components/Breadcrumb";
import { Card3DTilt } from "../components/Card3DTilt";
import { CardImage } from "../components/CardImage";
import { CardPreviewModal } from "../components/CardPreviewModal";
import { EmptyState } from "../components/EmptyState";
import { ErrorBanner } from "../components/ErrorBanner";
import { LoadingSpinner } from "../components/LoadingSpinner";
import { useCurrency } from "../hooks/useCurrency";
import { formatCurrency } from "../utils/format";
import { isPromoCard } from "../utils/promo";
import { scryfallImageUrl, scryfallImageByName } from "../utils/scryfall";
import type { WishlistItem } from "../types/wishlist";

type Tab = "wanted" | "acquired";
type SortKey = "name" | "price" | "date";

function sortItems(items: WishlistItem[], sortBy: SortKey): WishlistItem[] {
  return [...items].sort((a, b) => {
    switch (sortBy) {
      case "price":
        return (b.current_price ?? 0) - (a.current_price ?? 0);
      case "date":
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      case "name":
      default:
        return (a.name_en ?? "").localeCompare(b.name_en ?? "");
    }
  });
}

export function WishlistPage() {
  const { t } = useTranslation();
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState<Tab>("wanted");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState<SortKey>("name");

  const wantedFetcher = useCallback(
    () =>
      fetchWishlist({
        acquired: "false",
        limit: "200",
        ...(search ? { search } : {}),
      }),
    [search],
  );

  const acquiredFetcher = useCallback(
    () =>
      fetchWishlist({
        acquired: "true",
        limit: "200",
        ...(search ? { search } : {}),
      }),
    [search],
  );

  const {
    data: wantedItems,
    loading: wantedLoading,
    error: wantedError,
    refetch: refetchWanted,
  } = useApi<WishlistItem[]>(wantedFetcher, [search]);

  const {
    data: acquiredItems,
    loading: acquiredLoading,
    error: acquiredError,
    refetch: refetchAcquired,
  } = useApi<WishlistItem[]>(acquiredFetcher, [search]);

  const handleRemove = async (cardId: number) => {
    try {
      await removeFromWishlist(cardId);
      if (activeTab === "wanted") refetchWanted();
      else refetchAcquired();
    } catch {
      // Ignore
    }
  };

  const handleAcquire = async (cardId: number) => {
    try {
      await markWishlistAcquired(cardId);
      refetchWanted();
      refetchAcquired();
    } catch {
      // Ignore
    }
  };

  if (!isAuthenticated) {
    return (
      <div className="text-center py-12 text-gray-500 dark:text-slate-400">
        {t("wishlist.loginRequired")}
      </div>
    );
  }

  const breadcrumbs = [
    { label: t("nav.dashboard"), to: "/" },
    { label: t("wishlist.title") },
  ];

  const tabs: { key: Tab; labelKey: string }[] = [
    { key: "wanted", labelKey: "wishlist.tabs.wanted" },
    { key: "acquired", labelKey: "wishlist.tabs.acquired" },
  ];

  const rawItems = activeTab === "wanted" ? wantedItems : acquiredItems;
  const items = rawItems ? sortItems(rawItems, sortBy) : null;
  const loading = activeTab === "wanted" ? wantedLoading : acquiredLoading;
  const error = activeTab === "wanted" ? wantedError : acquiredError;
  const refetch = activeTab === "wanted" ? refetchWanted : refetchAcquired;

  return (
    <div>
      <Breadcrumb items={breadcrumbs} />

      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
          {t("wishlist.title")}
        </h1>
      </div>

      {/* Search + Sort */}
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input
          type="text"
          placeholder={t("wishlist.searchPlaceholder")}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="flex-1 min-w-[200px] max-w-md px-4 py-2 rounded-lg bg-white dark:bg-slate-800 border border-gray-300 dark:border-slate-600 text-gray-900 dark:text-white placeholder-gray-400 dark:placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          data-testid="wishlist-search"
        />
        <select
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as SortKey)}
          className="px-3 py-2 rounded-lg bg-white dark:bg-slate-800 border border-gray-300 dark:border-slate-600 text-gray-900 dark:text-white text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          aria-label={t("wishlist.sortLabel")}
          data-testid="wishlist-sort"
        >
          <option value="name">{t("wishlist.sortName")}</option>
          <option value="price">{t("wishlist.sortPrice")}</option>
          <option value="date">{t("wishlist.sortDate")}</option>
        </select>
      </div>

      {/* Tab bar */}
      <div className="flex gap-1 mb-6 border-b border-gray-200 dark:border-slate-700">
        {tabs.map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key)}
            className={`px-4 py-2 text-sm font-medium transition-colors border-b-2 ${
              activeTab === tab.key
                ? "border-indigo-500 text-gray-900 dark:text-white"
                : "border-transparent text-gray-500 dark:text-slate-400 hover:text-gray-900 dark:hover:text-white"
            }`}
            data-testid={`tab-${tab.key}`}
          >
            {t(tab.labelKey)}
          </button>
        ))}
      </div>

      {loading && <LoadingSpinner message={t("common.loading")} />}

      {!loading && error && (
        <ErrorBanner message={error} onRetry={refetch} />
      )}

      {!loading && !error && (!items || items.length === 0) && (
        <EmptyState
          title={
            activeTab === "wanted"
              ? t("wishlist.emptyWanted")
              : t("wishlist.emptyAcquired")
          }
          description={
            activeTab === "wanted"
              ? t("wishlist.emptyWantedDesc")
              : t("wishlist.emptyAcquiredDesc")
          }
          actions={
            activeTab === "wanted"
              ? [
                  {
                    label: t("wishlist.browseCatalog"),
                    onClick: () => navigate("/cards"),
                  },
                ]
              : []
          }
        />
      )}

      {!loading && !error && items && items.length > 0 && (
        <div
          className="grid gap-3 grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5"
          data-testid="wishlist-grid"
        >
          {items.map((item) => (
            <WishlistCard
              key={item.id}
              item={item}
              onRemove={handleRemove}
              onAcquire={handleAcquire}
              isAcquired={activeTab === "acquired"}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function WishlistCard({
  item,
  onRemove,
  onAcquire,
  isAcquired,
}: {
  item: WishlistItem;
  onRemove: (cardId: number) => void;
  onAcquire: (cardId: number) => void;
  isAcquired: boolean;
}) {
  const { t } = useTranslation();
  const { currency } = useCurrency();
  const [previewOpen, setPreviewOpen] = useState(false);
  const navigate = useNavigate();

  const imgSrc =
    item.image_uri ??
    (item.set_code && item.collector_number
      ? scryfallImageUrl(item.set_code, item.collector_number, "normal")
      : item.name_en
        ? scryfallImageByName(item.name_en, "normal")
        : null);

  return (
    <Card3DTilt foil={false} className="w-full">
    <div
      className="relative flex flex-col bg-white dark:bg-slate-800 border border-gray-200 dark:border-slate-700 rounded-lg overflow-hidden"
      data-testid="wishlist-card"
    >
      {/* Card image */}
      <div
        className={`aspect-[5/7] bg-gray-100 dark:bg-slate-700${imgSrc ? " cursor-zoom-in" : ""}`}
        {...(imgSrc
          ? {
              onClick: (e: React.MouseEvent) => {
                e.preventDefault();
                e.stopPropagation();
                setPreviewOpen(true);
              },
            }
          : {})}
      >
        <CardImage
          src={imgSrc}
          alt={item.name_en}
          className="w-full h-full object-cover"
        />
      </div>

      {/* Card info */}
      <div className="p-2 flex-1">
        <p className="text-sm font-medium text-gray-900 dark:text-white truncate">
          {item.name_en}
        </p>
        {item.set_code && (
          <p className="text-xs text-gray-500 dark:text-slate-400 uppercase">
            {item.set_code}
            {item.collector_number ? ` #${item.collector_number}` : ""}
          </p>
        )}
        {item.notes && (
          <p className="text-xs text-gray-400 dark:text-slate-500 mt-0.5 truncate">
            {item.notes}
          </p>
        )}
        {item.current_price != null && (
          <p className="text-xs text-green-600 dark:text-green-400 mt-0.5 font-medium" data-testid="wishlist-current-price">
            {formatCurrency(item.current_price, currency)}
          </p>
        )}
        {item.max_price !== null && (
          <p className="text-xs text-indigo-500 dark:text-indigo-400 mt-0.5">
            {t("wishlist.maxPrice")}: {formatCurrency(item.max_price, currency)}
          </p>
        )}
      </div>

      {/* Actions */}
      <div className="flex border-t border-gray-200 dark:border-slate-700">
        {!isAcquired && (
          <button
            onClick={() => onAcquire(item.card_id)}
            className="flex-1 p-2 text-xs text-green-600 dark:text-green-400 hover:bg-green-50 dark:hover:bg-green-900/20 transition-colors"
            title={t("wishlist.markAcquired")}
            data-testid="acquire-button"
          >
            <svg className="h-4 w-4 mx-auto" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
            </svg>
          </button>
        )}
        {!isAcquired && (
          <button
            onClick={() => navigate(`/cards/${item.card_id}`)}
            className="flex-1 p-2 text-xs text-amber-600 dark:text-amber-400 hover:bg-amber-50 dark:hover:bg-amber-900/20 transition-colors"
            title={t("wishlist.setAlert")}
            data-testid="alert-shortcut-button"
          >
            <svg className="h-4 w-4 mx-auto" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" />
            </svg>
          </button>
        )}
        <button
          onClick={() => onRemove(item.card_id)}
          className="flex-1 p-2 text-xs text-red-500 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors"
          title={t("common.delete")}
          data-testid="remove-button"
        >
          <svg className="h-4 w-4 mx-auto" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
          </svg>
        </button>
      </div>
    </div>
    {previewOpen && imgSrc && (
      <CardPreviewModal
        imageUrl={imgSrc}
        cardName={item.name_en ?? "Card"}
        isFoil={false}
        isPromo={isPromoCard(item.set_code, null)}
        onClose={() => setPreviewOpen(false)}
      />
    )}
    </Card3DTilt>
  );
}
