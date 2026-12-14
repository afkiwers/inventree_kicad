"""Portable KiCad import configuration and per-user defaults."""

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from part.models import PartCategory

from .models import ImportPreference, ImportProfile, ImportProfileSet, SetPreference

MANAGE = "inventree_kicad.manage_importprofile"


def profile_list(user):
    return {
        "profiles": list(
            ImportProfile.objects.values("id", "name", "configuration", "revision")
        ),
        "default": ImportPreference.objects.filter(user=user)
        .values_list("profile_id", flat=True)
        .first(),
        "sets": [
            {
                "id": g.pk,
                "name": g.name,
                "revision": g.revision,
                "profiles": [p.pk for p in g.profiles.all()],
            }
            for g in ImportProfileSet.objects.prefetch_related("profiles")
        ],
        "defaultSet": SetPreference.objects.filter(user=user)
        .values_list("profile_set_id", flat=True)
        .first(),
        "manage": user.has_perm(MANAGE),
    }


def validate_rules(rules):
    if not isinstance(rules, dict) or set(rules) != {
        "enabled",
        "mode",
        "priority",
        "conditions",
    }:
        raise ValueError("Invalid matching rules")
    if (
        type(rules["enabled"]) is not bool
        or rules["mode"] not in ("ALL", "ANY")
        or type(rules["priority"]) is not int
        or not 0 <= rules["priority"] <= 9999
    ):
        raise ValueError("Choose ALL or ANY and an integer priority from 0 to 9999")
    conditions = rules["conditions"]
    if (
        not isinstance(conditions, list)
        or len(conditions) > 32
        or (rules["enabled"] and not conditions)
    ):
        raise ValueError("Enabled rules require 1 to 32 conditions")
    for condition in conditions:
        if (
            not isinstance(condition, list)
            or len(condition) != 3
            or not all(
                isinstance(v, str) and len(v) <= 512 and "\x00" not in v
                for v in condition
            )
        ):
            raise ValueError("Invalid condition")
        field, op, value = condition
        if (
            not field.strip()
            or op
            not in (
                "Equals",
                "Does not equal",
                "Starts with",
                "Does not start with",
                "Ends with",
                "Contains",
                "Does not contain",
                "Property exists",
                "Property has a value",
            )
            or (not op.startswith("Property ") and not value.strip())
        ):
            raise ValueError("Complete the matching condition")


def validate_configuration(config, templates):
    keys = {"manufacturer", "mpn", "description", "category", "mappings"}
    if isinstance(config, dict) and "rules" in config:
        validate_rules(config["rules"])
        keys.add("rules")
    if not isinstance(config, dict) or set(config) != keys:
        raise ValueError("Invalid profile configuration")
    for key in keys - {"mappings", "rules"}:
        value = config[key]
        if not isinstance(value, str) or len(value) > 1024 or "\x00" in value:
            raise ValueError(f"Invalid {key}")
        if key in ("manufacturer", "mpn") and not value.strip():
            raise ValueError(f"Choose the {key} property")
    if config["manufacturer"] == config["mpn"]:
        raise ValueError("Choose separate manufacturer and MPN properties")
    if config["category"]:
        paths = [c.pathstring for c in PartCategory.objects.filter(structural=False)]
        if paths.count(config["category"]) != 1:
            raise ValueError(
                "Missing or ambiguous category path. Check the default category."
            )
    mappings = config["mappings"]
    if not isinstance(mappings, list) or len(mappings) > 100:
        raise ValueError("Expected up to 100 parameter mappings")
    targets = set()
    for pair in mappings:
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or not all(
                isinstance(v, str) and v.strip() and len(v) <= 512 and "\x00" not in v
                for v in pair
            )
        ):
            raise ValueError(
                "Each mapping needs a source property and target parameter"
            )
        if pair[1] in targets:
            raise ValueError("A parameter may only be mapped once")
        targets.add(pair[1])
    missing = targets - set(
        templates.filter(name__in=targets).values_list("name", flat=True)
    )
    if missing:
        raise ValueError("Missing parameter templates: " + ", ".join(sorted(missing)))


@transaction.atomic
def profile_action(user, action, payload, templates):
    if action == "profiles":
        return profile_list(user)
    if not isinstance(payload, dict):
        raise TypeError("Invalid profile request")
    if action.startswith("profile-set-"):
        try:
            return set_action(user, action, payload, templates)
        except IntegrityError as exc:
            raise ValueError("Profile or set name already exists") from exc
    pk = payload.get("id")
    if pk is not None and (type(pk) is not int or not 0 < pk <= 2147483647):
        raise ValueError("Invalid profile ID")
    if action == "profile-default" and pk is None:
        ImportPreference.objects.filter(user=user).delete()
        return profile_list(user)
    if action != "profile-default" and not user.has_perm(MANAGE):
        raise PermissionDenied
    if pk is None and action != "profile-create":
        raise ValueError("Select a profile")
    if action == "profile-create":
        profile = ImportProfile()
    else:
        profile = ImportProfile.objects.select_for_update().filter(pk=pk).first()
        if not profile or profile.revision != payload.get("revision"):
            raise ValueError(
                "Profile changed or was removed. Reload before continuing."
            )
    if action == "profile-default":
        SetPreference.objects.filter(user=user).delete()
        ImportPreference.objects.update_or_create(
            user=user, defaults={"profile": profile}
        )
    elif action == "profile-delete":
        if profile.profile_sets.exists():
            raise ValueError("Remove this profile from its sets before deleting it")
        profile.delete()
    elif action in ("profile-create", "profile-save", "profile-rename"):
        profile.name = checked_name(payload.get("name"))
        if action != "profile-rename":
            config = payload.get("configuration")
            validate_configuration(config, templates)
            profile.configuration = config
        if profile.pk:
            profile.revision += 1
        try:
            profile.save()
        except IntegrityError as exc:
            raise ValueError("A profile with this name already exists") from exc
    else:
        raise ValueError("Unknown profile operation")
    return {**profile_list(user), "selected": profile.pk}


def set_action(user, action, payload, templates):
    pk = payload.get("id")
    if action == "profile-set-default" and pk is None:
        SetPreference.objects.filter(user=user).delete()
        return profile_list(user)
    if action != "profile-set-default" and not user.has_perm(MANAGE):
        raise PermissionDenied
    group = ImportProfileSet()
    if action not in ("profile-set-create", "profile-set-import"):
        if type(pk) is not int or not 0 < pk <= 2147483647:
            raise ValueError("Select a set")
        group = ImportProfileSet.objects.select_for_update().filter(pk=pk).first()
        if not group or group.revision != payload.get("revision"):
            raise ValueError("Profile set changed. Reload before continuing.")
    if action == "profile-set-default":
        ImportPreference.objects.filter(user=user).delete()
        SetPreference.objects.update_or_create(
            user=user, defaults={"profile_set": group}
        )
    elif action == "profile-set-delete":
        group.delete()
    elif action in ("profile-set-create", "profile-set-save", "profile-set-import"):
        name = checked_name(payload.get("name"))
        members = payload.get("profiles")
        if not isinstance(members, list) or not 1 <= len(members) <= 100:
            raise ValueError("Choose 1 to 100 profiles")
        ids = []
        if action == "profile-set-import":
            for item in members:
                if not isinstance(item, dict):
                    raise TypeError("Invalid profile")
                title = checked_name(item.get("name"))
                config = item.get("configuration")
                validate_configuration(config, templates)
                profile = (
                    ImportProfile.objects.select_for_update()
                    .filter(name__iexact=title)
                    .first()
                )
                if profile and profile.configuration != config:
                    raise ValueError(f"Different profile already exists: {title}")
                if not profile:
                    profile = ImportProfile.objects.create(
                        name=title, configuration=config
                    )
                ids.append(profile.pk)
        else:
            ids = members
        if not all(type(i) is int and 0 < i <= 2147483647 for i in ids) or len(
            list(ImportProfile.objects.select_for_update().filter(pk__in=ids))
        ) != len(ids):
            raise ValueError("Missing or duplicate profile")
        group.name = name
        if group.pk:
            group.revision += 1
        group.save()
        group.profiles.set(ids)
    else:
        raise ValueError("Unknown profile set operation")
    return {**profile_list(user), "selectedSet": group.pk}


def checked_name(value):
    if (
        not isinstance(value, str)
        or not 1 <= len(value.strip()) <= 100
        or "\x00" in value
    ):
        raise ValueError("Enter a name of 1 to 100 characters")
    return value.strip()
