"""Tests for Phase 10 Google ADK guided cup-tasting agent pipeline and API endpoints."""

from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from google.adk.models import BaseLlm, LlmRequest, LlmResponse
from google.genai import types
from pydantic import PrivateAttr

from coffee.models import (
    BrewRound,
    CoffeeOfTheWeek,
    CupTasting,
    GrindSize,
    Group,
    MilkType,
    UserProfile,
)
from coffee.schemas import TastingAgentSubmitIn
from coffee.services.tasting_agent import (
    TastingAgentValidationError,
    build_taster_brew_context,
    format_tasting_submission,
    generate_tasting_questions,
)


class FakeAdkTastingLlm(BaseLlm):
    """In-memory Google ADK BaseLlm test double exercising real tool calls & output_schema."""

    model: str = "fake-adk-gemini"
    forced_rating: int | None = None
    _tool_invocations: list[tuple[str, dict[str, Any]]] = PrivateAttr(default_factory=list)

    @property
    def tool_invocations(self) -> list[tuple[str, dict[str, Any]]]:
        return self._tool_invocations

    async def generate_content_async(
        self,
        llm_request: LlmRequest,
        stream: bool = False,
    ) -> AsyncGenerator[LlmResponse, None]:
        tools_dict = llm_request.tools_dict or {}

        # Check whether a tool has already returned a FunctionResponse in this sub-agent's turn
        function_responses: list[tuple[str, dict[str, Any]]] = []
        for content in llm_request.contents or []:
            for part in content.parts or []:
                fn_resp = getattr(part, "function_response", None)
                if fn_resp is not None and fn_resp.name:
                    resp_dict = dict(fn_resp.response or {})
                    function_responses.append((fn_resp.name, resp_dict))

        # Step 1 of SequentialAgent: Sub-agent has tools -> trigger real ADK tool execution first
        if tools_dict and not function_responses:
            tool_name = next(iter(tools_dict.keys()))
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[types.Part.from_function_call(name=tool_name, args={})],
                )
            )
            return

        if tools_dict and function_responses:
            fn_name, fn_payload = function_responses[-1]
            self._tool_invocations.append((fn_name, fn_payload))
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[types.Part.from_text(text=json.dumps(fn_payload, ensure_ascii=False))],
                )
            )
            return

        # Step 2 of SequentialAgent: Formatter sub-agent with output_schema
        sys_instruction = ""
        if llm_request.config and llm_request.config.system_instruction:
            sys_instruction = str(llm_request.config.system_instruction)

        if "Use question ids 'q1', 'q2', and 'q3'" in sys_instruction:
            is_en = "English (en)" in sys_instruction
            if "BEGINNER" in sys_instruction:
                payload = {
                    "questions": [
                        {
                            "id": "q1",
                            "prompt": (
                                "Which flavors do you notice?" if is_en else "¿Qué sabores notas?"
                            ),
                            "input_type": "multi_select",
                            "options": (
                                ["Chocolate", "Fruity", "Sweet caramel"]
                                if is_en
                                else ["Chocolate", "Frutal", "Caramelo dulce"]
                            ),
                        },
                        {
                            "id": "q2",
                            "prompt": "How does it feel?" if is_en else "¿Cómo se siente en boca?",
                            "input_type": "single_select",
                            "options": (
                                ["Smooth", "Balanced", "Strong"]
                                if is_en
                                else ["Suave", "Equilibrado", "Intenso"]
                            ),
                        },
                        {
                            "id": "q3",
                            "prompt": "Did you enjoy it?" if is_en else "¿Te gustó la taza?",
                            "input_type": "single_select",
                            "options": (
                                ["Loved it (5/5)", "Good (4/5)", "Okay (3/5)"]
                                if is_en
                                else ["Me encantó (5/5)", "Muy rica (4/5)", "Normal (3/5)"]
                            ),
                        },
                    ]
                }
            elif "INTERMEDIATE" in sys_instruction:
                payload = {
                    "questions": [
                        {
                            "id": "q1",
                            "prompt": "Flavor wheel families?" if is_en else "¿Familias de sabor?",
                            "input_type": "multi_select",
                            "options": (
                                ["Citrus", "Floral", "Stone fruit"]
                                if is_en
                                else ["Cítricos", "Floral", "Fruta de hueso"]
                            ),
                        },
                        {
                            "id": "q2",
                            "prompt": "Cup balance?" if is_en else "¿Balance de la extracción?",
                            "input_type": "single_select",
                            "options": (
                                ["Vibrant & sweet (5/5)", "Balanced (4/5)", "Flat (3/5)"]
                                if is_en
                                else ["Vibrante y dulce (5/5)", "Balanceada (4/5)", "Plana (3/5)"]
                            ),
                        },
                        {
                            "id": "q3",
                            "prompt": "Describe finish:" if is_en else "Describe el retrogusto:",
                            "input_type": "open",
                            "options": [],
                            "placeholder": "Clean finish..." if is_en else "Final limpio...",
                        },
                    ]
                }
            else:
                payload = {
                    "questions": [
                        {
                            "id": "q1",
                            "prompt": "SCA sensory notes:" if is_en else "Descriptores SCA:",
                            "input_type": "multi_select",
                            "options": (
                                ["Bergamot", "Jasmine", "Malic acidity"]
                                if is_en
                                else ["Bergamota", "Jazmín", "Acidez málica"]
                            ),
                        },
                        {
                            "id": "q2",
                            "prompt": "Acidity & body structure:" if is_en else "Acidez y cuerpo:",
                            "input_type": "open",
                            "options": [],
                            "placeholder": "Silky body..." if is_en else "Cuerpo sedoso...",
                        },
                        {
                            "id": "q3",
                            "prompt": "Aftertaste & terroir:" if is_en else "Posgusto y terroir:",
                            "input_type": "open",
                            "options": [],
                            "placeholder": (
                                "Lingering floral..." if is_en else "Floral prolongado..."
                            ),
                        },
                    ]
                }
        else:
            is_en = "English (en)" in sys_instruction
            rating = self.forced_rating if self.forced_rating is not None else 5
            payload = {
                "rating": rating,
                "flavor_notes": (
                    ["Bergamot", "Jasmine", "Honey"] if is_en else ["Bergamota", "Jazmín", "Miel"]
                ),
                "comments": (
                    "Vibrant floral cup with a silky honey finish."
                    if is_en
                    else "Taza floral vibrante con cuerpo sedoso y final a miel."
                ),
            }

        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=json.dumps(payload, ensure_ascii=False))],
            )
        )


def _create_coffee(client, headers, **overrides) -> dict:
    payload = {
        "origin": "Yirgacheffe, Ethiopia",
        "roaster": "Sey Coffee",
        "varietal_or_process": "Heirloom / Washed",
        "roast_date": "2026-12-10",
        **overrides,
    }
    res = client.post(
        "/api/v1/coffees",
        data=payload,
        content_type="application/json",
        **headers,
    )
    assert res.status_code == 201
    return res.json()


def _create_brew(client, headers, coffee_id: str, **overrides) -> dict:
    payload = {
        "coffee_id": coffee_id,
        "brew_date": "2026-12-16",
        "method_name": "Hario V60",
        "grind_size": "medium_fine",
        "dose_grams": 15.0,
        "yield_grams": 240.0,
        **overrides,
    }
    res = client.post(
        "/api/v1/brews",
        data=payload,
        content_type="application/json",
        **headers,
    )
    assert res.status_code == 201
    return res.json()


def _set_knowledge_level(client, headers, level: int) -> None:
    res = client.patch(
        "/api/v1/me",
        data={"knowledge_level": level},
        content_type="application/json",
        **headers,
    )
    assert res.status_code == 200
    assert res.json()["knowledge_level"] == level


def test_meta_exposes_localized_knowledge_levels_0_to_5(client):
    es_meta = client.get("/api/v1/meta").json()
    assert [item["level"] for item in es_meta["knowledge_levels"]] == [0, 1, 2, 3, 4, 5]
    assert [item["tier"] for item in es_meta["knowledge_levels"]] == [
        "beginner",
        "beginner",
        "intermediate",
        "intermediate",
        "advanced",
        "advanced",
    ]
    assert "Principiante" in es_meta["knowledge_levels"][1]["label"]
    assert "Q-Grader" in es_meta["knowledge_levels"][5]["label"]

    en_meta = client.get("/api/v1/meta", HTTP_ACCEPT_LANGUAGE="en").json()
    assert "Beginner" in en_meta["knowledge_levels"][1]["label"]
    assert "Expert" in en_meta["knowledge_levels"][5]["label"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("method", "suffix"),
    [
        ("get", "questions"),
        ("post", "submit"),
    ],
)
def test_agent_tasting_endpoints_require_authentication(client, method, suffix):
    path = f"/api/v1/brews/{uuid4()}/tastings/agent/{suffix}"
    kwargs = {"data": {}, "content_type": "application/json"} if method == "post" else {}
    res = getattr(client, method)(path, **kwargs)
    assert res.status_code == 401


@pytest.mark.django_db
def test_agent_tasting_endpoints_enforce_group_isolation_with_404(client, alice_headers):
    other_group = Group.objects.create(name="Club Privado", slug="club-privado")
    foreign_user = UserProfile.objects.create(
        firebase_uid="uid-foreign-adk",
        email="foreign.adk@example.com",
        display_name="Foreign User",
        default_group=other_group,
    )
    foreign_coffee = CoffeeOfTheWeek.objects.create(
        group=other_group,
        origin="Boquete, Panama",
        roaster="Lamastus",
        varietal_or_process="Geisha / Natural",
        roast_date=date(2026, 12, 10),
        created_by=foreign_user,
    )
    foreign_brew = BrewRound.objects.create(
        coffee=foreign_coffee,
        brew_date=date(2026, 12, 16),
        method_name="V60",
        grind_size=GrindSize.MEDIUM_FINE,
        dose_grams=Decimal("15.00"),
        yield_grams=Decimal("240.00"),
        logged_by=foreign_user,
    )

    valid_submit = {
        "cup_count": 1,
        "answers": [
            {
                "question_id": "q1",
                "prompt": "Sabores",
                "input_type": "multi_select",
                "selected_options": ["Chocolate"],
            },
            {
                "question_id": "q2",
                "prompt": "Sensación",
                "input_type": "single_select",
                "selected_options": ["Suave"],
            },
            {
                "question_id": "q3",
                "prompt": "Disfrute",
                "input_type": "single_select",
                "selected_options": ["Me encantó (5/5)"],
            },
        ],
    }

    for target_id in (str(uuid4()), str(foreign_brew.id)):
        q_res = client.get(
            f"/api/v1/brews/{target_id}/tastings/agent/questions",
            **alice_headers,
        )
        assert q_res.status_code == 404

        s_res = client.post(
            f"/api/v1/brews/{target_id}/tastings/agent/submit",
            data=valid_submit,
            content_type="application/json",
            **alice_headers,
        )
        assert s_res.status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("knowledge_level", "expected_tier", "expected_open_count"),
    [
        (0, "beginner", 0),
        (1, "beginner", 0),
        (2, "intermediate", 1),
        (3, "intermediate", 1),
        (4, "advanced", 2),
        (5, "advanced", 2),
    ],
)
def test_real_google_adk_sequential_agent_reads_profile_level_and_formats_3_questions(
    default_group,
    knowledge_level,
    expected_tier,
    expected_open_count,
):
    """Execute the real Google ADK SequentialAgent + Runner + ToolContext with FakeAdkTastingLlm."""
    user = UserProfile.objects.create(
        firebase_uid=f"uid-adk-level-{knowledge_level}",
        email=f"adk.level.{knowledge_level}@example.com",
        display_name="ADK Taster",
        knowledge_level=knowledge_level,
        default_group=default_group,
    )
    coffee = CoffeeOfTheWeek.objects.create(
        group=default_group,
        origin="Huila, Colombia",
        roaster="La Cabra",
        varietal_or_process="Pink Bourbon / Washed",
        roast_date=date(2026, 12, 10),
        created_by=user,
    )
    brew = BrewRound.objects.create(
        coffee=coffee,
        brew_date=date(2026, 12, 16),
        method_name="Hario V60",
        grind_size=GrindSize.MEDIUM_FINE,
        dose_grams=Decimal("15.00"),
        yield_grams=Decimal("240.00"),
        logged_by=user,
    )

    fake_llm = FakeAdkTastingLlm()
    context = build_taster_brew_context(user=user, brew_round=brew, language="es")
    result = generate_tasting_questions(context, model_override=fake_llm)

    # Verify ADK actually invoked our profile-reading tool and observed knowledge_level
    assert len(fake_llm.tool_invocations) == 1
    tool_name, tool_output = fake_llm.tool_invocations[0]
    assert tool_name == "read_taster_profile_and_brew_context"
    assert tool_output["knowledge_level"] == knowledge_level
    assert tool_output["knowledge_tier"] == expected_tier
    assert tool_output["coffee_origin"] == "Huila, Colombia"

    assert result.knowledge_level == knowledge_level
    assert result.knowledge_tier == expected_tier
    assert result.language == "es"
    assert len(result.questions) == 3
    open_questions = [q for q in result.questions if q.input_type == "open"]
    option_questions = [q for q in result.questions if q.input_type != "open"]
    assert len(open_questions) == expected_open_count
    assert all(len(q.options) >= 2 for q in option_questions)
    assert all(q.options == [] for q in open_questions)


@pytest.mark.django_db
def test_real_google_adk_submission_pipeline_formats_validates_and_rejects_bad_llm_ratings(
    default_group,
):
    """Verify ADK Stage 2 runs tool + output_schema and CupTastingUpsertIn catches bad LLM data."""
    user = UserProfile.objects.create(
        firebase_uid="uid-adk-submit",
        email="adk.submit@example.com",
        display_name="ADK Submitter",
        knowledge_level=4,
        preferred_language="en",
        default_group=default_group,
    )
    coffee = CoffeeOfTheWeek.objects.create(
        group=default_group,
        origin="Nyeri, Kenya",
        roaster="Tim Wendelboe",
        varietal_or_process="SL28 / Washed",
        roast_date=date(2026, 12, 11),
        created_by=user,
    )
    brew = BrewRound.objects.create(
        coffee=coffee,
        brew_date=date(2026, 12, 16),
        method_name="Hario V60",
        grind_size=GrindSize.MEDIUM_FINE,
        dose_grams=Decimal("15.00"),
        yield_grams=Decimal("240.00"),
        logged_by=user,
    )

    submission = TastingAgentSubmitIn.model_validate(
        {
            "cup_count": 2,
            "answers": [
                {
                    "question_id": "q1",
                    "prompt": "SCA sensory notes:",
                    "input_type": "multi_select",
                    "selected_options": ["Bergamot", "Jasmine"],
                },
                {
                    "question_id": "q2",
                    "prompt": "Acidity & body structure:",
                    "input_type": "open",
                    "open_answer": "Bright malic acidity and silky body.",
                },
                {
                    "question_id": "q3",
                    "prompt": "Aftertaste & terroir:",
                    "input_type": "open",
                    "open_answer": "Long honey finish, outstanding cup.",
                },
            ],
        }
    )

    context = build_taster_brew_context(user=user, brew_round=brew, language="en")
    fake_llm = FakeAdkTastingLlm()
    validated = format_tasting_submission(context, submission, model_override=fake_llm)

    assert len(fake_llm.tool_invocations) == 1
    tool_name, tool_payload = fake_llm.tool_invocations[0]
    assert tool_name == "read_tasting_submission_context"
    assert tool_payload["taster"]["knowledge_level"] == 4
    assert tool_payload["cup_count"] == 2
    assert len(tool_payload["answers"]) == 3

    assert validated.cup_count == 2
    assert validated.rating == 5
    assert validated.flavor_notes == ["Bergamot", "Jasmine", "Honey"]
    assert validated.comments == "Vibrant floral cup with a silky honey finish."

    # If the ADK LLM produces an out-of-range rating (e.g. 9), backend Pydantic rejects it!
    bad_llm = FakeAdkTastingLlm(forced_rating=9)
    with pytest.raises(TastingAgentValidationError):
        format_tasting_submission(context, submission, model_override=bad_llm)


@pytest.mark.django_db
def test_end_to_end_api_pipeline_across_tiers_languages_and_idempotent_db_upsert(
    client,
    alice_headers,
    bob_headers,
):
    """Exercise login -> knowledge_level -> 3 questions -> answers -> Pydantic -> DB upsert."""
    coffee = _create_coffee(client, alice_headers)
    brew = _create_brew(client, alice_headers, coffee["id"])
    brew_id = brew["id"]

    # 1. Alice (Beginner, level 1, Spanish default) gets 3 selectable questions
    _set_knowledge_level(client, alice_headers, 1)
    alice_q_res = client.get(
        f"/api/v1/brews/{brew_id}/tastings/agent/questions",
        **alice_headers,
    )
    assert alice_q_res.status_code == 200
    alice_form = alice_q_res.json()
    assert alice_form["knowledge_level"] == 1
    assert alice_form["knowledge_tier"] == "beginner"
    assert alice_form["language"] == "es"
    assert len(alice_form["questions"]) == 3
    assert all(
        q["input_type"] in ("single_select", "multi_select") for q in alice_form["questions"]
    )
    assert "Yirgacheffe, Ethiopia" in alice_form["questions"][0]["prompt"]

    # Alice answers all 3 option questions -> agent formats -> Pydantic validates -> DB upload
    q1, q2, q3 = alice_form["questions"]
    alice_submit_res = client.post(
        f"/api/v1/brews/{brew_id}/tastings/agent/submit",
        data={
            "cup_count": 2,
            "answers": [
                {
                    "question_id": q1["id"],
                    "prompt": q1["prompt"],
                    "input_type": q1["input_type"],
                    "selected_options": [q1["options"][0], q1["options"][1]],
                },
                {
                    "question_id": q2["id"],
                    "prompt": q2["prompt"],
                    "input_type": q2["input_type"],
                    "selected_options": [q2["options"][1]],
                },
                {
                    "question_id": q3["id"],
                    "prompt": q3["prompt"],
                    "input_type": q3["input_type"],
                    "selected_options": [q3["options"][0]],
                },
            ],
        },
        content_type="application/json",
        **alice_headers,
    )
    assert alice_submit_res.status_code == 200
    alice_tasting = alice_submit_res.json()
    assert alice_tasting["cup_count"] == 2
    assert alice_tasting["rating"] == 5
    assert alice_tasting["flavor_notes"] == ["Chocolate o cacao", "Frutas dulces o cítricos"]
    assert "Dulce y equilibrada" in alice_tasting["comments"]

    # 2. Bob (Advanced Q-Grader, level 5, English via Accept-Language) gets SCA + open questions
    _set_knowledge_level(client, bob_headers, 5)
    bob_q_res = client.get(
        f"/api/v1/brews/{brew_id}/tastings/agent/questions",
        HTTP_ACCEPT_LANGUAGE="en",
        **bob_headers,
    )
    assert bob_q_res.status_code == 200
    bob_form = bob_q_res.json()
    assert bob_form["knowledge_level"] == 5
    assert bob_form["knowledge_tier"] == "advanced"
    assert bob_form["language"] == "en"
    assert [q["input_type"] for q in bob_form["questions"]] == ["multi_select", "open", "open"]

    bq1, bq2, bq3 = bob_form["questions"]
    bob_submit_res = client.post(
        f"/api/v1/brews/{brew_id}/tastings/agent/submit",
        data={
            "cup_count": 1,
            "rating": 4,
            "answers": [
                {
                    "question_id": bq1["id"],
                    "prompt": bq1["prompt"],
                    "input_type": bq1["input_type"],
                    "selected_options": [bq1["options"][0], bq1["options"][1]],
                },
                {
                    "question_id": bq2["id"],
                    "prompt": bq2["prompt"],
                    "input_type": bq2["input_type"],
                    "open_answer": "Bright malic acidity with a silky tea-like body",
                },
                {
                    "question_id": bq3["id"],
                    "prompt": bq3["prompt"],
                    "input_type": bq3["input_type"],
                    "open_answer": "Clean floral finish faithful to washed Ethiopian terroir",
                },
            ],
        },
        content_type="application/json",
        HTTP_ACCEPT_LANGUAGE="en",
        **bob_headers,
    )
    assert bob_submit_res.status_code == 200
    bob_tasting = bob_submit_res.json()
    assert bob_tasting["rating"] == 4
    assert bob_tasting["flavor_notes"] == ["Bergamot / bright citrus", "Jasmine / white floral"]
    assert "Bright malic acidity" in bob_tasting["comments"]

    # 3. Re-submitting Alice's guided form at intermediate level (3) updates her row idempotently
    _set_knowledge_level(client, alice_headers, 3)
    inter_form = client.get(
        f"/api/v1/brews/{brew_id}/tastings/agent/questions",
        **alice_headers,
    ).json()
    assert inter_form["knowledge_tier"] == "intermediate"
    assert [q["input_type"] for q in inter_form["questions"]] == [
        "multi_select",
        "single_select",
        "open",
    ]
    iq1, iq2, iq3 = inter_form["questions"]
    alice_resubmit = client.post(
        f"/api/v1/brews/{brew_id}/tastings/agent/submit",
        data={
            "cup_count": 3,
            "answers": [
                {
                    "question_id": iq1["id"],
                    "prompt": iq1["prompt"],
                    "input_type": iq1["input_type"],
                    "selected_options": [iq1["options"][2]],
                },
                {
                    "question_id": iq2["id"],
                    "prompt": iq2["prompt"],
                    "input_type": iq2["input_type"],
                    "selected_options": [iq2["options"][1]],
                },
                {
                    "question_id": iq3["id"],
                    "prompt": iq3["prompt"],
                    "input_type": iq3["input_type"],
                    "open_answer": "Aroma floral elegante y dulzor persistente al enfriar",
                },
            ],
        },
        content_type="application/json",
        **alice_headers,
    )
    assert alice_resubmit.status_code == 200
    alice_updated = alice_resubmit.json()
    assert alice_updated["id"] == alice_tasting["id"]
    assert alice_updated["cup_count"] == 3
    assert alice_updated["rating"] == 4
    assert alice_updated["flavor_notes"] == ["Floral"]
    assert CupTasting.objects.filter(brew_round_id=brew_id).count() == 2

    # Live BrewRound aggregates reflect both guided tastings (3 + 1 = 4 cups, ratings 4 & 4 -> 4.0)
    brew_detail = client.get(f"/api/v1/brews/{brew_id}", **alice_headers).json()
    assert brew_detail["total_cups"] == 4
    assert brew_detail["tasting_count"] == 2
    assert brew_detail["average_rating"] == pytest.approx(4.0)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "bad_payload",
    [
        {},
        {"cup_count": 1, "answers": []},
        {
            "cup_count": 0,
            "answers": [
                {
                    "question_id": "q1",
                    "prompt": "P1",
                    "input_type": "single_select",
                    "selected_options": ["A"],
                },
                {
                    "question_id": "q2",
                    "prompt": "P2",
                    "input_type": "single_select",
                    "selected_options": ["B"],
                },
                {
                    "question_id": "q3",
                    "prompt": "P3",
                    "input_type": "open",
                    "open_answer": "Good",
                },
            ],
        },
        {
            "cup_count": True,
            "answers": [
                {
                    "question_id": "q1",
                    "prompt": "P1",
                    "input_type": "single_select",
                    "selected_options": ["A"],
                },
                {
                    "question_id": "q2",
                    "prompt": "P2",
                    "input_type": "single_select",
                    "selected_options": ["B"],
                },
                {
                    "question_id": "q3",
                    "prompt": "P3",
                    "input_type": "open",
                    "open_answer": "Good",
                },
            ],
        },
        {
            "cup_count": 1,
            "rating": 6,
            "answers": [
                {
                    "question_id": "q1",
                    "prompt": "P1",
                    "input_type": "single_select",
                    "selected_options": ["A"],
                },
                {
                    "question_id": "q2",
                    "prompt": "P2",
                    "input_type": "single_select",
                    "selected_options": ["B"],
                },
                {
                    "question_id": "q3",
                    "prompt": "P3",
                    "input_type": "open",
                    "open_answer": "Good",
                },
            ],
        },
        # Duplicate question_id values
        {
            "cup_count": 1,
            "answers": [
                {
                    "question_id": "q1",
                    "prompt": "P1",
                    "input_type": "single_select",
                    "selected_options": ["A"],
                },
                {
                    "question_id": "q1",
                    "prompt": "P2",
                    "input_type": "single_select",
                    "selected_options": ["B"],
                },
                {
                    "question_id": "q3",
                    "prompt": "P3",
                    "input_type": "open",
                    "open_answer": "Good",
                },
            ],
        },
        # single_select with 2 options
        {
            "cup_count": 1,
            "answers": [
                {
                    "question_id": "q1",
                    "prompt": "P1",
                    "input_type": "single_select",
                    "selected_options": ["A", "B"],
                },
                {
                    "question_id": "q2",
                    "prompt": "P2",
                    "input_type": "single_select",
                    "selected_options": ["B"],
                },
                {
                    "question_id": "q3",
                    "prompt": "P3",
                    "input_type": "open",
                    "open_answer": "Good",
                },
            ],
        },
        # multi_select with 0 options
        {
            "cup_count": 1,
            "answers": [
                {
                    "question_id": "q1",
                    "prompt": "P1",
                    "input_type": "multi_select",
                    "selected_options": ["   "],
                },
                {
                    "question_id": "q2",
                    "prompt": "P2",
                    "input_type": "single_select",
                    "selected_options": ["B"],
                },
                {
                    "question_id": "q3",
                    "prompt": "P3",
                    "input_type": "open",
                    "open_answer": "Good",
                },
            ],
        },
        # open question with blank open_answer
        {
            "cup_count": 1,
            "answers": [
                {
                    "question_id": "q1",
                    "prompt": "P1",
                    "input_type": "single_select",
                    "selected_options": ["A"],
                },
                {
                    "question_id": "q2",
                    "prompt": "P2",
                    "input_type": "single_select",
                    "selected_options": ["B"],
                },
                {
                    "question_id": "q3",
                    "prompt": "P3",
                    "input_type": "open",
                    "open_answer": "   ",
                },
            ],
        },
    ],
)
def test_submit_guided_tasting_rejects_invalid_inputs_with_422(client, alice_headers, bad_payload):
    coffee = _create_coffee(client, alice_headers)
    brew = _create_brew(client, alice_headers, coffee["id"])

    res = client.post(
        f"/api/v1/brews/{brew['id']}/tastings/agent/submit",
        data=bad_payload,
        content_type="application/json",
        **alice_headers,
    )
    assert res.status_code == 422
    assert CupTasting.objects.filter(brew_round_id=brew["id"]).count() == 0


@pytest.mark.django_db
def test_submit_endpoint_returns_localized_422_when_agent_payload_fails_backend_pydantic(
    client,
    alice_headers,
    monkeypatch: pytest.MonkeyPatch,
):
    coffee = _create_coffee(client, alice_headers)
    brew = _create_brew(client, alice_headers, coffee["id"])

    def _raise_validation_error(*args, **kwargs):
        raise TastingAgentValidationError("invalid rating from agent")

    monkeypatch.setattr("coffee.api.format_tasting_submission", _raise_validation_error)

    valid_body = {
        "cup_count": 1,
        "answers": [
            {
                "question_id": "q1",
                "prompt": "P1",
                "input_type": "single_select",
                "selected_options": ["Chocolate"],
            },
            {
                "question_id": "q2",
                "prompt": "P2",
                "input_type": "single_select",
                "selected_options": ["Suave"],
            },
            {
                "question_id": "q3",
                "prompt": "P3",
                "input_type": "single_select",
                "selected_options": ["Me encantó (5/5)"],
            },
        ],
    }

    es_res = client.post(
        f"/api/v1/brews/{brew['id']}/tastings/agent/submit",
        data=valid_body,
        content_type="application/json",
        **alice_headers,
    )
    assert es_res.status_code == 422
    assert es_res.json() == {
        "detail": "Los datos formateados por el agente de cata no superaron la validación"
    }

    en_res = client.post(
        f"/api/v1/brews/{brew['id']}/tastings/agent/submit",
        data=valid_body,
        content_type="application/json",
        HTTP_ACCEPT_LANGUAGE="en",
        **alice_headers,
    )
    assert en_res.status_code == 422
    assert en_res.json() == {"detail": "Data formatted by the tasting agent failed validation"}
    assert CupTasting.objects.filter(brew_round_id=brew["id"]).count() == 0


@pytest.mark.django_db
def test_agent_pipeline_gracefully_falls_back_when_upstream_llm_raises_runtime_error(
    client,
    alice_headers,
    settings,
    monkeypatch: pytest.MonkeyPatch,
):
    settings.GEMINI_API_KEY = "configured-but-unreachable-key"
    coffee = _create_coffee(client, alice_headers)
    brew = _create_brew(client, alice_headers, coffee["id"])

    async def _boom(*args, **kwargs):
        raise RuntimeError("Upstream Gemini network timeout")

    monkeypatch.setattr("coffee.services.tasting_agent._run_adk_question_pipeline_async", _boom)
    monkeypatch.setattr("coffee.services.tasting_agent._run_adk_submission_pipeline_async", _boom)

    q_res = client.get(
        f"/api/v1/brews/{brew['id']}/tastings/agent/questions",
        **alice_headers,
    )
    assert q_res.status_code == 200
    questions = q_res.json()["questions"]
    assert len(questions) == 3

    s_res = client.post(
        f"/api/v1/brews/{brew['id']}/tastings/agent/submit",
        data={
            "cup_count": 1,
            "answers": [
                {
                    "question_id": questions[0]["id"],
                    "prompt": questions[0]["prompt"],
                    "input_type": questions[0]["input_type"],
                    "selected_options": [questions[0]["options"][0]],
                },
                {
                    "question_id": questions[1]["id"],
                    "prompt": questions[1]["prompt"],
                    "input_type": questions[1]["input_type"],
                    "selected_options": [questions[1]["options"][0]],
                },
                {
                    "question_id": questions[2]["id"],
                    "prompt": questions[2]["prompt"],
                    "input_type": questions[2]["input_type"],
                    "selected_options": [questions[2]["options"][0]],
                },
            ],
        },
        content_type="application/json",
        **alice_headers,
    )
    assert s_res.status_code == 200
    assert s_res.json()["rating"] == 5


def test_openapi_schema_exposes_guided_tasting_agent_endpoints(client):
    schema = client.get("/api/v1/openapi.json").json()

    questions_path = "/api/v1/brews/{brew_id}/tastings/agent/questions"
    submit_path = "/api/v1/brews/{brew_id}/tastings/agent/submit"
    assert questions_path in schema["paths"]
    assert submit_path in schema["paths"]
    assert "get" in schema["paths"][questions_path]
    assert "post" in schema["paths"][submit_path]

    for schema_name in (
        "KnowledgeLevelOptionOut",
        "TastingQuestionOut",
        "TastingAgentQuestionsOut",
        "TastingQuestionAnswerIn",
        "TastingAgentSubmitIn",
    ):
        assert schema_name in schema["components"]["schemas"]


@pytest.mark.django_db
def test_tasting_agent_includes_milk_and_drink_context_in_tool_and_fallback(default_group):
    user = UserProfile.objects.create(
        firebase_uid="uid-milk-taster",
        email="milk.taster@example.com",
        display_name="Milk Taster",
        knowledge_level=3,
        preferred_language="es",
        default_group=default_group,
    )
    coffee = CoffeeOfTheWeek.objects.create(
        group=default_group,
        origin="Antigua, Guatemala",
        roaster="Café Local",
        varietal_or_process="Bourbon / Lavado",
        roast_date=date(2026, 12, 10),
        created_by=user,
    )
    brew = BrewRound.objects.create(
        coffee=coffee,
        brew_date=date(2026, 12, 20),
        method_name="Espresso",
        with_milk_or_other=True,
        drink_preparation="Capuchino",
        milk_type=MilkType.OAT,
        grind_size=GrindSize.FINE,
        dose_grams=Decimal("18.00"),
        yield_grams=Decimal("36.00"),
        logged_by=user,
    )

    context_es = build_taster_brew_context(user=user, brew_round=brew, language="es")
    assert context_es.with_milk_or_other is True
    assert context_es.drink_preparation == "Capuchino"
    assert context_es.milk_type == "oat"
    assert context_es.milk_type_label == "Leche de avena"

    fake_llm = FakeAdkTastingLlm()
    generate_tasting_questions(context_es, model_override=fake_llm)
    assert len(fake_llm.tool_invocations) == 1
    tool_name, tool_payload = fake_llm.tool_invocations[0]
    assert tool_name == "read_taster_profile_and_brew_context"
    assert tool_payload["with_milk_or_other"] is True
    assert tool_payload["drink_preparation"] == "Capuchino"
    assert tool_payload["milk_type_label"] == "Leche de avena"

    # Offline fallback incorporates drink & milk context in both ES and EN
    fallback_es = generate_tasting_questions(context_es)
    assert "Capuchino (leche de avena)" in fallback_es.questions[1].prompt

    context_en = build_taster_brew_context(user=user, brew_round=brew, language="en")
    assert context_en.milk_type_label == "Oat milk"
    fallback_en = generate_tasting_questions(context_en)
    assert "Capuchino (oat milk)" in fallback_en.questions[1].prompt
