"""Django Ninja API configuration and endpoints for the coffee app."""

from datetime import date
from uuid import UUID

from django.db.models import (
    Avg,
    Count,
    Exists,
    Max,
    Min,
    OuterRef,
    Prefetch,
    ProtectedError,
    Q,
    QuerySet,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from django.utils import translation
from ninja import NinjaAPI, Status
from ninja.errors import HttpError

from coffee.auth import FirebaseBearerAuth
from coffee.errors import ApiError
from coffee.i18n import (
    DEFAULT_LANGUAGE,
    LANGUAGE_LABELS,
    SUPPORTED_LANGUAGES,
    get_drink_preparation_presets,
    get_error_message,
    get_knowledge_level_label,
    resolve_request_language,
)
from coffee.models import (
    BrewRound,
    CoffeeOfTheWeek,
    CupTasting,
    GrindSize,
    Language,
    MilkType,
    UserProfile,
)
from coffee.schemas import (
    ApiMetaOut,
    BrewRoundDetailOut,
    BrewRoundIn,
    BrewRoundOut,
    BrewRoundPatchIn,
    ChoiceOptionOut,
    CoffeeDateRangeOut,
    CoffeeDetailOut,
    CoffeeFiltersAppliedOut,
    CoffeeFiltersOut,
    CoffeeIn,
    CoffeeOut,
    CoffeePatchIn,
    CupTastingOut,
    CupTastingUpsertIn,
    DrinkPreparationOptionOut,
    ErrorOut,
    GrindSizeQuery,
    GroupSummaryOut,
    KnowledgeLevelOptionOut,
    LanguageOptionOut,
    MethodSummaryOut,
    SignedUploadIn,
    SignedUploadOut,
    TastingAgentQuestionsOut,
    TastingAgentSubmitIn,
    TopRatedCoffeeOut,
    UserCupSummaryOut,
    UserProfileOut,
    UserProfileUpdateIn,
    UserSummaryOut,
    resolve_knowledge_tier,
)
from coffee.services.groups import resolve_active_membership
from coffee.services.storage import StorageServiceError, create_signed_upload_url
from coffee.services.tasting_agent import (
    TastingAgentError,
    TastingAgentValidationError,
    build_taster_brew_context,
    format_tasting_submission,
    generate_tasting_questions,
)

api = NinjaAPI(
    title="Specialty Coffee Group Tracker API",
    version="1.0.0",
    urls_namespace="api-v1",
    auth=FirebaseBearerAuth(),
)


@api.exception_handler(ApiError)
def handle_api_error(request: HttpRequest, exc: ApiError):
    """Serialize structured ApiError responses with a machine-readable code."""
    return api.create_response(
        request,
        {"detail": exc.message, "code": exc.code},
        status=exc.status_code,
    )


@api.get("/meta", auth=None, response=ApiMetaOut, tags=["Meta"])
def get_api_meta(request: HttpRequest) -> ApiMetaOut:
    """Return active language, supported languages, and localized choice labels."""
    active_lang = resolve_request_language(request)
    with translation.override(active_lang):
        grind_sizes = [
            ChoiceOptionOut(value=value, label=str(label)) for value, label in GrindSize.choices
        ]
        milk_types = [
            ChoiceOptionOut(value=value, label=str(label)) for value, label in MilkType.choices
        ]

    drink_preparations = [
        DrinkPreparationOptionOut(**item)
        for item in get_drink_preparation_presets(lang=active_lang)
    ]

    knowledge_levels = [
        KnowledgeLevelOptionOut(
            level=level,
            tier=resolve_knowledge_tier(level),
            label=get_knowledge_level_label(level, lang=active_lang),
        )
        for level in range(6)
    ]

    return ApiMetaOut(
        language=Language(active_lang),
        default_language=Language(DEFAULT_LANGUAGE),
        supported_languages=[
            LanguageOptionOut(code=Language(code), label=LANGUAGE_LABELS[code])
            for code in SUPPORTED_LANGUAGES
        ],
        grind_sizes=grind_sizes,
        milk_types=milk_types,
        drink_preparations=drink_preparations,
        knowledge_levels=knowledge_levels,
    )


@api.get("/me", response=UserProfileOut, tags=["Profile"])
def get_me(request: HttpRequest) -> UserProfile:
    """Return the authenticated user's profile."""
    return request.auth


@api.patch("/me", response=UserProfileOut, tags=["Profile"])
def update_me(request: HttpRequest, payload: UserProfileUpdateIn) -> UserProfile:
    """Update the authenticated user's display_name, avatar_url, and/or preferred_language."""
    profile: UserProfile = request.auth
    changed_fields: list[str] = []

    if "display_name" in payload.model_fields_set and payload.display_name is not None:
        profile.display_name = payload.display_name
        changed_fields.append("display_name")

    if "avatar_url" in payload.model_fields_set:
        profile.avatar_url = str(payload.avatar_url) if payload.avatar_url is not None else None
        changed_fields.append("avatar_url")

    if "preferred_language" in payload.model_fields_set and payload.preferred_language is not None:
        profile.preferred_language = payload.preferred_language
        changed_fields.append("preferred_language")

    if "knowledge_level" in payload.model_fields_set and payload.knowledge_level is not None:
        profile.knowledge_level = payload.knowledge_level
        changed_fields.append("knowledge_level")

    if changed_fields:
        profile.save(update_fields=[*changed_fields, "updated_at"])

    return profile


@api.post("/uploads/signed-url", response=SignedUploadOut, tags=["Uploads"])
def create_signed_upload(request: HttpRequest, payload: SignedUploadIn) -> SignedUploadOut:
    """Generate a short-lived signed upload URL for direct Supabase Storage uploads."""
    resolve_active_membership(request, require_active=True)
    try:
        result = create_signed_upload_url(
            bucket=payload.bucket,
            content_type=payload.content_type,
            filename=payload.filename,
        )
    except StorageServiceError as exc:
        raise HttpError(503, get_error_message("storage_unavailable", request=request)) from exc

    return SignedUploadOut(
        signed_url=result.signed_url,
        token=result.token,
        object_path=result.object_path,
        path=result.path,
    )


def _normalize_query_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _get_group_coffee_or_404(group_id: UUID, coffee_id: UUID) -> CoffeeOfTheWeek:
    return get_object_or_404(
        CoffeeOfTheWeek.objects.select_related("created_by"),
        id=coffee_id,
        group_id=group_id,
    )


def _annotate_brew_rounds(queryset: QuerySet[BrewRound]) -> QuerySet[BrewRound]:
    return queryset.annotate(
        total_cups=Coalesce(Sum("tastings__cup_count"), Value(0)),
        tasting_count=Count("tastings", distinct=True),
        average_rating=Avg("tastings__rating"),
    )


def _brew_round_queryset(group_id: UUID) -> QuerySet[BrewRound]:
    return _annotate_brew_rounds(
        BrewRound.objects.select_related("logged_by").filter(group_id=group_id)
    )


def _get_group_brew_or_404(
    group_id: UUID,
    brew_id: UUID,
    *,
    with_tastings: bool = False,
) -> BrewRound:
    queryset = _brew_round_queryset(group_id)
    if with_tastings:
        queryset = queryset.prefetch_related(
            Prefetch(
                "tastings",
                queryset=CupTasting.objects.select_related("taster").order_by("created_at", "id"),
            )
        )
    return get_object_or_404(queryset, id=brew_id)


def _get_group_brew_with_coffee_or_404(group_id: UUID, brew_id: UUID) -> BrewRound:
    return get_object_or_404(
        BrewRound.objects.select_related("coffee", "logged_by"),
        id=brew_id,
        group_id=group_id,
    )


@api.get("/coffees", response=list[CoffeeOut], tags=["Coffees"])
def list_coffees(request: HttpRequest, is_active: bool | None = None) -> QuerySet[CoffeeOfTheWeek]:
    """List coffees for the authenticated user's active group."""
    membership = resolve_active_membership(request, require_active=False)
    queryset = CoffeeOfTheWeek.objects.select_related("created_by").filter(
        group_id=membership.group_id
    )
    if is_active is not None:
        queryset = queryset.filter(is_active=is_active)
    return queryset.order_by("-roast_date", "-created_at")


@api.post("/coffees", response={201: CoffeeOut}, tags=["Coffees"])
def create_coffee(request: HttpRequest, payload: CoffeeIn) -> Status[CoffeeOfTheWeek]:
    """Create a new Coffee of the Week entry in the authenticated user's active group."""
    membership = resolve_active_membership(request, require_active=True)
    coffee = CoffeeOfTheWeek.objects.create(
        group=membership.group,
        created_by=request.auth,
        origin=payload.origin,
        roaster=payload.roaster,
        varietal_or_process=payload.varietal_or_process,
        roast_date=payload.roast_date,
        bag_image_path=payload.bag_image_path,
        is_active=payload.is_active,
    )
    return Status(201, coffee)


@api.get("/coffees/{coffee_id}", response=CoffeeDetailOut, tags=["Coffees"])
def get_coffee_detail(
    request: HttpRequest,
    coffee_id: UUID,
    search: str | None = None,
    method_name: str | None = None,
    grind_size: GrindSizeQuery = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> CoffeeDetailOut:
    """Retrieve a coffee's details, filter facets, and user-participated brew rounds."""
    membership = resolve_active_membership(request, require_active=False)
    coffee = _get_group_coffee_or_404(membership.group_id, coffee_id)
    brew_count = coffee.brew_rounds.count()

    normalized_search = _normalize_query_text(search)
    normalized_method = _normalize_query_text(method_name)

    tasted_by_user = CupTasting.objects.filter(
        brew_round_id=OuterRef("pk"),
        taster=request.auth,
    )
    base_participated = BrewRound.objects.filter(
        coffee=coffee,
        group_id=membership.group_id,
    ).filter(Q(logged_by=request.auth) | Exists(tasted_by_user))
    available_methods = sorted(base_participated.values_list("method_name", flat=True).distinct())
    available_grind_sizes = sorted(
        base_participated.values_list("grind_size", flat=True).distinct()
    )
    date_bounds = base_participated.aggregate(
        min_date=Min("brew_date"),
        max_date=Max("brew_date"),
    )

    filtered = base_participated
    if normalized_search is not None:
        matching_tastings = CupTasting.objects.filter(
            brew_round_id=OuterRef("pk"),
        ).filter(
            Q(flavor_notes__icontains=normalized_search) | Q(comments__icontains=normalized_search)
        )
        filtered = filtered.filter(
            Q(method_name__icontains=normalized_search)
            | Q(drink_preparation__icontains=normalized_search)
            | Exists(matching_tastings)
        )
    if normalized_method is not None:
        filtered = filtered.filter(method_name__iexact=normalized_method)
    if grind_size is not None:
        filtered = filtered.filter(grind_size=grind_size)
    if from_date is not None:
        filtered = filtered.filter(brew_date__gte=from_date)
    if to_date is not None:
        filtered = filtered.filter(brew_date__lte=to_date)

    annotated_filtered = _annotate_brew_rounds(filtered.select_related("logged_by")).order_by(
        "-brew_date", "-created_at"
    )
    participated_brews = [BrewRoundOut.model_validate(brew) for brew in annotated_filtered]

    return CoffeeDetailOut(
        id=coffee.id,
        group_id=coffee.group_id,
        origin=coffee.origin,
        roaster=coffee.roaster,
        varietal_or_process=coffee.varietal_or_process,
        roast_date=coffee.roast_date,
        bag_image_path=coffee.bag_image_path,
        is_active=coffee.is_active,
        created_by=UserSummaryOut.model_validate(coffee.created_by),
        created_at=coffee.created_at,
        updated_at=coffee.updated_at,
        brew_count=brew_count,
        can_delete=(coffee.created_by_id == request.auth.id and brew_count == 0),
        filters=CoffeeFiltersOut(
            applied=CoffeeFiltersAppliedOut(
                search=normalized_search,
                method_name=normalized_method,
                grind_size=grind_size,
                from_date=from_date,
                to_date=to_date,
            ),
            available_methods=available_methods,
            available_grind_sizes=[GrindSize(size) for size in available_grind_sizes],
            date_range=CoffeeDateRangeOut(
                min_date=date_bounds["min_date"],
                max_date=date_bounds["max_date"],
            ),
        ),
        participated_brews=participated_brews,
    )


@api.patch("/coffees/{coffee_id}", response=CoffeeOut, tags=["Coffees"])
def update_coffee(request: HttpRequest, coffee_id: UUID, payload: CoffeePatchIn) -> CoffeeOfTheWeek:
    """Partially update a coffee entry (creator only)."""
    membership = resolve_active_membership(request, require_active=True)
    coffee = _get_group_coffee_or_404(membership.group_id, coffee_id)
    if coffee.created_by_id != request.auth.id:
        raise HttpError(403, get_error_message("coffee_update_forbidden", request=request))

    updatable_fields = (
        "origin",
        "roaster",
        "varietal_or_process",
        "roast_date",
        "bag_image_path",
        "is_active",
    )
    changed_fields: list[str] = []
    for field_name in updatable_fields:
        if field_name in payload.model_fields_set:
            setattr(coffee, field_name, getattr(payload, field_name))
            changed_fields.append(field_name)

    if changed_fields:
        coffee.save(update_fields=[*changed_fields, "updated_at"])

    return coffee


@api.delete("/coffees/{coffee_id}", response={204: None, 409: ErrorOut}, tags=["Coffees"])
def delete_coffee(request: HttpRequest, coffee_id: UUID) -> Status[None]:
    """Delete a coffee entry (creator only; returns 409 if protected by brew rounds)."""
    membership = resolve_active_membership(request, require_active=True)
    coffee = _get_group_coffee_or_404(membership.group_id, coffee_id)
    if coffee.created_by_id != request.auth.id:
        raise HttpError(403, get_error_message("coffee_delete_forbidden", request=request))

    try:
        coffee.delete()
    except ProtectedError as exc:
        raise HttpError(
            409,
            get_error_message("coffee_delete_conflict", request=request),
        ) from exc

    return Status(204, None)


@api.get("/brews", response=list[BrewRoundOut], tags=["Brews"])
def list_brews(
    request: HttpRequest,
    coffee_id: UUID | None = None,
    brew_date: date | None = None,
    with_milk_or_other: bool | None = None,
) -> QuerySet[BrewRound]:
    """List brewing rounds for the authenticated user's active group."""
    membership = resolve_active_membership(request, require_active=False)
    queryset = _brew_round_queryset(membership.group_id)
    if coffee_id is not None:
        queryset = queryset.filter(coffee_id=coffee_id)
    if brew_date is not None:
        queryset = queryset.filter(brew_date=brew_date)
    if with_milk_or_other is not None:
        queryset = queryset.filter(with_milk_or_other=with_milk_or_other)
    return queryset.order_by("-brew_date", "-created_at")


@api.post("/brews", response={201: BrewRoundOut}, tags=["Brews"])
def create_brew(request: HttpRequest, payload: BrewRoundIn) -> Status[BrewRound]:
    """Log a new brewing round for a coffee in the authenticated user's active group."""
    membership = resolve_active_membership(request, require_active=True)
    coffee = _get_group_coffee_or_404(membership.group_id, payload.coffee_id)
    brew_round = BrewRound.objects.create(
        group=coffee.group,
        coffee=coffee,
        brew_date=payload.brew_date,
        method_name=payload.method_name,
        with_milk_or_other=payload.with_milk_or_other,
        drink_preparation=payload.drink_preparation,
        milk_type=payload.milk_type,
        grind_size=payload.grind_size,
        dose_grams=payload.dose_grams,
        yield_grams=payload.yield_grams,
        brew_image_path=payload.brew_image_path,
        logged_by=request.auth,
    )
    return Status(201, brew_round)


@api.get("/brews/{brew_id}", response=BrewRoundDetailOut, tags=["Brews"])
def get_brew_detail(request: HttpRequest, brew_id: UUID) -> BrewRound:
    """Retrieve a single brewing round and its tasting entries."""
    membership = resolve_active_membership(request, require_active=False)
    return _get_group_brew_or_404(membership.group_id, brew_id, with_tastings=True)


@api.patch("/brews/{brew_id}", response=BrewRoundOut, tags=["Brews"])
def update_brew(request: HttpRequest, brew_id: UUID, payload: BrewRoundPatchIn) -> BrewRound:
    """Partially update a brewing round (logger only)."""
    membership = resolve_active_membership(request, require_active=True)
    brew_round = _get_group_brew_or_404(membership.group_id, brew_id)
    if brew_round.logged_by_id != request.auth.id:
        raise HttpError(403, get_error_message("brew_update_forbidden", request=request))

    target_with_milk = (
        payload.with_milk_or_other
        if "with_milk_or_other" in payload.model_fields_set
        and payload.with_milk_or_other is not None
        else brew_round.with_milk_or_other
    )
    explicit_drink_prep_set = (
        "drink_preparation" in payload.model_fields_set and payload.drink_preparation is not None
    )
    explicit_milk_type_set = (
        "milk_type" in payload.model_fields_set and payload.milk_type is not None
    )
    if not target_with_milk and (explicit_drink_prep_set or explicit_milk_type_set):
        raise HttpError(422, get_error_message("brew_milk_fields_not_allowed", request=request))

    target_drink_prep = (
        None
        if not target_with_milk
        else (
            payload.drink_preparation
            if "drink_preparation" in payload.model_fields_set
            else brew_round.drink_preparation
        )
    )
    target_milk_type = (
        None
        if not target_with_milk
        else (
            payload.milk_type if "milk_type" in payload.model_fields_set else brew_round.milk_type
        )
    )
    if target_with_milk and not target_drink_prep:
        raise HttpError(
            422,
            get_error_message("brew_drink_preparation_required", request=request),
        )

    changed_fields: list[str] = []
    if "coffee_id" in payload.model_fields_set and payload.coffee_id is not None:
        coffee = _get_group_coffee_or_404(membership.group_id, payload.coffee_id)
        brew_round.coffee = coffee
        changed_fields.append("coffee")

    updatable_fields = (
        "brew_date",
        "method_name",
        "grind_size",
        "dose_grams",
        "yield_grams",
        "brew_image_path",
    )
    for field_name in updatable_fields:
        if field_name in payload.model_fields_set:
            setattr(brew_round, field_name, getattr(payload, field_name))
            changed_fields.append(field_name)

    if (
        "with_milk_or_other" in payload.model_fields_set
        or "drink_preparation" in payload.model_fields_set
        or "milk_type" in payload.model_fields_set
    ):
        brew_round.with_milk_or_other = target_with_milk
        brew_round.drink_preparation = target_drink_prep
        brew_round.milk_type = target_milk_type
        changed_fields.extend(["with_milk_or_other", "drink_preparation", "milk_type"])

    if changed_fields:
        brew_round.save(update_fields=[*dict.fromkeys(changed_fields), "updated_at"])

    return brew_round


@api.delete("/brews/{brew_id}", response={204: None}, tags=["Brews"])
def delete_brew(request: HttpRequest, brew_id: UUID) -> Status[None]:
    """Delete a brewing round (logger only)."""
    membership = resolve_active_membership(request, require_active=True)
    brew_round = _get_group_brew_or_404(membership.group_id, brew_id)
    if brew_round.logged_by_id != request.auth.id:
        raise HttpError(403, get_error_message("brew_delete_forbidden", request=request))

    brew_round.delete()
    return Status(204, None)


@api.put("/brews/{brew_id}/tastings/me", response=CupTastingOut, tags=["Tastings"])
def upsert_my_tasting(
    request: HttpRequest,
    brew_id: UUID,
    payload: CupTastingUpsertIn,
) -> CupTasting:
    """Create or update the authenticated user's combined tasting for a brew round."""
    membership = resolve_active_membership(request, require_active=True)
    brew_round = _get_group_brew_or_404(membership.group_id, brew_id)
    tasting, _ = CupTasting.objects.update_or_create(
        brew_round=brew_round,
        taster=request.auth,
        defaults={
            "group_id": brew_round.group_id,
            "cup_count": payload.cup_count,
            "rating": payload.rating,
            "flavor_notes": payload.flavor_notes,
            "comments": payload.comments,
        },
    )
    return tasting


@api.delete("/brews/{brew_id}/tastings/me", response={204: None}, tags=["Tastings"])
def delete_my_tasting(request: HttpRequest, brew_id: UUID) -> Status[None]:
    """Delete the authenticated user's tasting entry for a brew round."""
    membership = resolve_active_membership(request, require_active=True)
    brew_round = _get_group_brew_or_404(membership.group_id, brew_id)
    tasting = get_object_or_404(
        CupTasting,
        brew_round=brew_round,
        taster=request.auth,
    )
    tasting.delete()
    return Status(204, None)


@api.get(
    "/brews/{brew_id}/tastings/agent/questions",
    response=TastingAgentQuestionsOut,
    tags=["Tastings"],
)
def get_guided_tasting_questions(
    request: HttpRequest,
    brew_id: UUID,
) -> TastingAgentQuestionsOut:
    """Read UserProfile.knowledge_level (0-5) via Google ADK and return 3 adaptive questions."""
    membership = resolve_active_membership(request, require_active=False)
    brew_round = _get_group_brew_with_coffee_or_404(membership.group_id, brew_id)
    active_lang = resolve_request_language(request)
    context = build_taster_brew_context(
        user=request.auth,
        brew_round=brew_round,
        language=active_lang,
    )
    try:
        return generate_tasting_questions(context)
    except TastingAgentError as exc:
        raise HttpError(
            503,
            get_error_message("tasting_agent_unavailable", request=request),
        ) from exc


@api.post(
    "/brews/{brew_id}/tastings/agent/submit",
    response=CupTastingOut,
    tags=["Tastings"],
)
def submit_guided_tasting(
    request: HttpRequest,
    brew_id: UUID,
    payload: TastingAgentSubmitIn,
) -> CupTasting:
    """Format tasting answers via Google ADK, validate via Pydantic, and upsert to database."""
    membership = resolve_active_membership(request, require_active=True)
    brew_round = _get_group_brew_with_coffee_or_404(membership.group_id, brew_id)
    active_lang = resolve_request_language(request)
    context = build_taster_brew_context(
        user=request.auth,
        brew_round=brew_round,
        language=active_lang,
    )
    try:
        validated_tasting = format_tasting_submission(context, payload)
    except TastingAgentValidationError as exc:
        raise HttpError(
            422,
            get_error_message("tasting_agent_validation_failed", request=request),
        ) from exc
    except TastingAgentError as exc:
        raise HttpError(
            503,
            get_error_message("tasting_agent_unavailable", request=request),
        ) from exc

    tasting, _ = CupTasting.objects.update_or_create(
        brew_round=brew_round,
        taster=request.auth,
        defaults={
            "group_id": brew_round.group_id,
            "cup_count": validated_tasting.cup_count,
            "rating": validated_tasting.rating,
            "flavor_notes": validated_tasting.flavor_notes,
            "comments": validated_tasting.comments,
        },
    )
    return tasting


@api.get("/summary", response=GroupSummaryOut, tags=["Summary"])
def get_group_summary(
    request: HttpRequest,
    from_date: date | None = None,
    to_date: date | None = None,
) -> GroupSummaryOut:
    """Return group-wide coffee consumption analytics across an optional brew_date window."""
    membership = resolve_active_membership(request, require_active=False)
    group_id = membership.group_id

    brews_qs = BrewRound.objects.filter(group_id=group_id)
    tastings_qs = CupTasting.objects.filter(group_id=group_id, brew_round__group_id=group_id)

    if from_date is not None:
        brews_qs = brews_qs.filter(brew_date__gte=from_date)
        tastings_qs = tastings_qs.filter(brew_round__brew_date__gte=from_date)
    if to_date is not None:
        brews_qs = brews_qs.filter(brew_date__lte=to_date)
        tastings_qs = tastings_qs.filter(brew_round__brew_date__lte=to_date)

    user_rows = (
        tastings_qs.values("taster_id", "taster__display_name", "taster__avatar_url")
        .annotate(
            total_cups=Coalesce(Sum("cup_count"), Value(0)),
            tasting_count=Count("id"),
        )
        .order_by("-total_cups", "-tasting_count", "taster__display_name", "taster_id")
    )
    cups_per_user = [
        UserCupSummaryOut(
            user=UserSummaryOut(
                id=row["taster_id"],
                display_name=row["taster__display_name"],
                avatar_url=row["taster__avatar_url"],
            ),
            total_cups=row["total_cups"],
            tasting_count=row["tasting_count"],
        )
        for row in user_rows
    ]

    method_rows = (
        brews_qs.values("method_name")
        .annotate(
            brew_count=Count("id", distinct=True),
            total_cups=Coalesce(Sum("tastings__cup_count"), Value(0)),
        )
        .order_by("-brew_count", "-total_cups", "method_name")
    )
    favorite_methods = [
        MethodSummaryOut(
            method_name=row["method_name"],
            brew_count=row["brew_count"],
            total_cups=row["total_cups"],
        )
        for row in method_rows
    ]

    coffee_rows = (
        brews_qs.values(
            "coffee_id",
            "coffee__origin",
            "coffee__roaster",
            "coffee__varietal_or_process",
            "coffee__roast_date",
            "coffee__bag_image_path",
            "coffee__is_active",
        )
        .annotate(
            brew_count=Count("id", distinct=True),
            tasting_count=Count("tastings__id", distinct=True),
            total_cups=Coalesce(Sum("tastings__cup_count"), Value(0)),
            average_rating=Avg("tastings__rating"),
        )
        .filter(tasting_count__gt=0)
        .order_by(
            "-average_rating",
            "-total_cups",
            "-brew_count",
            "coffee__roaster",
            "coffee__origin",
            "coffee_id",
        )
    )
    top_rated_coffees = [
        TopRatedCoffeeOut(
            coffee_id=row["coffee_id"],
            origin=row["coffee__origin"],
            roaster=row["coffee__roaster"],
            varietal_or_process=row["coffee__varietal_or_process"],
            roast_date=row["coffee__roast_date"],
            bag_image_path=row["coffee__bag_image_path"],
            is_active=row["coffee__is_active"],
            brew_count=row["brew_count"],
            tasting_count=row["tasting_count"],
            total_cups=row["total_cups"],
            average_rating=float(row["average_rating"]),
        )
        for row in coffee_rows
    ]

    return GroupSummaryOut(
        group_id=group_id,
        from_date=from_date,
        to_date=to_date,
        total_brews=sum(item.brew_count for item in favorite_methods),
        total_cups=sum(item.total_cups for item in cups_per_user),
        total_tastings=sum(item.tasting_count for item in cups_per_user),
        cups_per_user=cups_per_user,
        favorite_methods=favorite_methods,
        top_rated_coffees=top_rated_coffees,
    )
