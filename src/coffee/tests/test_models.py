"""Model unit tests for BrewRound, GrindSize, i18n labels, constraints, and FKs."""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import translation

from coffee.models import (
    BrewRound,
    CoffeeOfTheWeek,
    CupTasting,
    GrindSize,
    Group,
    Language,
    MilkType,
    UserProfile,
    format_dose_yield_ratio,
)


def _seed_coffee_and_user(
    *,
    group: Group,
    uid: str = "uid-brewer",
    email: str = "brewer@example.com",
    origin: str = "Huila, Colombia",
) -> tuple[UserProfile, CoffeeOfTheWeek]:
    profile = UserProfile.objects.create(
        firebase_uid=uid,
        email=email,
        display_name="Test Brewer",
        default_group=group,
    )
    coffee = CoffeeOfTheWeek.objects.create(
        group=group,
        origin=origin,
        roaster="La Cabra",
        varietal_or_process="Pink Bourbon / Washed",
        roast_date=date(2026, 12, 10),
        created_by=profile,
    )
    return profile, coffee


def test_brew_round_table_name_and_enums():
    assert BrewRound._meta.db_table == "coffee_brewround"
    assert GrindSize.values == [
        "extra_coarse",
        "coarse",
        "medium_coarse",
        "medium",
        "medium_fine",
        "fine",
        "extra_fine",
    ]
    assert Language.values == ["es", "en"]


def test_bilingual_grind_size_and_model_labels_default_spanish_and_switch_to_english():
    es_labels = {value: str(label) for value, label in GrindSize.choices}
    assert es_labels == {
        "extra_coarse": "Extra gruesa",
        "coarse": "Gruesa",
        "medium_coarse": "Media-gruesa",
        "medium": "Media",
        "medium_fine": "Media-fina",
        "fine": "Fina",
        "extra_fine": "Extra fina",
    }
    assert str(BrewRound._meta.verbose_name) == "Ronda de preparación"
    assert str(CoffeeOfTheWeek._meta.verbose_name) == "Café de la semana"

    with translation.override("en"):
        en_labels = {value: str(label) for value, label in GrindSize.choices}
        assert en_labels == {
            "extra_coarse": "Extra Coarse",
            "coarse": "Coarse",
            "medium_coarse": "Medium-Coarse",
            "medium": "Medium",
            "medium_fine": "Medium-Fine",
            "fine": "Fine",
            "extra_fine": "Extra Fine",
        }
        assert str(BrewRound._meta.verbose_name) == "Brewing Round"
        assert str(CoffeeOfTheWeek._meta.verbose_name) == "Coffee of the Week"


def test_bilingual_milk_type_labels_default_spanish_and_switch_to_english():
    assert MilkType.values == ["whole", "oat", "almond", "soy", "lactose_free"]
    es_labels = {value: str(label) for value, label in MilkType.choices}
    assert es_labels == {
        "whole": "Leche entera",
        "oat": "Leche de avena",
        "almond": "Leche de almendra",
        "soy": "Leche de soya",
        "lactose_free": "Leche deslactosada",
    }
    with translation.override("en"):
        en_labels = {value: str(label) for value, label in MilkType.choices}
        assert en_labels == {
            "whole": "Whole milk",
            "oat": "Oat milk",
            "almond": "Almond milk",
            "soy": "Soy milk",
            "lactose_free": "Lactose-free milk",
        }


@pytest.mark.django_db
def test_brew_round_milk_or_other_constraints_and_toggle_off_clears_fields(default_group):
    brewer, coffee = _seed_coffee_and_user(group=default_group)

    brew = BrewRound.objects.create(
        coffee=coffee,
        brew_date=date(2026, 12, 16),
        method_name="Espresso",
        with_milk_or_other=True,
        drink_preparation="  Capuchino  ",
        milk_type=MilkType.OAT,
        grind_size=GrindSize.FINE,
        dose_grams=Decimal("18.00"),
        yield_grams=Decimal("36.00"),
        logged_by=brewer,
    )
    assert brew.drink_preparation == "Capuchino"
    assert brew.milk_type == MilkType.OAT
    assert brew.dose_yield_ratio == "1:2"
    assert str(brew) == "2026-12-16 - Capuchino (Espresso, 1:2)"
    brew.full_clean()

    # Toggling off with update_fields=['with_milk_or_other'] clears drink_preparation & milk_type
    brew.with_milk_or_other = False
    brew.save(update_fields=["with_milk_or_other"])
    brew.refresh_from_db()
    assert brew.with_milk_or_other is False
    assert brew.drink_preparation is None
    assert brew.milk_type is None
    assert str(brew) == "2026-12-16 - Espresso (1:2)"

    # DB CheckConstraint rejects with_milk_or_other=True with null or blank drink_preparation
    for bad_prep in (None, "", "   "):
        with pytest.raises(IntegrityError), transaction.atomic():
            BrewRound.objects.create(
                coffee=coffee,
                brew_date=date(2026, 12, 16),
                method_name="Espresso",
                with_milk_or_other=True,
                drink_preparation=bad_prep,
                milk_type=MilkType.WHOLE,
                grind_size=GrindSize.FINE,
                dose_grams=Decimal("18.00"),
                yield_grams=Decimal("36.00"),
                logged_by=brewer,
            )

    # full_clean validates drink_preparation & milk_type consistency with toggle
    missing_prep = BrewRound(
        coffee=coffee,
        brew_date=date(2026, 12, 16),
        method_name="Espresso",
        with_milk_or_other=True,
        drink_preparation=None,
        grind_size=GrindSize.FINE,
        dose_grams=Decimal("18.00"),
        yield_grams=Decimal("36.00"),
        logged_by=brewer,
    )
    with pytest.raises(ValidationError) as missing_exc:
        missing_prep.full_clean()
    assert "drink_preparation" in missing_exc.value.message_dict

    disallowed_fields = BrewRound(
        coffee=coffee,
        brew_date=date(2026, 12, 16),
        method_name="Espresso",
        with_milk_or_other=False,
        drink_preparation="Latte",
        milk_type=MilkType.OAT,
        grind_size=GrindSize.FINE,
        dose_grams=Decimal("18.00"),
        yield_grams=Decimal("36.00"),
        logged_by=brewer,
    )
    with pytest.raises(ValidationError) as disallowed_exc:
        disallowed_fields.full_clean()
    assert "drink_preparation" in disallowed_exc.value.message_dict
    assert "milk_type" in disallowed_exc.value.message_dict


@pytest.mark.parametrize(
    ("dose", "beverage_yield", "expected_ratio"),
    [
        (Decimal("15.00"), Decimal("240.00"), "1:16"),
        (Decimal("18.00"), Decimal("36.00"), "1:2"),
        (Decimal("20.00"), Decimal("310.00"), "1:15.5"),
        (Decimal("15.00"), Decimal("250.00"), "1:16.7"),
        (Decimal("15.00"), Decimal("240.01"), "1:16"),
    ],
)
def test_format_dose_yield_ratio_edge_cases(dose, beverage_yield, expected_ratio):
    assert format_dose_yield_ratio(dose, beverage_yield) == expected_ratio


@pytest.mark.django_db
def test_brew_round_save_computes_ratio_and_recalculates_on_update_fields(default_group):
    brewer, coffee = _seed_coffee_and_user(group=default_group)

    brew = BrewRound.objects.create(
        coffee=coffee,
        brew_date=date(2026, 12, 16),
        method_name="Hario V60",
        grind_size=GrindSize.MEDIUM_FINE,
        dose_grams=Decimal("15.00"),
        yield_grams=Decimal("240.00"),
        logged_by=brewer,
    )
    assert brew.dose_yield_ratio == "1:16"
    assert str(brew) == "2026-12-16 - Hario V60 (1:16)"

    # Partial update on dose_grams recalculates dose_yield_ratio
    brew.dose_grams = Decimal("20.00")
    brew.yield_grams = Decimal("310.00")
    brew.save(update_fields=["dose_grams", "yield_grams", "updated_at"])
    brew.refresh_from_db()
    assert brew.dose_yield_ratio == "1:15.5"

    # Partial update on yield_grams only also recalculates dose_yield_ratio
    brew.yield_grams = Decimal("320.00")
    brew.save(update_fields=["yield_grams"])
    brew.refresh_from_db()
    assert brew.dose_yield_ratio == "1:16"


@pytest.mark.django_db
def test_brew_round_syncs_group_from_coffee_on_create_and_reassignment(default_group):
    other_group = Group.objects.create(name="Club Norte", slug="club-norte")
    brewer, coffee_default = _seed_coffee_and_user(group=default_group)
    coffee_other = CoffeeOfTheWeek.objects.create(
        group=other_group,
        origin="Nyeri, Kenya",
        roaster="Tim Wendelboe",
        varietal_or_process="SL28 / Washed",
        roast_date=date(2026, 12, 11),
        created_by=brewer,
    )

    # Even if mismatched group is passed on create, save() syncs from coffee.group
    brew = BrewRound.objects.create(
        group=other_group,
        coffee=coffee_default,
        brew_date=date(2026, 12, 16),
        method_name="AeroPress",
        grind_size=GrindSize.FINE,
        dose_grams=Decimal("16.00"),
        yield_grams=Decimal("240.00"),
        logged_by=brewer,
    )
    assert brew.group_id == default_group.id

    # Reassigning coffee with update_fields=["coffee"] also syncs group
    brew.coffee = coffee_other
    brew.save(update_fields=["coffee"])
    brew.refresh_from_db()
    assert brew.group_id == other_group.id


@pytest.mark.django_db
def test_brew_round_fk_protection_and_group_cascade(default_group):
    other_group = Group.objects.create(name="Club Cascada", slug="club-cascada")
    brewer = UserProfile.objects.create(
        firebase_uid="uid-cascade-brewer",
        email="cascade.brewer@example.com",
        display_name="Cascade Brewer",
        default_group=default_group,
    )
    coffee = CoffeeOfTheWeek.objects.create(
        group=other_group,
        origin="Huila, Colombia",
        roaster="La Cabra",
        varietal_or_process="Pink Bourbon / Washed",
        roast_date=date(2026, 12, 10),
        created_by=brewer,
    )

    brew = BrewRound.objects.create(
        coffee=coffee,
        brew_date=date(2026, 12, 16),
        method_name="Chemex",
        grind_size=GrindSize.MEDIUM_COARSE,
        dose_grams=Decimal("30.00"),
        yield_grams=Decimal("500.00"),
        logged_by=brewer,
    )

    with pytest.raises(ProtectedError):
        coffee.delete()

    with pytest.raises(ProtectedError):
        brewer.delete()

    # Group cascade to CoffeeOfTheWeek is also blocked while a BrewRound protects the coffee
    with pytest.raises(ProtectedError):
        other_group.delete()

    brew_id = brew.id
    coffee_id = coffee.id
    brew.delete()
    other_group.delete()

    assert not BrewRound.objects.filter(id=brew_id).exists()
    assert not CoffeeOfTheWeek.objects.filter(id=coffee_id).exists()
    assert UserProfile.objects.filter(id=brewer.id).exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("dose", "beverage_yield"),
    [
        (Decimal("0.00"), Decimal("240.00")),
        (Decimal("-5.00"), Decimal("240.00")),
        (Decimal("15.00"), Decimal("0.00")),
        (Decimal("15.00"), Decimal("-10.00")),
    ],
)
def test_brew_round_db_check_constraint_rejects_non_positive_dose_or_yield(
    default_group, dose, beverage_yield
):
    brewer, coffee = _seed_coffee_and_user(group=default_group)

    with pytest.raises(IntegrityError), transaction.atomic():
        BrewRound.objects.create(
            coffee=coffee,
            brew_date=date(2026, 12, 16),
            method_name="V60",
            grind_size=GrindSize.MEDIUM_FINE,
            dose_grams=dose,
            yield_grams=beverage_yield,
            logged_by=brewer,
        )


@pytest.mark.django_db
def test_brew_round_full_clean_validates_min_grams_and_grind_size(default_group):
    brewer, coffee = _seed_coffee_and_user(group=default_group)

    bad_dose = BrewRound(
        coffee=coffee,
        brew_date=date(2026, 12, 16),
        method_name="Espresso",
        grind_size=GrindSize.FINE,
        dose_grams=Decimal("0.05"),
        yield_grams=Decimal("36.00"),
        logged_by=brewer,
    )
    with pytest.raises(ValidationError) as exc_info:
        bad_dose.full_clean()
    assert "dose_grams" in exc_info.value.message_dict

    bad_grind = BrewRound(
        coffee=coffee,
        brew_date=date(2026, 12, 16),
        method_name="Espresso",
        grind_size="super_fine",
        dose_grams=Decimal("18.00"),
        yield_grams=Decimal("36.00"),
        logged_by=brewer,
    )
    with pytest.raises(ValidationError) as exc_info:
        bad_grind.full_clean()
    assert "grind_size" in exc_info.value.message_dict


@pytest.mark.django_db
def test_cup_tasting_table_name_bilingual_labels_and_group_sync(default_group):
    assert CupTasting._meta.db_table == "coffee_cuptasting"
    assert str(CupTasting._meta.verbose_name) == "Cata de taza"
    assert str(CupTasting._meta.verbose_name_plural) == "Catas de taza"
    with translation.override("en"):
        assert str(CupTasting._meta.verbose_name) == "Cup Tasting"
        assert str(CupTasting._meta.verbose_name_plural) == "Cup Tastings"

    other_group = Group.objects.create(name="Club Sur", slug="club-sur")
    brewer, coffee_default = _seed_coffee_and_user(group=default_group)
    coffee_other = CoffeeOfTheWeek.objects.create(
        group=other_group,
        origin="Nyeri, Kenya",
        roaster="Tim Wendelboe",
        varietal_or_process="SL28 / Washed",
        roast_date=date(2026, 12, 11),
        created_by=brewer,
    )
    brew_default = BrewRound.objects.create(
        coffee=coffee_default,
        brew_date=date(2026, 12, 16),
        method_name="Hario V60",
        grind_size=GrindSize.MEDIUM_FINE,
        dose_grams=Decimal("15.00"),
        yield_grams=Decimal("240.00"),
        logged_by=brewer,
    )
    brew_other = BrewRound.objects.create(
        coffee=coffee_other,
        brew_date=date(2026, 12, 17),
        method_name="AeroPress",
        grind_size=GrindSize.FINE,
        dose_grams=Decimal("16.00"),
        yield_grams=Decimal("240.00"),
        logged_by=brewer,
    )

    # Even if mismatched group is passed on create, save() syncs from brew_round.group
    tasting = CupTasting.objects.create(
        group=other_group,
        brew_round=brew_default,
        taster=brewer,
        cup_count=2,
        rating=5,
        flavor_notes=["cítricos", "jazmín"],
        comments="Clean and sweet",
    )
    assert tasting.group_id == default_group.id
    assert str(tasting) == "Test Brewer - 5/5 (2)"

    # Reassigning brew_round with update_fields=["brew_round"] also syncs group
    tasting.brew_round = brew_other
    tasting.save(update_fields=["brew_round"])
    tasting.refresh_from_db()
    assert tasting.group_id == other_group.id


@pytest.mark.django_db
def test_cup_tasting_unique_and_check_constraints_and_cascade(default_group):
    brewer, coffee = _seed_coffee_and_user(group=default_group)
    brew = BrewRound.objects.create(
        coffee=coffee,
        brew_date=date(2026, 12, 16),
        method_name="Hario V60",
        grind_size=GrindSize.MEDIUM_FINE,
        dose_grams=Decimal("15.00"),
        yield_grams=Decimal("240.00"),
        logged_by=brewer,
    )

    tasting = CupTasting.objects.create(
        brew_round=brew,
        taster=brewer,
        cup_count=1,
        rating=4,
    )

    # UniqueConstraint(brew_round, taster)
    with pytest.raises(IntegrityError), transaction.atomic():
        CupTasting.objects.create(
            brew_round=brew,
            taster=brewer,
            cup_count=2,
            rating=5,
        )

    other_taster = UserProfile.objects.create(
        firebase_uid="uid-other-taster",
        email="other.taster@example.com",
        display_name="Other Taster",
        default_group=default_group,
    )
    for bad_kwargs in (
        {"cup_count": 0, "rating": 4},
        {"cup_count": 1, "rating": 0},
        {"cup_count": 1, "rating": 6},
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            CupTasting.objects.create(
                brew_round=brew,
                taster=other_taster,
                **bad_kwargs,
            )

        instance = CupTasting(brew_round=brew, taster=other_taster, **bad_kwargs)
        with pytest.raises(ValidationError):
            instance.full_clean()

    # Deleting BrewRound cascades to CupTasting
    tasting_id = tasting.id
    brew.delete()
    assert not CupTasting.objects.filter(id=tasting_id).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("bad_level", [-1, 6, 42])
def test_user_profile_knowledge_level_check_constraint_and_validators(default_group, bad_level):
    with pytest.raises(IntegrityError), transaction.atomic():
        UserProfile.objects.create(
            firebase_uid=f"uid-bad-level-{bad_level}",
            email=f"bad.level.{bad_level}@example.com",
            display_name="Bad Level",
            knowledge_level=bad_level,
            default_group=default_group,
        )

    invalid_instance = UserProfile(
        firebase_uid=f"uid-clean-level-{bad_level}",
        email=f"clean.level.{bad_level}@example.com",
        display_name="Clean Level",
        knowledge_level=bad_level,
        default_group=default_group,
    )
    with pytest.raises(ValidationError) as exc_info:
        invalid_instance.full_clean()
    assert "knowledge_level" in exc_info.value.message_dict
