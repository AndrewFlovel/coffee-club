"""Google ADK multi-agent pipeline for adaptive cup-tasting questions and DB payload formatting."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from dataclasses import asdict, dataclass
from typing import Any
from uuid import UUID, uuid4

from django.conf import settings
from django.utils import translation
from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.models import BaseLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import ToolContext
from google.genai import types
from pydantic import BaseModel, Field, ValidationError

from coffee.i18n import get_knowledge_level_label, normalize_language
from coffee.models import BrewRound, GrindSize, Language, MilkType, UserProfile
from coffee.schemas import (
    CupTastingUpsertIn,
    KnowledgeTier,
    QuestionInputType,
    TastingAgentQuestionsOut,
    TastingAgentSubmitIn,
    TastingQuestionOut,
    resolve_knowledge_tier,
)

logger = logging.getLogger(__name__)

ADK_APP_NAME = "coffee_club_tasting_agent"

_RATING_FRACTION_RE = re.compile(r"(?<!\d)([1-5])\s*/\s*5(?!\d)")


class TastingAgentError(Exception):
    """Base error raised when the guided tasting agent pipeline cannot complete."""


class TastingAgentValidationError(TastingAgentError):
    """Raised when agent-formatted tasting data fails backend Pydantic validation."""


@dataclass(frozen=True, slots=True)
class TasterBrewContext:
    """Thread-safe snapshot of user profile and brew metadata passed into ADK session state."""

    user_id: UUID
    display_name: str
    knowledge_level: int
    knowledge_tier: KnowledgeTier
    knowledge_level_label: str
    language: Language
    brew_round_id: UUID
    coffee_origin: str
    coffee_roaster: str
    coffee_varietal_or_process: str
    method_name: str
    grind_size: str
    grind_size_label: str
    dose_yield_ratio: str
    with_milk_or_other: bool = False
    drink_preparation: str | None = None
    milk_type: str | None = None
    milk_type_label: str | None = None

    def to_state_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["user_id"] = str(self.user_id)
        payload["brew_round_id"] = str(self.brew_round_id)
        payload["language"] = self.language.value
        return payload


class AgentQuestionLLMItem(BaseModel):
    """Structured single question schema for ADK LlmAgent output_schema."""

    id: str = Field(description="Unique question identifier: 'q1', 'q2', or 'q3'")
    prompt: str = Field(description="Question prompt written in the target language")
    input_type: QuestionInputType = Field(
        description="Form control type: 'single_select', 'multi_select', or 'open'"
    )
    options: list[str] = Field(
        default_factory=list,
        description="Options list when input_type is single_select or multi_select; empty for open",
    )
    placeholder: str | None = Field(
        default=None,
        description="Optional input placeholder when input_type is open; null otherwise",
    )


class AgentQuestionListLLMOut(BaseModel):
    """Structured 3-question container enforced by ADK output_schema."""

    questions: list[AgentQuestionLLMItem] = Field(
        description="Exactly 3 adaptive cup-tasting questions tailored to knowledge_level (0-5)"
    )


class AgentFormattedTastingLLMOut(BaseModel):
    """Structured tasting record produced by the ADK submission formatter agent."""

    rating: int = Field(description="Overall cup rating integer from 1 (lowest) to 5 (highest)")
    flavor_notes: list[str] = Field(
        default_factory=list,
        description="Concise list of flavor descriptors in the target language",
    )
    comments: str = Field(
        description="Coherent tasting note summary synthesized from the user's answers"
    )


def build_taster_brew_context(
    *,
    user: UserProfile,
    brew_round: BrewRound,
    language: str | None = None,
) -> TasterBrewContext:
    """Capture user knowledge_level (0-5) and brew metadata on the Django ORM thread."""
    normalized_lang = normalize_language(language or user.preferred_language)
    lang_enum = Language(normalized_lang)
    level = max(0, min(5, int(user.knowledge_level)))
    tier = resolve_knowledge_tier(level)
    level_label = get_knowledge_level_label(level, lang=normalized_lang)

    with translation.override(normalized_lang):
        try:
            grind_label = str(GrindSize(brew_round.grind_size).label)
        except ValueError:
            grind_label = brew_round.grind_size

        milk_label: str | None = None
        if brew_round.milk_type:
            try:
                milk_label = str(MilkType(brew_round.milk_type).label)
            except ValueError:
                milk_label = brew_round.milk_type

    coffee = brew_round.coffee
    return TasterBrewContext(
        user_id=user.id,
        display_name=user.display_name,
        knowledge_level=level,
        knowledge_tier=tier,
        knowledge_level_label=level_label,
        language=lang_enum,
        brew_round_id=brew_round.id,
        coffee_origin=coffee.origin,
        coffee_roaster=coffee.roaster,
        coffee_varietal_or_process=coffee.varietal_or_process,
        method_name=brew_round.method_name,
        grind_size=brew_round.grind_size,
        grind_size_label=grind_label,
        dose_yield_ratio=brew_round.dose_yield_ratio,
        with_milk_or_other=brew_round.with_milk_or_other,
        drink_preparation=brew_round.drink_preparation,
        milk_type=brew_round.milk_type,
        milk_type_label=milk_label,
    )


def read_taster_profile_and_brew_context(tool_context: ToolContext) -> dict[str, Any]:
    """Read the authenticated user's profile knowledge_level (0-5) and current brew details."""
    return dict(tool_context.state.get("taster_brew_context", {}))


def read_tasting_submission_context(tool_context: ToolContext) -> dict[str, Any]:
    """Read the user's knowledge_level (0-5), brew details, and 3 tasting answers."""
    return dict(tool_context.state.get("tasting_submission_context", {}))


def _resolve_adk_model(model_override: str | BaseLlm | None = None) -> str | BaseLlm | None:
    """Resolve configured Gemini/Vertex model for Google ADK, or None when unconfigured."""
    if model_override is not None:
        return model_override

    use_vertex = bool(getattr(settings, "GOOGLE_GENAI_USE_VERTEXAI", False))
    api_key = (
        getattr(settings, "GEMINI_API_KEY", "")
        or os.environ.get("GEMINI_API_KEY", "")
        or os.environ.get("GOOGLE_API_KEY", "")
    ).strip()
    gcp_project = (
        getattr(settings, "GOOGLE_CLOUD_PROJECT", "") or os.environ.get("GOOGLE_CLOUD_PROJECT", "")
    ).strip()
    gcp_location = (
        getattr(settings, "GOOGLE_CLOUD_LOCATION", "us-central1") or "us-central1"
    ).strip()

    if use_vertex:
        if not gcp_project:
            return None
        os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "TRUE"
        os.environ["GOOGLE_CLOUD_PROJECT"] = gcp_project
        os.environ["GOOGLE_CLOUD_LOCATION"] = gcp_location
    else:
        if not api_key:
            return None
        os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "FALSE"
        os.environ["GOOGLE_API_KEY"] = api_key
        os.environ["GEMINI_API_KEY"] = api_key

    return (getattr(settings, "ADK_MODEL", "gemini-2.5-flash") or "gemini-2.5-flash").strip()


def _extract_structured_output(
    *,
    session_state: dict[str, Any],
    output_key: str,
    agent_texts: list[str],
) -> dict[str, Any]:
    """Extract a JSON dictionary from ADK session state or final agent response text."""
    stored = session_state.get(output_key)
    if isinstance(stored, BaseModel):
        return stored.model_dump()
    if isinstance(stored, dict):
        return stored
    if isinstance(stored, str) and stored.strip():
        parsed = json.loads(stored)
        if isinstance(parsed, dict):
            return parsed

    for text in reversed(agent_texts):
        cleaned = text.strip()
        if not cleaned:
            continue
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed

    raise TastingAgentError(f"ADK agent did not produce structured output for '{output_key}'")


def _format_drink_phrase(context: TasterBrewContext) -> str | None:
    if not (context.with_milk_or_other and context.drink_preparation):
        return None
    if context.milk_type_label:
        return f"{context.drink_preparation} ({context.milk_type_label.lower()})"
    return context.drink_preparation


def _tier_question_instruction(
    tier: KnowledgeTier,
    language: Language,
    context: TasterBrewContext | None = None,
) -> str:
    lang_name = "Spanish (es)" if language == Language.ES else "English (en)"
    if tier == "beginner":
        tier_rule = (
            "Knowledge tier is BEGINNER (level 0-1). All 3 questions MUST use selectable "
            "options ('single_select' or 'multi_select') with 4-5 everyday, approachable "
            "choices and ZERO technical coffee jargon. Cover: (q1) familiar flavors, "
            "(q2) mouthfeel/sweetness/bitterness, (q3) overall enjoyment with 1-5 cues."
        )
    elif tier == "intermediate":
        tier_rule = (
            "Knowledge tier is INTERMEDIATE (level 2-3). Format EXACTLY 2 selectable "
            "questions ('single_select' or 'multi_select' with 4-5 options covering "
            "flavor-wheel categories and balance/rating) and EXACTLY 1 'open' text "
            "question with a helpful placeholder."
        )
    else:
        tier_rule = (
            "Knowledge tier is ADVANCED (level 4-5). Format 1 technical SCA sensory "
            "'multi_select' question (specific varietal/process descriptors) and 2 'open' "
            "sensory analysis questions (acidity/mouthfeel/extraction structure and "
            "aftertaste/terroir/overall impression) with placeholders."
        )

    drink_rule = ""
    if context is not None:
        drink_phrase = _format_drink_phrase(context)
        if drink_phrase:
            drink_rule = (
                f" This brew is a milk/specialty beverage: {drink_phrase} prepared over "
                f"{context.method_name} ({context.dose_yield_ratio}). Tailor questions to how "
                "the coffee integrates with the milk or mixer (sweetness, creaminess/microfoam "
                "or refreshing balance, and how the coffee character cuts through)."
            )

    return (
        f"Write every prompt, option, and placeholder strictly in {lang_name}. "
        f"{tier_rule}{drink_rule} Use question ids 'q1', 'q2', and 'q3'."
    )


async def _run_adk_question_pipeline_async(
    context: TasterBrewContext,
    model: str | BaseLlm,
) -> dict[str, Any]:
    """Execute the two-agent Google ADK SequentialAgent pipeline to generate 3 questions."""
    profile_reader = LlmAgent(
        name="TasterProfileReaderAgent",
        model=model,
        instruction=(
            "Call `read_taster_profile_and_brew_context` to inspect the user's `knowledge_level` "
            "(rated 0 to 5), `knowledge_tier`, `language`, and coffee/brew parameters, then "
            "summarize those exact parameters for the question formatter."
        ),
        tools=[read_taster_profile_and_brew_context],
        output_key="taster_context_summary",
        disallow_transfer_to_parent=True,
        disallow_transfer_to_peers=True,
    )

    question_formatter = LlmAgent(
        name="TastingQuestionFormatterAgent",
        model=model,
        instruction=(
            "Based on the taster profile and brew details gathered in the previous step "
            "({taster_context_summary}), generate exactly 3 cup-tasting questions matching "
            "the schema. "
            + _tier_question_instruction(context.knowledge_tier, context.language, context)
        ),
        output_schema=AgentQuestionListLLMOut,
        output_key="formatted_questions",
        disallow_transfer_to_parent=True,
        disallow_transfer_to_peers=True,
    )

    pipeline = SequentialAgent(
        name="TastingQuestionPipeline",
        description="Reads user knowledge_level (0-5) and formats 3 adaptive tasting questions.",
        sub_agents=[profile_reader, question_formatter],
    )

    session_service = InMemorySessionService()
    runner = Runner(
        agent=pipeline,
        app_name=ADK_APP_NAME,
        session_service=session_service,
    )
    user_id = str(context.user_id)
    session_id = f"questions-{uuid4()}"
    await session_service.create_session(
        app_name=ADK_APP_NAME,
        user_id=user_id,
        session_id=session_id,
        state={"taster_brew_context": context.to_state_dict()},
    )

    user_msg = types.Content(
        role="user",
        parts=[
            types.Part.from_text(
                text=(
                    f"Prepare 3 cup-tasting questions in '{context.language.value}' for "
                    f"brew_round_id={context.brew_round_id}."
                )
            )
        ],
    )

    formatter_texts: list[str] = []
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=user_msg,
    ):
        if (
            event.author == "TastingQuestionFormatterAgent"
            and event.content
            and event.content.parts
        ):
            for part in event.content.parts:
                if getattr(part, "text", None):
                    formatter_texts.append(part.text)

    updated_session = await session_service.get_session(
        app_name=ADK_APP_NAME,
        user_id=user_id,
        session_id=session_id,
    )
    final_state = dict(updated_session.state) if updated_session is not None else {}
    return _extract_structured_output(
        session_state=final_state,
        output_key="formatted_questions",
        agent_texts=formatter_texts,
    )


async def _run_adk_submission_pipeline_async(
    context: TasterBrewContext,
    submission: TastingAgentSubmitIn,
    model: str | BaseLlm,
) -> dict[str, Any]:
    """Execute the Google ADK SequentialAgent pipeline to format answers for DB insertion."""
    lang_name = "Spanish (es)" if context.language == Language.ES else "English (en)"
    explicit_rating_note = (
        f"The user explicitly selected rating={submission.rating}; keep rating={submission.rating}."
        if submission.rating is not None
        else (
            "Infer an integer rating from 1 to 5 based on the user's enjoyment "
            "and sensory evaluation."
        )
    )

    submission_reader = LlmAgent(
        name="TastingSubmissionReaderAgent",
        model=model,
        instruction=(
            "Call `read_tasting_submission_context` to inspect the user's knowledge_level (0-5), "
            "language, brew metadata, and 3 answered questions, then summarize the key flavor "
            "descriptors, tasting notes, and rating signals."
        ),
        tools=[read_tasting_submission_context],
        output_key="submission_context_summary",
        disallow_transfer_to_parent=True,
        disallow_transfer_to_peers=True,
    )

    db_formatter = LlmAgent(
        name="CupTastingDatabaseFormatterAgent",
        model=model,
        instruction=(
            "Transform the summarized tasting answers ({submission_context_summary}) into the "
            f"database schema strictly in {lang_name}. {explicit_rating_note} "
            "Extract concise, non-empty flavor tags into `flavor_notes` (do not invent flavors "
            "not implied by the user) and synthesize a natural, faithful summary in `comments`."
        ),
        output_schema=AgentFormattedTastingLLMOut,
        output_key="formatted_tasting",
        disallow_transfer_to_parent=True,
        disallow_transfer_to_peers=True,
    )

    pipeline = SequentialAgent(
        name="TastingSubmissionPipeline",
        description="Formats user tasting answers into a structured CupTasting record.",
        sub_agents=[submission_reader, db_formatter],
    )

    session_service = InMemorySessionService()
    runner = Runner(
        agent=pipeline,
        app_name=ADK_APP_NAME,
        session_service=session_service,
    )
    user_id = str(context.user_id)
    session_id = f"submit-{uuid4()}"
    submission_state = {
        "taster": context.to_state_dict(),
        "cup_count": submission.cup_count,
        "explicit_rating": submission.rating,
        "answers": [answer.model_dump() for answer in submission.answers],
    }
    await session_service.create_session(
        app_name=ADK_APP_NAME,
        user_id=user_id,
        session_id=session_id,
        state={"tasting_submission_context": submission_state},
    )

    user_msg = types.Content(
        role="user",
        parts=[
            types.Part.from_text(
                text=(
                    f"Format the 3 cup-tasting answers in '{context.language.value}' "
                    f"for database upload (brew_round_id={context.brew_round_id})."
                )
            )
        ],
    )

    formatter_texts: list[str] = []
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=user_msg,
    ):
        if (
            event.author == "CupTastingDatabaseFormatterAgent"
            and event.content
            and event.content.parts
        ):
            for part in event.content.parts:
                if getattr(part, "text", None):
                    formatter_texts.append(part.text)

    updated_session = await session_service.get_session(
        app_name=ADK_APP_NAME,
        user_id=user_id,
        session_id=session_id,
    )
    final_state = dict(updated_session.state) if updated_session is not None else {}
    return _extract_structured_output(
        session_state=final_state,
        output_key="formatted_tasting",
        agent_texts=formatter_texts,
    )


def _fallback_questions(context: TasterBrewContext) -> list[dict[str, Any]]:
    """Deterministic bilingual (ES/EN) 3-question templates per knowledge tier."""
    is_en = context.language == Language.EN
    tier = context.knowledge_tier
    drink_phrase = _format_drink_phrase(context)

    if tier == "beginner":
        if is_en:
            prep_context = (
                f"served as a {drink_phrase} over {context.method_name}"
                if drink_phrase
                else f"brewed on {context.method_name}"
            )
            palate_options = (
                [
                    "Creamy and sweet",
                    "Smooth with clear coffee flavor",
                    "Rich and bold",
                    "Refreshing and balanced",
                    "A little too milky or bitter",
                ]
                if drink_phrase
                else [
                    "Light and smooth",
                    "Sweet and balanced",
                    "Rich and full-bodied",
                    "Bright and refreshing",
                    "Slightly bitter",
                ]
            )
            return [
                {
                    "id": "q1",
                    "prompt": (
                        f"Which familiar flavors does this {context.coffee_origin} coffee "
                        f"{prep_context} remind you of?"
                    ),
                    "input_type": "multi_select",
                    "options": [
                        "Chocolate or cocoa",
                        "Sweet fruits or citrus",
                        "Caramel or honey",
                        "Nuts or almonds",
                        "Smooth and toasty",
                    ],
                },
                {
                    "id": "q2",
                    "prompt": (
                        f"How does this {drink_phrase} feel on your palate?"
                        if drink_phrase
                        else "How does the cup feel on your palate?"
                    ),
                    "input_type": "single_select",
                    "options": palate_options,
                },
                {
                    "id": "q3",
                    "prompt": "How much did you enjoy this cup overall?",
                    "input_type": "single_select",
                    "options": [
                        "Loved it, would drink another right now (5/5)",
                        "Really good, enjoyed it a lot (4/5)",
                        "Nice and pleasant (3/5)",
                        "Just okay, not quite my style (2/5)",
                        "Did not enjoy it (1/5)",
                    ],
                },
            ]
        prep_context = (
            f"preparado como {drink_phrase} sobre {context.method_name}"
            if drink_phrase
            else f"preparado en {context.method_name}"
        )
        palate_options = (
            [
                "Cremosa y dulce",
                "Suave con buen sabor a café",
                "Intensa y con cuerpo",
                "Refrescante y equilibrada",
                "Muy lechosa o un poco amarga",
            ]
            if drink_phrase
            else [
                "Suave y ligera",
                "Dulce y equilibrada",
                "Intensa y con cuerpo",
                "Refrescante con toque frutal",
                "Un poco amarga",
            ]
        )
        return [
            {
                "id": "q1",
                "prompt": (
                    f"¿Qué sabores familiares te recuerda este café de {context.coffee_origin} "
                    f"{prep_context}?"
                ),
                "input_type": "multi_select",
                "options": [
                    "Chocolate o cacao",
                    "Frutas dulces o cítricos",
                    "Caramelo o miel",
                    "Nueces o almendras",
                    "Suave y tostado",
                ],
            },
            {
                "id": "q2",
                "prompt": (
                    f"¿Cómo sientes este {drink_phrase} en boca?"
                    if drink_phrase
                    else "¿Cómo sientes la bebida en boca?"
                ),
                "input_type": "single_select",
                "options": palate_options,
            },
            {
                "id": "q3",
                "prompt": "¿Cuánto disfrutaste esta taza en general?",
                "input_type": "single_select",
                "options": [
                    "Me encantó, repetiría ahora mismo (5/5)",
                    "Muy rica, la disfruté mucho (4/5)",
                    "Agradable, estuvo bien (3/5)",
                    "Regular, no es del todo mi estilo (2/5)",
                    "No me gustó (1/5)",
                ],
            },
        ]

    if tier == "intermediate":
        if is_en:
            balance_prompt = (
                f"In this {drink_phrase} over {context.method_name} ({context.dose_yield_ratio}), "
                "how well do the coffee and milk or mixer balance?"
                if drink_phrase
                else (
                    f"In this {context.method_name} brew ({context.dose_yield_ratio}), "
                    "how would you rate its balance and overall cup?"
                )
            )
            return [
                {
                    "id": "q1",
                    "prompt": (
                        f"Which flavor families stand out in this "
                        f"{context.coffee_varietal_or_process} from {context.coffee_roaster}?"
                    ),
                    "input_type": "multi_select",
                    "options": [
                        "Citrus (orange, lemon, bergamot)",
                        "Stone fruit or berries",
                        "Floral (jasmine, orange blossom)",
                        "Chocolate, brown sugar, or caramel",
                        "Toasted nuts or sweet spices",
                    ],
                },
                {
                    "id": "q2",
                    "prompt": balance_prompt,
                    "input_type": "single_select",
                    "options": [
                        "Exceptional: vibrant acidity, high sweetness, clean cup (5/5)",
                        "Well-balanced: pleasant sweetness and body (4/5)",
                        "Solid: decent balance though slightly flat (3/5)",
                        "Unbalanced: under-extracted or slightly astringent (2/5)",
                        "Flawed or unpleasant cup (1/5)",
                    ],
                },
                {
                    "id": "q3",
                    "prompt": (
                        "In your own words, describe the aroma, texture/integration, or "
                        "aftertaste:"
                        if drink_phrase
                        else (
                            "In your own words, describe the aroma, how it evolves as it cools, "
                            "or the aftertaste:"
                        )
                    ),
                    "input_type": "open",
                    "options": [],
                    "placeholder": (
                        "e.g. Silky microfoam, sweet cocoa cuts through nicely, clean finish..."
                        if drink_phrase
                        else (
                            "e.g. Sweet aroma upfront, juicy acidity as it cools, "
                            "clean cocoa finish..."
                        )
                    ),
                },
            ]
        balance_prompt = (
            f"En este {drink_phrase} sobre {context.method_name} ({context.dose_yield_ratio}), "
            "¿qué tan bien se equilibran el café y la leche o complemento?"
            if drink_phrase
            else (
                f"En esta preparación {context.method_name} ({context.dose_yield_ratio}), "
                "¿cómo calificarías el balance y la taza?"
            )
        )
        return [
            {
                "id": "q1",
                "prompt": (
                    f"¿Qué familias de notas destacan en este "
                    f"{context.coffee_varietal_or_process} de {context.coffee_roaster}?"
                ),
                "input_type": "multi_select",
                "options": [
                    "Cítricos (naranja, limón, bergamota)",
                    "Frutas de hueso o frutos rojos",
                    "Floral (jazmín, flor de azahar)",
                    "Chocolate, panela o caramelo",
                    "Frutos secos o especias dulces",
                ],
            },
            {
                "id": "q2",
                "prompt": balance_prompt,
                "input_type": "single_select",
                "options": [
                    "Excepcional: acidez vibrante, dulzor alto y taza limpia (5/5)",
                    "Muy balanceada: dulzura agradable y buen cuerpo (4/5)",
                    "Correcta: balance aceptable aunque algo plana (3/5)",
                    "Desbalanceada: subextraída o ligeramente astringente (2/5)",
                    "Defectuosa o desagradable en taza (1/5)",
                ],
            },
            {
                "id": "q3",
                "prompt": (
                    "Describe con tus palabras el aroma, la integración/textura o el retrogusto:"
                    if drink_phrase
                    else (
                        "Describe con tus palabras el aroma, la evolución al enfriar "
                        "o el retrogusto:"
                    )
                ),
                "input_type": "open",
                "options": [],
                "placeholder": (
                    "Ej. Microespuma sedosa, el cacao resalta bien sobre la leche y final limpio..."
                    if drink_phrase
                    else (
                        "Ej. Aroma dulce al inicio, acidez jugosa al enfriar "
                        "y final limpio a cacao..."
                    )
                ),
            },
        ]

    # Advanced tier (levels 4-5): 1 technical SCA multi_select + 2 open sensory analysis prompts
    if is_en:
        structure_prompt = (
            f"Evaluate how the {context.method_name} extraction "
            f"({context.grind_size_label.lower()} grind, {context.dose_yield_ratio} ratio) "
            f"integrates in this {drink_phrase} "
            "(sweetness, texture/microfoam or balance, and cut-through):"
            if drink_phrase
            else (
                f"Evaluate acidity structure, mouthfeel/body, and extraction "
                f"({context.method_name}, {context.grind_size_label.lower()} grind, "
                f"{context.dose_yield_ratio} ratio):"
            )
        )
        return [
            {
                "id": "q1",
                "prompt": (
                    f"Select the primary SCA sensory descriptors perceived "
                    f"({context.coffee_origin} — {context.coffee_varietal_or_process}):"
                ),
                "input_type": "multi_select",
                "options": [
                    "Bergamot / bright citrus",
                    "Jasmine / white floral",
                    "Ripe stone fruit / tropical fruit",
                    "Red berry / malic-tartaric acidity",
                    "Panela / honey / clean caramel",
                    "Fine cacao / roasted hazelnut",
                ],
            },
            {
                "id": "q2",
                "prompt": structure_prompt,
                "input_type": "open",
                "options": [],
                "placeholder": (
                    "e.g. Bright malic acidity, silky medium body, "
                    "even extraction without astringency..."
                ),
            },
            {
                "id": "q3",
                "prompt": (
                    "Describe the aftertaste, origin/process expression, and overall cup "
                    "assessment (you may include a 1-5 score):"
                ),
                "input_type": "open",
                "options": [],
                "placeholder": (
                    "e.g. Long jasmine and honey finish, true to washed terroir; "
                    "outstanding cup (5/5)..."
                ),
            },
        ]
    structure_prompt = (
        f"Evalúa cómo se integra la extracción {context.method_name} "
        f"(molienda {context.grind_size_label.lower()}, ratio {context.dose_yield_ratio}) en este "
        f"{drink_phrase} (dulzor, textura/microespuma o balance y presencia del café):"
        if drink_phrase
        else (
            f"Evalúa estructura de acidez, textura/cuerpo y extracción "
            f"({context.method_name}, molienda {context.grind_size_label.lower()}, "
            f"ratio {context.dose_yield_ratio}):"
        )
    )
    return [
        {
            "id": "q1",
            "prompt": (
                f"Selecciona los descriptores sensoriales SCA predominantes "
                f"({context.coffee_origin} — {context.coffee_varietal_or_process}):"
            ),
            "input_type": "multi_select",
            "options": [
                "Bergamota / cítrico brillante",
                "Jazmín / floral blanco",
                "Fruta de hueso madura / fruta tropical",
                "Frutos rojos / acidez málica-tartárica",
                "Panela / miel / caramelo limpio",
                "Cacao fino / avellana tostada",
            ],
        },
        {
            "id": "q2",
            "prompt": structure_prompt,
            "input_type": "open",
            "options": [],
            "placeholder": (
                "Ej. Acidez málica brillante, cuerpo sedoso medio, "
                "extracción uniforme sin astringencia..."
            ),
        },
        {
            "id": "q3",
            "prompt": (
                "Describe el posgusto, expresión de origen/proceso y valoración global "
                "(puedes incluir puntaje 1-5):"
            ),
            "input_type": "open",
            "options": [],
            "placeholder": (
                "Ej. Posgusto prolongado a jazmín y miel, fiel al proceso lavado; "
                "taza sobresaliente (5/5)..."
            ),
        },
    ]


def _infer_rating_from_answers(submission: TastingAgentSubmitIn) -> int:
    """Infer a 1..5 rating from option labels or open text when explicit rating is omitted."""
    if submission.rating is not None:
        return submission.rating

    combined_chunks: list[str] = []
    for answer in submission.answers:
        combined_chunks.extend(answer.selected_options)
        if answer.open_answer:
            combined_chunks.append(answer.open_answer)

    combined_text = " ".join(combined_chunks)
    fraction_match = _RATING_FRACTION_RE.search(combined_text)
    if fraction_match:
        return int(fraction_match.group(1))

    lowered = combined_text.casefold()
    negative_1 = (
        "no me gustó",
        "defectuosa",
        "desagradable",
        "did not enjoy",
        "flawed",
        "unpleasant",
    )
    negative_2 = (
        "regular",
        "desbalanceada",
        "astringente",
        "subextraída",
        "just okay",
        "unbalanced",
        "bitter",
        "amarga",
    )
    positive_5 = (
        "me encantó",
        "excepcional",
        "sobresaliente",
        "excelente",
        "loved it",
        "exceptional",
        "outstanding",
        "amazing",
    )
    positive_4 = (
        "muy rica",
        "muy balanceada",
        "disfruté mucho",
        "sedoso",
        "brillante",
        "really good",
        "well-balanced",
        "silky",
        "vibrant",
    )
    neutral_3 = (
        "estuvo bien",
        "agradable",
        "correcta",
        "plana",
        "nice and pleasant",
        "solid",
        "decent",
    )

    if any(token in lowered for token in negative_1):
        return 1
    if any(token in lowered for token in negative_2):
        return 2
    if any(token in lowered for token in positive_5):
        return 5
    if any(token in lowered for token in positive_4):
        return 4
    if any(token in lowered for token in neutral_3):
        return 3
    return 4


def _clean_descriptor_option(option: str) -> str:
    """Strip rating suffixes like '(5/5)' or parenthetical examples from flavor option tags."""
    without_score = re.sub(r"\s*\([1-5]\s*/\s*5\)\s*$", "", option).strip()
    without_examples = re.sub(r"\s*\([^)]*\)\s*$", "", without_score).strip()
    return without_examples or without_score


def _fallback_format_submission(
    context: TasterBrewContext,
    submission: TastingAgentSubmitIn,
) -> dict[str, Any]:
    """Deterministically synthesize {rating, flavor_notes, comments} when LLM is offline."""
    inferred_rating = _infer_rating_from_answers(submission)
    flavor_notes: list[str] = []
    comment_parts: list[str] = []

    for idx, answer in enumerate(submission.answers):
        if answer.input_type == "multi_select":
            for opt in answer.selected_options:
                cleaned_tag = _clean_descriptor_option(opt)
                if cleaned_tag:
                    flavor_notes.append(cleaned_tag)
        elif answer.input_type == "single_select":
            selected = answer.selected_options[0]
            if idx == 0 and not flavor_notes:
                flavor_notes.append(_clean_descriptor_option(selected))
            else:
                cleaned_note = re.sub(r"\s*\([1-5]\s*/\s*5\)\s*$", "", selected).strip()
                if cleaned_note:
                    comment_parts.append(cleaned_note)
        else:
            if answer.open_answer:
                comment_parts.append(answer.open_answer)

    if not flavor_notes:
        known_keywords = (
            "chocolate",
            "cacao",
            "jazmín",
            "jasmine",
            "bergamota",
            "bergamot",
            "cítrico",
            "citrus",
            "caramelo",
            "caramel",
            "miel",
            "honey",
            "panela",
            "frutos rojos",
            "berries",
            "floral",
        )
        joined_open = " ".join(comment_parts).casefold()
        for keyword in known_keywords:
            if keyword in joined_open:
                flavor_notes.append(keyword.capitalize())

    comments = ". ".join(part.rstrip(".") for part in comment_parts if part.strip())
    if comments:
        comments = f"{comments}."

    return {
        "rating": inferred_rating,
        "flavor_notes": flavor_notes,
        "comments": comments,
    }


def generate_tasting_questions(
    context: TasterBrewContext,
    *,
    model_override: str | BaseLlm | None = None,
) -> TastingAgentQuestionsOut:
    """Run Stage 1 of the Google ADK pipeline (with localized fallback) and validate output."""
    resolved_model = _resolve_adk_model(model_override)
    raw_questions: list[dict[str, Any]] | None = None

    if resolved_model is not None:
        try:
            adk_result = asyncio.run(_run_adk_question_pipeline_async(context, resolved_model))
            candidate_list = adk_result.get("questions")
            if isinstance(candidate_list, list):
                candidate_out = TastingAgentQuestionsOut.model_validate(
                    {
                        "brew_round_id": context.brew_round_id,
                        "knowledge_level": context.knowledge_level,
                        "knowledge_tier": context.knowledge_tier,
                        "language": context.language,
                        "cup_count_default": 1,
                        "questions": [
                            TastingQuestionOut.model_validate(item) for item in candidate_list
                        ],
                    }
                )
                return candidate_out
            logger.warning(
                "ADK question output missing 'questions' list; falling back to template."
            )
        except Exception as exc:
            logger.warning(
                "Google ADK question pipeline failed (%s); using localized fallback.",
                exc,
            )

    raw_questions = _fallback_questions(context)
    try:
        return TastingAgentQuestionsOut.model_validate(
            {
                "brew_round_id": context.brew_round_id,
                "knowledge_level": context.knowledge_level,
                "knowledge_tier": context.knowledge_tier,
                "language": context.language,
                "cup_count_default": 1,
                "questions": [TastingQuestionOut.model_validate(item) for item in raw_questions],
            }
        )
    except ValidationError as exc:
        raise TastingAgentError("Failed to validate generated tasting questions") from exc


def validate_formatted_tasting_payload(raw_payload: dict[str, Any]) -> CupTastingUpsertIn:
    """Enforce strict backend Pydantic validation via CupTastingUpsertIn before DB persistence."""
    try:
        return CupTastingUpsertIn.model_validate(raw_payload)
    except ValidationError as exc:
        raise TastingAgentValidationError(
            "Agent-formatted tasting payload failed backend Pydantic validation"
        ) from exc


def format_tasting_submission(
    context: TasterBrewContext,
    submission: TastingAgentSubmitIn,
    *,
    model_override: str | BaseLlm | None = None,
) -> CupTastingUpsertIn:
    """Run Stage 2 of the Google ADK pipeline to format answers, then validate with Pydantic."""
    resolved_model = _resolve_adk_model(model_override)
    formatted_dict: dict[str, Any] | None = None

    if resolved_model is not None:
        try:
            formatted_dict = asyncio.run(
                _run_adk_submission_pipeline_async(context, submission, resolved_model)
            )
        except Exception as exc:
            logger.warning(
                "Google ADK submission formatter failed (%s); using localized fallback.",
                exc,
            )

    if formatted_dict is None:
        formatted_dict = _fallback_format_submission(context, submission)

    resolved_rating = (
        submission.rating if submission.rating is not None else formatted_dict.get("rating")
    )
    candidate_upsert = {
        "cup_count": submission.cup_count,
        "rating": resolved_rating,
        "flavor_notes": formatted_dict.get("flavor_notes", []),
        "comments": formatted_dict.get("comments", ""),
    }
    return validate_formatted_tasting_payload(candidate_upsert)
