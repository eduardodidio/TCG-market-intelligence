import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { ActionRecord } from "../../api/duel";

interface BugReportModalProps {
  actions: ActionRecord[];
  onSubmit: (description: string, stepIndex?: number, stepDescription?: string) => Promise<boolean>;
  onClose: () => void;
}

export default function BugReportModal({ actions, onSubmit, onClose }: BugReportModalProps) {
  const { t } = useTranslation();
  const [description, setDescription] = useState("");
  const [selectedStep, setSelectedStep] = useState<number | null>(null);
  const [stepNote, setStepNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  const handleSubmit = async () => {
    if (description.length < 10) return;
    setSubmitting(true);
    const ok = await onSubmit(
      description,
      selectedStep ?? undefined,
      stepNote || undefined,
    );
    setSubmitting(false);
    if (ok) setSubmitted(true);
  };

  if (submitted) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm">
        <div className="bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl w-full max-w-md mx-4 p-6 text-center">
          <div className="text-green-400 text-4xl mb-3">&#10003;</div>
          <h2 className="text-lg font-bold text-white mb-2">
            {t("duel.bugReportSent", "Bug report submitted!")}
          </h2>
          <p className="text-gray-400 text-sm mb-4">
            {t("duel.bugReportThanks", "Thank you for helping improve the game.")}
          </p>
          <button
            onClick={onClose}
            className="px-4 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-lg text-sm"
          >
            {t("duel.close", "Close")}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm">
      <div className="bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl w-full max-w-lg mx-4 overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-700">
          <h2 className="text-lg font-bold text-white">
            {t("duel.reportBug", "Report a Bug")}
          </h2>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-white text-xl"
          >
            &times;
          </button>
        </div>

        <div className="p-5 space-y-4 max-h-[70vh] overflow-y-auto">
          {/* Description */}
          <div>
            <label className="text-sm font-medium text-gray-300 block mb-1">
              {t("duel.bugDescription", "What went wrong?")}
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder={t("duel.bugDescriptionPlaceholder", "Describe the issue in detail (min 10 chars)...")}
              className="w-full bg-gray-800 border border-gray-600 rounded-lg px-3 py-2 text-white text-sm resize-none h-24 focus:outline-none focus:border-amber-500"
              maxLength={2000}
            />
            <span className="text-[10px] text-gray-500">{description.length}/2000</span>
          </div>

          {/* Step selector */}
          {actions.length > 0 && (
            <div>
              <label className="text-sm font-medium text-gray-300 block mb-1">
                {t("duel.bugStep", "Which action caused the issue? (optional)")}
              </label>
              <div className="max-h-40 overflow-y-auto bg-gray-800 rounded-lg border border-gray-600 divide-y divide-gray-700">
                {actions.map((action, idx) => (
                  <button
                    key={idx}
                    onClick={() => setSelectedStep(selectedStep === idx ? null : idx)}
                    className={`w-full text-left px-3 py-1.5 text-xs flex items-center gap-2 hover:bg-gray-700 transition-colors ${
                      selectedStep === idx ? "bg-amber-900/30 border-l-2 border-amber-500" : ""
                    }`}
                  >
                    <span className="text-gray-500 w-6 text-right shrink-0">#{idx + 1}</span>
                    <span className="text-amber-400 shrink-0">T{action.turn}</span>
                    <span className="text-gray-300 font-medium">{action.card_name || action.action_type}</span>
                    <span className="text-gray-500 truncate">{action.details}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Step note */}
          {selectedStep !== null && (
            <div>
              <label className="text-sm font-medium text-gray-300 block mb-1">
                {t("duel.bugStepNote", "What was wrong with this step?")}
              </label>
              <input
                type="text"
                value={stepNote}
                onChange={(e) => setStepNote(e.target.value)}
                placeholder={t("duel.bugStepNotePlaceholder", "e.g. Damage was calculated incorrectly")}
                className="w-full bg-gray-800 border border-gray-600 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-amber-500"
                maxLength={500}
              />
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex justify-end gap-2 px-5 py-4 border-t border-gray-700">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm text-gray-400 hover:text-white"
          >
            {t("duel.cancel", "Cancel")}
          </button>
          <button
            onClick={handleSubmit}
            disabled={description.length < 10 || submitting}
            className="px-4 py-2 bg-red-700 hover:bg-red-600 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg text-sm font-medium"
          >
            {submitting
              ? t("duel.submitting", "Submitting...")
              : t("duel.submitReport", "Submit Report")}
          </button>
        </div>
      </div>
    </div>
  );
}
