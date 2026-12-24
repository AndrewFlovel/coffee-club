"""Model unit tests for BrewRound, GrindSize, i18n labels, constraints, and FKs."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.utils import timezone, translation

from coffee.models import (
    BrewRound,
    CoffeeOfTheWeek,
    CoffeeRole,
    CupTasting,
    GrindSize,
    Group,
    GroupInvite,
    GroupMembership,
    GroupRole,
    InviteType,
    Language,
    MilkType,
    UserProfile,
    all_coffee_roles,
    default_invite_coffee_roles,
    format_dose_yield_ratio,
    normalize_coffee_roles,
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
        active_group=group,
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
        active_group=default_group,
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
        active_group=default_group,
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
            active_group=default_group,
        )

    invalid_instance = UserProfile(
        firebase_uid=f"uid-clean-level-{bad_level}",
        email=f"clean.level.{bad_level}@example.com",
        display_name="Clean Level",
        knowledge_level=bad_level,
        active_group=default_group,
    )
    with pytest.raises(ValidationError) as exc_info:
        invalid_instance.full_clean()
    assert "knowledge_level" in exc_info.value.message_dict


def test_v2_role_and_invite_enums_bilingual_labels():
    assert GroupRole.values == ["owner", "admin", "member"]
    assert CoffeeRole.values == ["coffee_dealer", "coffee_brewer", "coffee_taster"]
    assert InviteType.values == ["link", "email"]

    assert {v: str(lbl) for v, lbl in GroupRole.choices} == {
        "owner": "Propietario",
        "admin": "Administrador",
        "member": "Miembro",
    }
    assert {v: str(lbl) for v, lbl in CoffeeRole.choices} == {
        "coffee_dealer": "Proveedor de Café",
        "coffee_brewer": "Preparador / Barista",
        "coffee_taster": "Catador",
    }
    assert {v: str(lbl) for v, lbl in InviteType.choices} == {
        "link": "Enlace compartible",
        "email": "Correo específico",
    }

    with translation.override("en"):
        assert {v: str(lbl) for v, lbl in GroupRole.choices} == {
            "owner": "Owner",
            "admin": "Admin",
            "member": "Member",
        }
        assert {v: str(lbl) for v, lbl in CoffeeRole.choices} == {
            "coffee_dealer": "Coffee Dealer",
            "coffee_brewer": "Coffee Brewer",
            "coffee_taster": "Coffee Taster",
        }
        assert {v: str(lbl) for v, lbl in InviteType.choices} == {
            "link": "Shareable Link",
            "email": "Targeted Email",
        }


def test_normalize_coffee_roles_sorts_deduplicates_and_rejects_invalid():
    assert normalize_coffee_roles([]) == []
    assert normalize_coffee_roles(
        ["coffee_taster", "coffee_dealer", "coffee_taster", " coffee_brewer "]
    ) == ["coffee_dealer", "coffee_brewer", "coffee_taster"]
    assert all_coffee_roles() == ["coffee_dealer", "coffee_brewer", "coffee_taster"]
    assert default_invite_coffee_roles() == ["coffee_taster"]

    for bad_input in ("coffee_taster", None, {"coffee_taster": True}, ["unknown_role"], [123]):
        with pytest.raises(ValidationError):
            normalize_coffee_roles(bad_input)


@pytest.mark.django_db
def test_group_and_userprofile_v2_fields_and_email_normalization():
    user = UserProfile.objects.create(
        firebase_uid="uid-v2-user",
        email="  Upper.Case@Example.COM ",
        display_name="V2 User",
    )
    assert user.email == "upper.case@example.com"
    assert user.is_platform_admin is False
    assert user.active_group_id is None

    group = Group.objects.create(
        name="Morning Crew",
        slug="morning-crew",
        description="Filter brews every morning",
        created_by=user,
    )
    assert group.is_active is True
    assert group.description == "Filter brews every morning"
    assert group.created_by_id == user.id
    assert group.updated_at is not None

    user.active_group = group
    user.save(update_fields=["active_group", "updated_at"])
    user.refresh_from_db()
    assert user.active_group_id == group.id

    user.delete()
    group.refresh_from_db()
    assert group.created_by_id is None


@pytest.mark.django_db
def test_group_membership_constraints_cascades_and_helpers(default_group):
    assert GroupMembership._meta.db_table == "coffee_groupmembership"

    inviter = UserProfile.objects.create(
        firebase_uid="uid-inviter",
        email="inviter@example.com",
        display_name="Inviter",
    )
    member = UserProfile.objects.create(
        firebase_uid="uid-member",
        email="member@example.com",
        display_name="Member",
        active_group=default_group,
    )

    membership = GroupMembership.objects.create(
        group=default_group,
        user=member,
        group_role=GroupRole.ADMIN,
        coffee_roles=["coffee_taster", "coffee_dealer", "coffee_taster"],
        invited_by=inviter,
    )
    assert membership.coffee_roles == ["coffee_dealer", "coffee_taster"]
    assert membership.has_coffee_role(CoffeeRole.COFFEE_DEALER) is True
    assert membership.has_coffee_role("coffee_taster") is True
    assert membership.has_coffee_role(CoffeeRole.COFFEE_BREWER) is False

    # Unique constraint on (group, user)
    with pytest.raises(IntegrityError), transaction.atomic():
        GroupMembership.objects.create(
            group=default_group,
            user=member,
            group_role=GroupRole.MEMBER,
        )

    # Deleting inviter sets invited_by to NULL
    inviter.delete()
    membership.refresh_from_db()
    assert membership.invited_by_id is None

    # clean() rejects invalid coffee_roles under the 'coffee_roles' key
    bad_membership = GroupMembership(
        group=default_group,
        user=member,
        coffee_roles=["not_a_role"],
    )
    with pytest.raises(ValidationError) as exc_info:
        bad_membership.clean()
    assert "coffee_roles" in exc_info.value.message_dict

    # Deleting user cascades membership
    membership_id = membership.id
    member.delete()
    assert not GroupMembership.objects.filter(id=membership_id).exists()


@pytest.mark.django_db
def test_group_invite_constraints_normalization_and_status_precedence(default_group):
    assert GroupInvite._meta.db_table == "coffee_groupinvite"

    link_invite = GroupInvite.objects.create(
        group=default_group,
        invite_type=InviteType.LINK,
        assigned_group_role=GroupRole.MEMBER,
        max_uses=2,
        use_count=0,
        expires_at=timezone.now() + timedelta(days=7),
    )
    assert len(link_invite.code) == 14
    assert link_invite.code.count("-") == 2
    assert link_invite.assigned_coffee_roles == ["coffee_taster"]
    assert link_invite.status == "active"
    link_invite.full_clean()

    email_invite = GroupInvite.objects.create(
        group=default_group,
        invite_type=InviteType.EMAIL,
        invited_email="  Guest.Taster@Example.COM ",
        assigned_group_role=GroupRole.ADMIN,
        assigned_coffee_roles=["coffee_taster", "coffee_brewer"],
        max_uses=1,
    )
    assert email_invite.invited_email == "guest.taster@example.com"
    assert email_invite.assigned_coffee_roles == ["coffee_brewer", "coffee_taster"]
    assert email_invite.status == "active"
    email_invite.full_clean()

    # DB CheckConstraint: owner role cannot be invited
    with pytest.raises(IntegrityError), transaction.atomic():
        GroupInvite.objects.create(
            group=default_group,
            invite_type=InviteType.LINK,
            assigned_group_role=GroupRole.OWNER,
        )

    # DB CheckConstraint: max_uses must be null or >= 1
    with pytest.raises(IntegrityError), transaction.atomic():
        GroupInvite.objects.create(
            group=default_group,
            invite_type=InviteType.LINK,
            max_uses=0,
        )

    # DB CheckConstraint: email invite requires invited_email and max_uses=1
    with pytest.raises(IntegrityError), transaction.atomic():
        GroupInvite.objects.create(
            group=default_group,
            invite_type=InviteType.EMAIL,
            invited_email=None,
            max_uses=1,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        GroupInvite.objects.create(
            group=default_group,
            invite_type=InviteType.EMAIL,
            invited_email="multi@example.com",
            max_uses=2,
        )

    # DB CheckConstraint: link invite forbids invited_email
    with pytest.raises(IntegrityError), transaction.atomic():
        GroupInvite.objects.create(
            group=default_group,
            invite_type=InviteType.LINK,
            invited_email="nope@example.com",
        )

    # full_clean() surfaces matching validation errors
    invalid_invite = GroupInvite(
        group=default_group,
        code="ABCD-EFGH-JKLM",
        invite_type=InviteType.EMAIL,
        invited_email="  ",
        assigned_group_role=GroupRole.OWNER,
        assigned_coffee_roles=["bad"],
        max_uses=2,
    )
    with pytest.raises(ValidationError) as exc_info:
        invalid_invite.full_clean()
    assert {
        "assigned_coffee_roles",
        "assigned_group_role",
        "invited_email",
        "max_uses",
    }.issubset(exc_info.value.message_dict.keys())

    # Status precedence: revoked > declined > exhausted > expired > active
    now = timezone.now()
    status_invite = GroupInvite(
        group=default_group,
        invite_type=InviteType.EMAIL,
        invited_email="precedence@example.com",
        max_uses=1,
        use_count=0,
        expires_at=now + timedelta(days=1),
    )
    assert status_invite.status == "active"

    status_invite.expires_at = now - timedelta(seconds=1)
    assert status_invite.status == "expired"

    status_invite.use_count = 1
    assert status_invite.status == "exhausted"

    status_invite.declined_at = now
    assert status_invite.status == "declined"

    status_invite.revoked_at = now
    assert status_invite.status == "revoked"
