"""Preview and apply selected native library symbols, one transaction per part."""

import hashlib
import logging
from collections import Counter

from common.models import Parameter, ParameterTemplate
from company.models import Company, ManufacturerPart
from django.contrib.contenttypes.models import ContentType
from django.core import signing
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import render
from part.models import Part, PartCategory
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from users.permissions import check_user_permission

from .profiles import profile_action
from .symbols import scan

logger = logging.getLogger(__name__)
SALT = "inventree_kicad.library_import"
MAX_ROWS = 100


def require(user, model, action):
    if not check_user_permission(user, model, action):
        raise PermissionDenied(
            f"Missing {action} permission for {model._meta.verbose_name}"
        )


def templates():
    return ParameterTemplate.objects.filter(
        Q(model_type=None) | Q(model_type=ContentType.objects.get_for_model(Part))
    )


def validate_source(row):
    for field in ("name", "manufacturer", "mpn"):
        value = row.get(field)
        if not isinstance(value, str) or not value.strip() or value != value.strip():
            raise ValueError(f"Missing or invalid {field}")
    if type(row.get("category")) is not int:
        raise ValueError("Select a category")
    values = row.get("parameters")
    if not isinstance(values, dict) or len(values) > 100:
        raise ValueError("Invalid parameter mapping")
    for key, value in values.items():
        if (
            not key.isascii()
            or not key.isdecimal()
            or key.startswith("0")
            or len(key) > 18
            or not isinstance(value, str)
            or not value.strip()
        ):
            raise ValueError("Invalid parameter value")
    if not isinstance(row.get("description", ""), str):
        raise ValidationError("Invalid description")


def inspect_row(user, row, *, lock=False):
    """Resolve the same identity, fields and permissions at both review and commit."""

    def query(manager):
        return manager.select_for_update() if lock else manager.all()

    makers = list(
        query(Company.objects).filter(name=row["manufacturer"], is_manufacturer=True)[
            :2
        ]
    )
    if len(makers) != 1:
        raise ValueError("Select an exact, unique existing manufacturer")
    maker = makers[0]
    links = list(
        query(ManufacturerPart.objects).filter(manufacturer=maker, MPN=row["mpn"])[:2]
    )
    if len(links) > 1:
        raise ValueError("Multiple parts match this manufacturer and MPN")
    category = query(PartCategory.objects).get(pk=row["category"], structural=False)
    if links:
        part = query(Part.objects).get(pk=links[0].part_id)
        if part.locked or not part.active:
            raise ValueError("Part is locked or inactive")
    else:
        if Part.objects.filter(name__iexact=row["name"]).exists():
            raise ValueError(
                "Part name already exists with no matching manufacturer and MPN"
            )
        part = Part(name=row["name"], purchaseable=True, creation_user=user)
        require(user, Part, "add")
        require(user, ManufacturerPart, "add")

    version = None
    if part.pk:
        state = [field.value_to_string(part) for field in part._meta.concrete_fields]
        version = hashlib.sha256(repr(state).encode()).hexdigest()
    changes = []

    def field(label, before, after):
        changes.append({"field": label, "current": before, "proposed": after})

    field("Name", part.name if part.pk else None, part.name)
    field(
        "Category",
        part.category.pathstring if part.category_id else None,
        category.pathstring,
    )
    part.category = category
    if row.get("description"):
        field("Description", part.description if part.pk else None, row["description"])
        part.description = row["description"]
    if not part.pk and not part.description:
        part.description = row["name"]
        field("Description", None, part.description)

    pending = []
    versions = []
    for key, value in sorted(row["parameters"].items()):
        template = query(templates()).get(pk=int(key))
        parameter = None
        if part.pk:
            parameter = (
                query(Parameter.objects)
                .filter(
                    model_type=ContentType.objects.get_for_model(Part),
                    model_id=part.pk,
                    template=template,
                )
                .first()
            )
        previous = parameter.data if parameter else None
        versions.append(
            [
                template.pk,
                parameter.pk if parameter else None,
                str(parameter.updated) if parameter else None,
            ]
        )
        field(str(template), previous, value)
        if previous != value:
            if not Part.check_related_permission(
                "change" if parameter else "add", user
            ):
                raise PermissionDenied("Missing permission to write part parameters")
            pending.append((template, parameter, value))

    changed = any(item["current"] != item["proposed"] for item in changes)
    if part.pk and changed:
        require(user, Part, "change")
    action = "Create" if not part.pk else "Update" if changed else "Unchanged"
    plan = {
        "action": action,
        "fields": changes,
        "target": part.pk,
        "maker": maker.pk,
        "version": version,
        "link": links[0].pk if links else None,
        "versions": versions,
    }
    return plan, part, maker, pending


@transaction.atomic
def apply_row(user, row, reviewed):
    plan, part, maker, pending = inspect_row(user, row, lock=True)
    if plan != reviewed:
        raise ValueError("Record changed after preview. Review it again.")
    if plan["action"] == "Unchanged":
        return "Unchanged"
    if not part.pk or any(
        field["field"] in ("Category", "Description")
        and field["current"] != field["proposed"]
        for field in plan["fields"]
    ):
        part.save()
    if plan["action"] == "Create":
        link = ManufacturerPart(part=part, manufacturer=maker, MPN=row["mpn"])
        link.full_clean()
        link.save()
    for template, parameter, value in pending:
        if parameter is None:
            parameter = Parameter(
                model_type=ContentType.objects.get_for_model(Part),
                model_id=part.pk,
                template=template,
            )
        parameter.data = value
        parameter.full_clean()
        parameter.save(updated_by=user)
        parameter.refresh_from_db()
        if parameter.data != value:
            raise ValueError(f"{template} would convert the reviewed value")
    return "Created" if plan["action"] == "Create" else "Updated"


def review_batch(user, items, applying):
    entries = []
    for item in items:
        if applying:
            if not isinstance(item, str):
                raise TypeError("Invalid preview")
            try:
                owner, row, plan = signing.loads(item, salt=SALT, max_age=1800)
            except (signing.BadSignature, TypeError, AttributeError) as exc:
                raise ValueError("Invalid or expired preview. Review again.") from exc
            if owner != user.pk:
                raise PermissionDenied
        else:
            row, plan = item, None
        if not isinstance(row, dict):
            raise TypeError("Invalid row")
        entries.append((row, plan))

    identities = Counter(
        (str(row.get("manufacturer")), str(row.get("mpn"))) for row, _ in entries
    )
    reviewed_targets = Counter(
        plan["target"] for _, plan in entries if plan and plan["target"]
    )
    results = []
    for row, plan in entries:
        result = {
            "name": row.get("name"),
            "manufacturer": row.get("manufacturer"),
            "mpn": row.get("mpn"),
        }
        try:
            validate_source(row)
            if identities[row["manufacturer"], row["mpn"]] > 1:
                raise ValueError("Duplicate manufacturer and MPN in this selection")
            if applying:
                if plan["target"] and reviewed_targets[plan["target"]] > 1:
                    raise ValueError("Multiple changes for the same part")
                result["action"] = apply_row(user, row, plan)
            else:
                plan, *_ = inspect_row(user, row)
                result.update(
                    action=plan["action"], fields=plan["fields"], target=plan["target"]
                )
                if plan["action"] != "Unchanged":
                    result["token"] = signing.dumps(
                        [user.pk, row, plan], salt=SALT, compress=True
                    )
        except (ValueError, PermissionDenied, ValidationError) as exc:
            result["error"] = str(exc)
        except ObjectDoesNotExist:
            result["error"] = "Category, template or target unavailable. Review again."
        except Exception:
            logger.exception("KiCad library import failed")
            result["error"] = "Import failed. Check the record and preview again."
        results.append(result)
    if not applying:
        targets = Counter(item.get("target") for item in results)
        for item in results:
            if item.get("target") and targets[item["target"]] > 1:
                item.pop("token", None)
                item.pop("action", None)
                item["error"] = (
                    "Multiple selected symbols match this part. Review separately."
                )
    return results


VIEW_MODELS = (
    Part,
    PartCategory,
    Company,
    ManufacturerPart,
    Parameter,
    ParameterTemplate,
)


def can_import(user):
    """Show the entry point to users who can create or edit catalogue parts."""
    return all(
        check_user_permission(user, model, "view") for model in VIEW_MODELS
    ) and (
        check_user_permission(user, Part, "change")
        or (
            check_user_permission(user, Part, "add")
            and check_user_permission(user, ManufacturerPart, "add")
        )
    )


class LibraryImport(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        for model in VIEW_MODELS:
            require(request.user, model, "view")

    def get(self, request):
        return render(request, "inventree_kicad/import.html")

    def post(self, request):
        try:
            if not isinstance(request.data, dict):
                raise TypeError("Expected an import request")
            action = request.data.get("action")
            if isinstance(action, str) and (
                action == "profiles" or action.startswith("profile-")
            ):
                if not can_import(request.user):
                    raise PermissionDenied
                return Response(
                    profile_action(
                        request.user, action, request.data.get("rows"), templates()
                    )
                )
            if action == "scan":
                upload = request.FILES.get("library")
                if not upload or not upload.name.lower().endswith(".kicad_sym"):
                    raise ValueError("Choose a .kicad_sym library")
                if upload.size > 16 * 1024 * 1024:
                    raise ValueError("Library exceeds 16 MiB")
                rows = scan(upload.read().decode("utf-8"))
                categories = PartCategory.objects.filter(structural=False)
                return Response(
                    {
                        "symbols": rows,
                        "categories": [[c.pk, c.pathstring] for c in categories],
                        "templates": [
                            [t.pk, str(t), t.name] for t in templates().order_by("name")
                        ],
                    }
                )
            items = request.data.get("rows")
            if (
                action not in ("preview", "apply")
                or not isinstance(items, list)
                or not 1 <= len(items) <= MAX_ROWS
            ):
                raise ValueError(f"Select between 1 and {MAX_ROWS} symbols")
            return Response(
                {"results": review_batch(request.user, items, action == "apply")}
            )
        except (ValueError, TypeError) as exc:
            return Response({"detail": str(exc)}, status=400)
