import { useEffect, useState, useCallback } from "react";
import { useTranslation } from "react-i18next";
import { getBugReports, getBugReportDetail } from "../api/duel";
import type { BugReport, BugReportDetail } from "../api/duel";
import { apiPost } from "../api/client";
import { Breadcrumb } from "../components/Breadcrumb";

const STATUS_COLORS: Record<string, string> = {
  open: "bg-red-900/50 text-red-300",
  investigating: "bg-amber-900/50 text-amber-300",
  resolved: "bg-green-900/50 text-green-300",
  wont_fix: "bg-gray-700/50 text-gray-400",
};

export default function BugReportsPage() {
  const { t } = useTranslation();
  const [reports, setReports] = useState<BugReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [filterStatus, setFilterStatus] = useState<string>("");
  const [selectedDetail, setSelectedDetail] = useState<BugReportDetail | null>(null);

  const fetchReports = useCallback(async () => {
    setLoading(true);
    const res = await getBugReports(filterStatus || undefined);
    if (res.data) setReports(res.data);
    setLoading(false);
  }, [filterStatus]);

  useEffect(() => {
    fetchReports();
  }, [fetchReports]);

  const handleViewDetail = async (id: number) => {
    const res = await getBugReportDetail(id);
    if (res.data) setSelectedDetail(res.data);
  };

  const handleStatusChange = async (id: number, newStatus: string) => {
    await apiPost(`/api/v1/duel/admin/bug-reports/${id}/status?status=${encodeURIComponent(newStatus)}`, {});
    fetchReports();
    if (selectedDetail?.id === id) {
      setSelectedDetail({ ...selectedDetail, status: newStatus });
    }
  };

  return (
    <div className="max-w-6xl mx-auto px-4 py-6">
      <Breadcrumb
        items={[
          { label: t("nav.admin", "Admin"), to: "/admin" },
          { label: t("admin.bugReports", "Bug Reports") },
        ]}
      />

      <h1 className="text-2xl font-bold text-white mb-4">
        {t("admin.bugReports", "Game Bug Reports")}
      </h1>

      {/* Filter */}
      <div className="flex gap-2 mb-4">
        {["", "open", "investigating", "resolved", "wont_fix"].map((s) => (
          <button
            key={s}
            onClick={() => setFilterStatus(s)}
            className={`px-3 py-1 text-xs rounded-full ${
              filterStatus === s
                ? "bg-amber-600 text-white"
                : "bg-gray-800 text-gray-400 hover:bg-gray-700"
            }`}
          >
            {s || t("admin.all", "All")}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="text-gray-400 text-center py-8">{t("common.loading", "Loading...")}</div>
      ) : reports.length === 0 ? (
        <div className="text-gray-500 text-center py-8">{t("admin.noBugReports", "No bug reports found.")}</div>
      ) : (
        <div className="space-y-2">
          {reports.map((r) => (
            <div
              key={r.id}
              className="bg-gray-900 border border-gray-700 rounded-lg px-4 py-3 flex items-start gap-3 cursor-pointer hover:border-gray-500 transition-colors"
              onClick={() => handleViewDetail(r.id)}
            >
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-1">
                  <span className={`px-2 py-0.5 text-[10px] rounded-full font-medium ${STATUS_COLORS[r.status] || "bg-gray-700 text-gray-400"}`}>
                    {r.status}
                  </span>
                  <span className="text-xs text-gray-500">#{r.id}</span>
                  <span className="text-xs text-gray-500">{r.session_id.slice(0, 8)}...</span>
                </div>
                <p className="text-sm text-white truncate">{r.description}</p>
                <div className="flex gap-3 mt-1 text-[10px] text-gray-500">
                  {r.deck_a_name && <span>{r.deck_a_name} vs {r.deck_b_name}</span>}
                  <span>{r.action_count} actions</span>
                  <span>{new Date(r.created_at).toLocaleDateString()}</span>
                </div>
              </div>
              {r.step_index !== null && (
                <span className="text-xs text-amber-400 shrink-0">Step #{r.step_index + 1}</span>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Detail modal */}
      {selectedDetail && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm">
          <div className="bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl w-full max-w-2xl mx-4 max-h-[80vh] overflow-hidden flex flex-col">
            <div className="flex items-center justify-between px-5 py-4 border-b border-gray-700">
              <div>
                <h2 className="text-lg font-bold text-white">
                  Bug Report #{selectedDetail.id}
                </h2>
                <span className="text-xs text-gray-500">{selectedDetail.session_id}</span>
              </div>
              <button
                onClick={() => setSelectedDetail(null)}
                className="text-gray-400 hover:text-white text-xl"
              >
                &times;
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-5 space-y-4">
              {/* Status + actions */}
              <div className="flex items-center gap-2">
                <span className={`px-2 py-0.5 text-xs rounded-full font-medium ${STATUS_COLORS[selectedDetail.status]}`}>
                  {selectedDetail.status}
                </span>
                <select
                  value={selectedDetail.status}
                  onChange={(e) => handleStatusChange(selectedDetail.id, e.target.value)}
                  className="bg-gray-800 border border-gray-600 rounded px-2 py-1 text-xs text-white"
                >
                  <option value="open">open</option>
                  <option value="investigating">investigating</option>
                  <option value="resolved">resolved</option>
                  <option value="wont_fix">wont_fix</option>
                </select>
              </div>

              {/* Description */}
              <div>
                <h3 className="text-xs font-bold text-gray-400 uppercase mb-1">Description</h3>
                <p className="text-sm text-white bg-gray-800 rounded-lg p-3">{selectedDetail.description}</p>
              </div>

              {selectedDetail.step_description && (
                <div>
                  <h3 className="text-xs font-bold text-gray-400 uppercase mb-1">
                    Step Note (#{(selectedDetail.step_index ?? 0) + 1})
                  </h3>
                  <p className="text-sm text-amber-300 bg-gray-800 rounded-lg p-3">{selectedDetail.step_description}</p>
                </div>
              )}

              {/* Action log */}
              <div>
                <h3 className="text-xs font-bold text-gray-400 uppercase mb-1">
                  Action Log ({selectedDetail.action_count} actions)
                </h3>
                <div className="bg-gray-800 rounded-lg border border-gray-700 max-h-60 overflow-y-auto divide-y divide-gray-700">
                  {selectedDetail.action_log.map((action: Record<string, unknown>, idx: number) => (
                    <div
                      key={idx}
                      className={`px-3 py-1.5 text-xs flex items-center gap-2 ${
                        selectedDetail.step_index === idx ? "bg-red-900/30 border-l-2 border-red-500" : ""
                      }`}
                    >
                      <span className="text-gray-500 w-6 text-right shrink-0">#{idx + 1}</span>
                      <span className="text-amber-400 shrink-0">T{String(action.turn ?? "")}</span>
                      <span className="text-gray-300 font-medium">
                        {String(action.card_name || action.action_type || "")}
                      </span>
                      <span className="text-gray-500 truncate">{String(action.details || "")}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
