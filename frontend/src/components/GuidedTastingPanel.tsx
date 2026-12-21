import {
  CheckCircle2,
  Edit3,
  GraduationCap,
  Loader2,
  Minus,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { type FormEvent, type KeyboardEvent, useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { apiClient } from "../api/client";
import {
  type CupTastingOut,
  type TastingAgentQuestionsOut,
  type TastingQuestionAnswerIn,
  type TastingQuestionOut,
  resolveKnowledgeTier,
} from "../api/types";
import { useApp } from "../contexts/AppContext";
import { KnowledgeLevelSelector } from "./KnowledgeLevelSelector";
import { StarRatingInput } from "./StarRating";

interface GuidedTastingPanelProps {
  brewId: string;
  existingTasting: CupTastingOut | null;
  onTastingSaved: (tasting: CupTastingOut) => void;
  onTastingDeleted: () => void;
}

interface DraftAnswer {
  selectedOptions: string[];
  openAnswer: string;
}

function isQuestionAnswered(question: TastingQuestionOut, draft?: DraftAnswer): boolean {
  if (!draft) return false;
  if (question.input_type === "single_select") {
    return draft.selectedOptions.length === 1;
  }
  if (question.input_type === "multi_select") {
    return draft.selectedOptions.length >= 1;
  }
  return draft.openAnswer.trim().length > 0;
}

export function GuidedTastingPanel({
  brewId,
  existingTasting,
  onTastingSaved,
  onTastingDeleted,
}: GuidedTastingPanelProps) {
  const { t } = useTranslation();
  const { language, profile, setKnowledgeLevel } = useApp();

  const [activeTab, setActiveTab] = useState<"guided" | "manual">("guided");
  const [showLevelPicker, setShowLevelPicker] = useState(false);
  const [updatingLevel, setUpdatingLevel] = useState(false);

  // Guided ADK state
  const [questionsData, setQuestionsData] = useState<TastingAgentQuestionsOut | null>(null);
  const [loadingQuestions, setLoadingQuestions] = useState(true);
  const [questionsError, setQuestionsError] = useState<string | null>(null);
  const [answersById, setAnswersById] = useState<Record<string, DraftAnswer>>({});
  const [guidedCupCount, setGuidedCupCount] = useState<number>(existingTasting?.cup_count ?? 1);
  const [useExplicitRating, setUseExplicitRating] = useState<boolean>(false);
  const [guidedRating, setGuidedRating] = useState<number>(existingTasting?.rating ?? 5);
  const [submittingGuided, setSubmittingGuided] = useState(false);
  const [guidedError, setGuidedError] = useState<string | null>(null);
  const [guidedSuccess, setGuidedSuccess] = useState(false);

  // Manual tasting state
  const [manualCupCount, setManualCupCount] = useState<number>(existingTasting?.cup_count ?? 1);
  const [manualRating, setManualRating] = useState<number>(existingTasting?.rating ?? 4);
  const [manualNotes, setManualNotes] = useState<string[]>(existingTasting?.flavor_notes ?? []);
  const [noteInput, setNoteInput] = useState("");
  const [manualComments, setManualComments] = useState<string>(existingTasting?.comments ?? "");
  const [savingManual, setSavingManual] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [manualError, setManualError] = useState<string | null>(null);
  const [manualNotice, setManualNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!existingTasting) return;
    setGuidedCupCount(existingTasting.cup_count);
    setGuidedRating(existingTasting.rating);
    setManualCupCount(existingTasting.cup_count);
    setManualRating(existingTasting.rating);
    setManualNotes(existingTasting.flavor_notes);
    setManualComments(existingTasting.comments);
  }, [existingTasting]);

  const currentLevel = profile?.knowledge_level ?? questionsData?.knowledge_level ?? 0;
  const currentTier = questionsData?.knowledge_tier ?? resolveKnowledgeTier(currentLevel);

  const loadQuestions = useCallback(async () => {
    setQuestionsError(null);
    setLoadingQuestions(true);
    try {
      const response = await apiClient.getGuidedTastingQuestions(brewId, language);
      setQuestionsData(response);
      const initialDrafts: Record<string, DraftAnswer> = {};
      for (const q of response.questions) {
        initialDrafts[q.id] = { selectedOptions: [], openAnswer: "" };
      }
      setAnswersById(initialDrafts);
      if (!existingTasting) {
        setGuidedCupCount(response.cup_count_default || 1);
      }
    } catch (err) {
      setQuestionsError(err instanceof Error ? err.message : "Error");
    } finally {
      setLoadingQuestions(false);
    }
  }, [brewId, language, existingTasting]);

  useEffect(() => {
    void loadQuestions();
  }, [loadQuestions, profile?.knowledge_level]);

  const handleSingleSelect = (questionId: string, option: string) => {
    setGuidedError(null);
    setGuidedSuccess(false);
    setAnswersById((prev) => ({
      ...prev,
      [questionId]: { selectedOptions: [option], openAnswer: "" },
    }));
  };

  const handleMultiSelectToggle = (questionId: string, option: string) => {
    setGuidedError(null);
    setGuidedSuccess(false);
    setAnswersById((prev) => {
      const current = prev[questionId]?.selectedOptions ?? [];
      const exists = current.includes(option);
      const next = exists ? current.filter((item) => item !== option) : [...current, option];
      return {
        ...prev,
        [questionId]: { selectedOptions: next, openAnswer: "" },
      };
    });
  };

  const handleOpenAnswerChange = (questionId: string, value: string) => {
    setGuidedError(null);
    setGuidedSuccess(false);
    setAnswersById((prev) => ({
      ...prev,
      [questionId]: { selectedOptions: [], openAnswer: value },
    }));
  };

  const handleInlineKnowledgeChange = async (nextLevel: number) => {
    setUpdatingLevel(true);
    try {
      await setKnowledgeLevel(nextLevel);
      setShowLevelPicker(false);
    } finally {
      setUpdatingLevel(false);
    }
  };

  const handleGuidedSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!questionsData) return;

    const allComplete = questionsData.questions.every((q) =>
      isQuestionAnswered(q, answersById[q.id]),
    );
    if (!allComplete) {
      setGuidedError(t("tastings.validationIncomplete"));
      return;
    }

    setGuidedError(null);
    setGuidedSuccess(false);
    setSubmittingGuided(true);

    try {
      const answersPayload: TastingQuestionAnswerIn[] = questionsData.questions.map((q) => {
        const draft = answersById[q.id] ?? { selectedOptions: [], openAnswer: "" };
        return {
          question_id: q.id,
          prompt: q.prompt,
          input_type: q.input_type,
          selected_options: q.input_type === "open" ? [] : draft.selectedOptions,
          open_answer: q.input_type === "open" ? draft.openAnswer.trim() : "",
        };
      });

      const saved = await apiClient.submitGuidedTasting(brewId, {
        cup_count: Math.max(1, guidedCupCount),
        rating: useExplicitRating ? guidedRating : null,
        answers: answersPayload,
      });

      setGuidedSuccess(true);
      onTastingSaved(saved);
    } catch (err) {
      setGuidedError(err instanceof Error ? err.message : "Error");
    } finally {
      setSubmittingGuided(false);
    }
  };

  const addFlavorNote = (raw: string) => {
    const cleaned = raw.trim();
    if (!cleaned) return;
    if (!manualNotes.some((n) => n.toLowerCase() === cleaned.toLowerCase())) {
      setManualNotes((prev) => [...prev, cleaned]);
    }
    setNoteInput("");
  };

  const handleNoteKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter" || event.key === ",") {
      event.preventDefault();
      addFlavorNote(noteInput);
    }
  };

  const handleManualSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setManualError(null);
    setManualNotice(null);
    setSavingManual(true);
    try {
      const pendingNote = noteInput.trim();
      const finalNotes =
        pendingNote && !manualNotes.some((n) => n.toLowerCase() === pendingNote.toLowerCase())
          ? [...manualNotes, pendingNote]
          : manualNotes;

      if (pendingNote) {
        setManualNotes(finalNotes);
        setNoteInput("");
      }

      const saved = await apiClient.upsertMyTasting(brewId, {
        cup_count: Math.max(1, manualCupCount),
        rating: manualRating,
        flavor_notes: finalNotes,
        comments: manualComments.trim(),
      });
      setManualNotice(t("tastings.manualSuccess"));
      onTastingSaved(saved);
    } catch (err) {
      setManualError(err instanceof Error ? err.message : "Error");
    } finally {
      setSavingManual(false);
    }
  };

  const handleDeleteTasting = async () => {
    if (!window.confirm(t("tastings.deleteConfirm"))) return;
    setManualError(null);
    setManualNotice(null);
    setDeleting(true);
    try {
      await apiClient.deleteMyTasting(brewId);
      setManualNotes([]);
      setManualComments("");
      setManualCupCount(1);
      setManualRating(4);
      setManualNotice(t("tastings.deletedSuccess"));
      onTastingDeleted();
    } catch (err) {
      setManualError(err instanceof Error ? err.message : "Error");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <section className="rounded-3xl border border-stone-border bg-white p-6 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-xl font-bold text-espresso">
          {t("tastings.sectionTitle")}
        </h2>

        <div className="inline-flex rounded-xl border border-stone-border bg-oat/80 p-1 text-xs font-semibold">
          <button
            type="button"
            onClick={() => setActiveTab("guided")}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 transition-colors ${
              activeTab === "guided"
                ? "bg-white text-espresso shadow-2xs"
                : "text-hazelnut hover:text-espresso"
            }`}
          >
            <Sparkles className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
            {t("tastings.guidedTab")}
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("manual")}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 transition-colors ${
              activeTab === "manual"
                ? "bg-white text-espresso shadow-2xs"
                : "text-hazelnut hover:text-espresso"
            }`}
          >
            <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
            {t("tastings.manualTab")}
          </button>
        </div>
      </div>

      {activeTab === "guided" ? (
        <div className="mt-5 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-crema/35 bg-crema-soft/75 px-4 py-3">
            <div className="space-y-0.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold text-espresso">
                  <GraduationCap className="h-4 w-4 text-terracotta" aria-hidden="true" />
                  {t("knowledge.levelPrefix", { level: currentLevel })}
                </span>
                <span className="rounded-full bg-white px-2.5 py-0.5 text-[11px] font-semibold text-roast">
                  {t(`knowledge.tiers.${currentTier}`)}
                </span>
              </div>
              <p className="text-xs text-roast/90">{t("tastings.agentIntro")}</p>
            </div>

            <div className="flex items-center gap-2">
              {profile && (
                <button
                  type="button"
                  onClick={() => setShowLevelPicker((v) => !v)}
                  className="cursor-pointer rounded-xl border border-stone-border bg-white px-3 py-1.5 text-xs font-semibold text-espresso hover:bg-oat"
                >
                  {t("tastings.adjustLevelInline")}
                </button>
              )}
              <button
                type="button"
                disabled={loadingQuestions}
                onClick={() => {
                  void loadQuestions();
                }}
                title={t("tastings.regenerateQuestions")}
                aria-label={t("tastings.regenerateQuestions")}
                className="cursor-pointer rounded-xl border border-stone-border bg-white p-1.5 text-hazelnut hover:bg-oat hover:text-espresso disabled:opacity-50"
              >
                <RefreshCw className={`h-4 w-4 ${loadingQuestions ? "animate-spin" : ""}`} />
              </button>
            </div>
          </div>

          {showLevelPicker && profile && (
            <div className="rounded-2xl border border-stone-border bg-parchment/60 p-4">
              <KnowledgeLevelSelector
                compact
                value={profile.knowledge_level}
                disabled={updatingLevel}
                onChange={(lvl) => {
                  void handleInlineKnowledgeChange(lvl);
                }}
              />
            </div>
          )}

          {loadingQuestions ? (
            <div className="flex items-center justify-center py-10 text-sm text-hazelnut">
              <Loader2 className="mr-2 h-5 w-5 animate-spin text-terracotta" />
              {t("tastings.loadingQuestions")}
            </div>
          ) : questionsError ? (
            <div
              role="alert"
              className="flex items-center justify-between rounded-2xl border border-berry/25 bg-berry-soft px-4 py-3 text-xs font-semibold text-berry"
            >
              <span>{questionsError}</span>
              <button
                type="button"
                onClick={() => {
                  void loadQuestions();
                }}
                className="cursor-pointer underline"
              >
                {t("app.retry")}
              </button>
            </div>
          ) : (
            questionsData && (
              <form
                onSubmit={(e) => {
                  void handleGuidedSubmit(e);
                }}
                className="space-y-5"
              >
                {questionsData.questions.map((question, idx) => {
                  const draft = answersById[question.id] ?? {
                    selectedOptions: [],
                    openAnswer: "",
                  };

                  return (
                    <div
                      key={question.id}
                      data-testid={`adk-question-${question.id}`}
                      className="space-y-3 rounded-2xl border border-stone-border bg-parchment/45 p-4"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p className="text-sm font-bold text-espresso">
                          <span className="mr-1.5 text-terracotta">{idx + 1}.</span>
                          {question.prompt}
                        </p>
                        <span className="shrink-0 rounded-full bg-oat px-2 py-0.5 text-[10px] font-semibold text-hazelnut">
                          {question.input_type === "single_select"
                            ? t("tastings.selectOneHint")
                            : question.input_type === "multi_select"
                              ? t("tastings.selectMultiHint")
                              : t("tastings.openAnswerHint")}
                        </span>
                      </div>

                      {question.input_type === "single_select" && (
                        <div className="grid gap-2 sm:grid-cols-2">
                          {question.options.map((option) => {
                            const selected = draft.selectedOptions[0] === option;
                            return (
                              <button
                                key={option}
                                type="button"
                                aria-pressed={selected}
                                onClick={() => handleSingleSelect(question.id, option)}
                                className={`cursor-pointer rounded-xl border px-3.5 py-2.5 text-left text-xs font-semibold transition-all ${
                                  selected
                                    ? "border-terracotta bg-terracotta text-white shadow-2xs"
                                    : "border-stone-border bg-white text-espresso hover:border-hazelnut/50"
                                }`}
                              >
                                {option}
                              </button>
                            );
                          })}
                        </div>
                      )}

                      {question.input_type === "multi_select" && (
                        <div className="flex flex-wrap gap-2">
                          {question.options.map((option) => {
                            const selected = draft.selectedOptions.includes(option);
                            return (
                              <button
                                key={option}
                                type="button"
                                aria-pressed={selected}
                                onClick={() => handleMultiSelectToggle(question.id, option)}
                                className={`cursor-pointer rounded-full border px-3.5 py-1.5 text-xs font-semibold transition-all ${
                                  selected
                                    ? "border-espresso bg-espresso text-parchment shadow-2xs"
                                    : "border-stone-border bg-white text-espresso hover:border-hazelnut/50"
                                }`}
                              >
                                {option}
                              </button>
                            );
                          })}
                        </div>
                      )}

                      {question.input_type === "open" && (
                        <textarea
                          rows={3}
                          aria-label={question.prompt}
                          value={draft.openAnswer}
                          placeholder={question.placeholder ?? ""}
                          onChange={(e) => handleOpenAnswerChange(question.id, e.target.value)}
                          className="w-full rounded-xl border border-stone-border bg-white px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:outline-none"
                        />
                      )}
                    </div>
                  );
                })}

                <div className="grid gap-4 rounded-2xl border border-stone-border bg-parchment/45 p-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="guided-cup-count"
                      className="mb-1.5 block text-xs font-bold text-espresso"
                    >
                      {t("tastings.cupCountLabel")}
                    </label>
                    <div className="inline-flex items-center gap-2">
                      <button
                        type="button"
                        aria-label="Decrease cups"
                        onClick={() => setGuidedCupCount((c) => Math.max(1, c - 1))}
                        className="cursor-pointer rounded-lg border border-stone-border bg-white p-2 text-espresso hover:bg-oat"
                      >
                        <Minus className="h-3.5 w-3.5" />
                      </button>
                      <input
                        id="guided-cup-count"
                        type="number"
                        min={1}
                        value={guidedCupCount}
                        onChange={(e) =>
                          setGuidedCupCount(Math.max(1, Number.parseInt(e.target.value, 10) || 1))
                        }
                        className="w-16 rounded-xl border border-stone-border bg-white py-1.5 text-center text-sm font-bold tabular-nums text-espresso focus:border-terracotta focus:outline-none"
                      />
                      <button
                        type="button"
                        aria-label="Increase cups"
                        onClick={() => setGuidedCupCount((c) => c + 1)}
                        className="cursor-pointer rounded-lg border border-stone-border bg-white p-2 text-espresso hover:bg-oat"
                      >
                        <Plus className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>

                  <div className="space-y-2">
                    <p className="text-xs font-bold text-espresso">
                      {t("tastings.ratingModeLabel")}
                    </p>
                    <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-espresso">
                      <input
                        type="checkbox"
                        checked={!useExplicitRating}
                        onChange={(e) => setUseExplicitRating(!e.target.checked)}
                        className="h-4 w-4 accent-terracotta"
                      />
                      <span>{t("tastings.letAgentInfer")}</span>
                    </label>

                    {useExplicitRating && (
                      <div className="pt-1">
                        <StarRatingInput
                          value={guidedRating}
                          onChange={setGuidedRating}
                          label={t("tastings.ratingLabel")}
                        />
                      </div>
                    )}
                  </div>
                </div>

                {guidedError && (
                  <p
                    role="alert"
                    className="rounded-xl border border-berry/25 bg-berry-soft px-4 py-2.5 text-xs font-semibold text-berry"
                  >
                    {guidedError}
                  </p>
                )}

                {guidedSuccess && (
                  <p
                    role="status"
                    className="inline-flex items-center gap-2 rounded-xl border border-sage/25 bg-sage-soft px-4 py-2.5 text-xs font-semibold text-sage"
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    {t("tastings.guidedSuccess")}
                  </p>
                )}

                <div className="flex justify-end">
                  <button
                    type="submit"
                    disabled={submittingGuided}
                    className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {submittingGuided ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Sparkles className="h-4 w-4" />
                    )}
                    {submittingGuided
                      ? t("tastings.submittingGuided")
                      : t("tastings.submitGuided")}
                  </button>
                </div>
              </form>
            )
          )}
        </div>
      ) : (
        <form
          onSubmit={(e) => {
            void handleManualSubmit(e);
          }}
          className="mt-5 space-y-4"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="manual-cup-count"
                className="mb-1.5 block text-xs font-bold text-espresso"
              >
                {t("tastings.cupCountLabel")}
              </label>
              <input
                id="manual-cup-count"
                type="number"
                min={1}
                required
                value={manualCupCount}
                onChange={(e) =>
                  setManualCupCount(Math.max(1, Number.parseInt(e.target.value, 10) || 1))
                }
                className="w-28 rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2 text-sm font-bold tabular-nums text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <p className="mb-1.5 text-xs font-bold text-espresso">
                {t("tastings.ratingLabel")}
              </p>
              <StarRatingInput
                value={manualRating}
                onChange={setManualRating}
                label={t("tastings.ratingLabel")}
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="manual-flavor-input"
              className="mb-1.5 block text-xs font-bold text-espresso"
            >
              {t("tastings.flavorNotesLabel")}
            </label>
            <div className="flex gap-2">
              <input
                id="manual-flavor-input"
                type="text"
                value={noteInput}
                onChange={(e) => setNoteInput(e.target.value)}
                onKeyDown={handleNoteKeyDown}
                placeholder={t("tastings.flavorNotesPlaceholder")}
                className="flex-1 rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              />
              <button
                type="button"
                onClick={() => addFlavorNote(noteInput)}
                className="cursor-pointer rounded-xl border border-stone-border bg-white px-3.5 py-2 text-xs font-semibold text-espresso hover:bg-oat"
              >
                {t("tastings.addNote")}
              </button>
            </div>

            {manualNotes.length > 0 && (
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {manualNotes.map((note) => (
                  <span
                    key={note}
                    className="inline-flex items-center gap-1 rounded-full bg-crema-soft px-3 py-1 text-xs font-semibold text-roast"
                  >
                    {note}
                    <button
                      type="button"
                      aria-label={`Remove ${note}`}
                      onClick={() =>
                        setManualNotes((prev) => prev.filter((item) => item !== note))
                      }
                      className="cursor-pointer rounded-full p-0.5 hover:bg-roast/10"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>

          <div>
            <label
              htmlFor="manual-comments"
              className="mb-1.5 block text-xs font-bold text-espresso"
            >
              {t("tastings.commentsLabel")}
            </label>
            <textarea
              id="manual-comments"
              rows={3}
              value={manualComments}
              onChange={(e) => setManualComments(e.target.value)}
              placeholder={t("tastings.commentsPlaceholder")}
              className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
            />
          </div>

          {manualError && (
            <p
              role="alert"
              className="rounded-xl border border-berry/25 bg-berry-soft px-4 py-2.5 text-xs font-semibold text-berry"
            >
              {manualError}
            </p>
          )}

          {manualNotice && (
            <p
              role="status"
              className="inline-flex items-center gap-2 rounded-xl border border-sage/25 bg-sage-soft px-4 py-2.5 text-xs font-semibold text-sage"
            >
              <CheckCircle2 className="h-4 w-4" />
              {manualNotice}
            </p>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            {existingTasting ? (
              <button
                type="button"
                disabled={deleting || savingManual}
                onClick={() => {
                  void handleDeleteTasting();
                }}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-berry/25 bg-white px-3.5 py-2 text-xs font-semibold text-berry hover:bg-berry-soft"
              >
                <Trash2 className="h-3.5 w-3.5" />
                {deleting ? t("app.deleting") : t("tastings.deleteMyTasting")}
              </button>
            ) : (
              <span />
            )}

            <button
              type="submit"
              disabled={savingManual || deleting}
              className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-60"
            >
              {savingManual && <Loader2 className="h-4 w-4 animate-spin" />}
              {savingManual ? t("tastings.savingManual") : t("tastings.saveManual")}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
