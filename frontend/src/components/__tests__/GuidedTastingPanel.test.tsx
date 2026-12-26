import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import type { CupTastingOut, TastingAgentQuestionsOut } from "../../api/types";
import { AppProvider } from "../../contexts/AppContext";
import { GuidedTastingPanel } from "../GuidedTastingPanel";
import { LanguageSwitcher } from "../LanguageSwitcher";

const SPANISH_INTERMEDIATE_QUESTIONS: TastingAgentQuestionsOut = {
  brew_round_id: "brew-123",
  knowledge_level: 3,
  knowledge_tier: "intermediate",
  language: "es",
  cup_count_default: 1,
  questions: [
    {
      id: "q1",
      prompt: "¿Qué familias de notas destacan en este Pink Bourbon?",
      input_type: "multi_select",
      options: ["Cítricos", "Floral", "Chocolate"],
      placeholder: null,
    },
    {
      id: "q2",
      prompt: "¿Cómo calificarías el balance en V60 (1:16)?",
      input_type: "single_select",
      options: ["Excepcional (5/5)", "Muy balanceada (4/5)"],
      placeholder: null,
    },
    {
      id: "q3",
      prompt: "Describe el aroma y el retrogusto:",
      input_type: "open",
      options: [],
      placeholder: "Ej. Acidez jugosa al enfriar...",
    },
  ],
};

const ENGLISH_INTERMEDIATE_QUESTIONS: TastingAgentQuestionsOut = {
  ...SPANISH_INTERMEDIATE_QUESTIONS,
  language: "en",
  questions: [
    {
      id: "q1",
      prompt: "Which flavor families stand out in this Pink Bourbon?",
      input_type: "multi_select",
      options: ["Citrus", "Floral", "Chocolate"],
      placeholder: null,
    },
    {
      id: "q2",
      prompt: "How would you rate the balance on V60 (1:16)?",
      input_type: "single_select",
      options: ["Exceptional (5/5)", "Well-balanced (4/5)"],
      placeholder: null,
    },
    {
      id: "q3",
      prompt: "Describe the aroma and aftertaste:",
      input_type: "open",
      options: [],
      placeholder: "e.g. Juicy acidity as it cools...",
    },
  ],
};

describe("GuidedTastingPanel (Google ADK dynamic questions)", () => {
  it("renders multi_select, single_select, and open inputs, validates answers, submits to ADK, and reloads in English", async () => {
    vi.spyOn(apiClient, "getMeta").mockImplementation(async (lang) => ({
      language: lang ?? "es",
      default_language: "es",
      supported_languages: [
        { code: "es", label: "Español" },
        { code: "en", label: "English" },
      ],
      grind_sizes: [{ value: "medium_fine", label: "Media-fina" }],
      milk_types: [{ value: "oat", label: "Leche de avena" }],
      drink_preparations: [{ label: "Capuchino", category: "milk" }],
      knowledge_levels: [
        { level: 3, tier: "intermediate", label: "Intermedio" },
      ],
      group_roles: [],
      coffee_roles: [],
    }));

    const questionsSpy = vi
      .spyOn(apiClient, "getGuidedTastingQuestions")
      .mockImplementation(async (_brewId, lang) =>
        lang === "en" ? ENGLISH_INTERMEDIATE_QUESTIONS : SPANISH_INTERMEDIATE_QUESTIONS,
      );

    const savedTasting: CupTastingOut = {
      id: "tasting-1",
      group_id: "group-1",
      brew_round_id: "brew-123",
      taster: { id: "user-1", display_name: "Andrés Flores", avatar_url: null },
      cup_count: 2,
      rating: 5,
      flavor_notes: ["Cítricos", "Floral"],
      comments: "Acidez brillante a jazmín y naranja dulce.",
      created_at: "2026-12-20T15:00:00Z",
      updated_at: "2026-12-20T15:00:00Z",
    };
    const submitSpy = vi
      .spyOn(apiClient, "submitGuidedTasting")
      .mockResolvedValue(savedTasting);

    const onSaved = vi.fn();
    const user = userEvent.setup();

    render(
      <AppProvider>
        <LanguageSwitcher />
        <GuidedTastingPanel
          brewId="brew-123"
          existingTasting={null}
          onTastingSaved={onSaved}
          onTastingDeleted={vi.fn()}
        />
      </AppProvider>,
    );

    await waitFor(() => {
      expect(
        screen.getByText("¿Qué familias de notas destacan en este Pink Bourbon?"),
      ).toBeInTheDocument();
    });

    // Incomplete submission triggers validation guard
    await user.click(screen.getByRole("button", { name: /Enviar respuestas al agente/i }));
    expect(
      screen.getByText("Por favor responde las 3 preguntas antes de enviar tu cata."),
    ).toBeInTheDocument();
    expect(submitSpy).not.toHaveBeenCalled();

    // Answer Q1 (multi_select: select 2 chips)
    await user.click(screen.getByRole("button", { name: "Cítricos" }));
    await user.click(screen.getByRole("button", { name: "Floral" }));

    // Answer Q2 (single_select)
    await user.click(screen.getByRole("button", { name: "Excepcional (5/5)" }));

    // Answer Q3 (open textarea)
    await user.type(
      screen.getByLabelText("Describe el aroma y el retrogusto:"),
      "Aroma floral intenso y final limpio a miel",
    );

    // Increase cups to 2
    await user.click(screen.getByRole("button", { name: "Increase cups" }));

    // Submit to ADK endpoint
    await user.click(screen.getByRole("button", { name: /Enviar respuestas al agente/i }));

    await waitFor(() => {
      expect(submitSpy).toHaveBeenCalledTimes(1);
    });
    expect(submitSpy).toHaveBeenCalledWith("brew-123", {
      cup_count: 2,
      rating: null,
      answers: [
        {
          question_id: "q1",
          prompt: "¿Qué familias de notas destacan en este Pink Bourbon?",
          input_type: "multi_select",
          selected_options: ["Cítricos", "Floral"],
          open_answer: "",
        },
        {
          question_id: "q2",
          prompt: "¿Cómo calificarías el balance en V60 (1:16)?",
          input_type: "single_select",
          selected_options: ["Excepcional (5/5)"],
          open_answer: "",
        },
        {
          question_id: "q3",
          prompt: "Describe el aroma y el retrogusto:",
          input_type: "open",
          selected_options: [],
          open_answer: "Aroma floral intenso y final limpio a miel",
        },
      ],
    });
    expect(onSaved).toHaveBeenCalledWith(savedTasting);

    // Switch language to English and verify ADK questions reload in English
    await user.click(screen.getByRole("button", { name: "EN" }));
    await waitFor(() => {
      expect(
        screen.getByText("Which flavor families stand out in this Pink Bourbon?"),
      ).toBeInTheDocument();
    });
    expect(questionsSpy).toHaveBeenCalledWith("brew-123", "en");
  });
});
