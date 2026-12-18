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
    GrindSize,
    Group,
    Language,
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
