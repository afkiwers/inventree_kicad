"""Run with the InvenTree Django test runner and the KiCad plugin enabled."""

import unittest
from types import SimpleNamespace

try:
    from django.apps import apps
except ImportError:
    raise unittest.SkipTest("Requires InvenTree and Django") from None

if not apps.ready:
    raise unittest.SkipTest("Requires the InvenTree Django test runner")

from common.models import Parameter, ParameterTemplate
from company.models import Company, ManufacturerPart
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.test import TestCase
from inventree_kicad.library_import import review_batch
from part.models import Part, PartCategory


class LibraryImportTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(username="library-editor", is_superuser=True)
        self.reader = User.objects.create(username="library-reader")
        self.category = PartCategory.objects.create(name="Example capacitors")
        self.maker = Company.objects.create(
            name="Library test manufacturer", is_manufacturer=True
        )
        self.template = ParameterTemplate.objects.create(name="Rated voltage example")
        self.row = {
            "name": "Library test capacitor",
            "manufacturer": self.maker.name,
            "mpn": "C100N-25V/R",
            "category": self.category.pk,
            "parameters": {str(self.template.pk): "16 V"},
        }

    def preview(self, *rows):
        return review_batch(self.user, rows, False)

    def apply(self, *tokens):
        return review_batch(self.user, tokens, True)

    def test_import_action_visibility(self):
        from inventree_kicad.KiCadLibraryPlugin import KiCadLibraryPlugin

        plugin = KiCadLibraryPlugin()
        context = {"target_model": "partcategory", "target_id": self.category.pk}
        editor = SimpleNamespace(user=self.user)
        reader = SimpleNamespace(user=self.reader)
        self.assertEqual(plugin.get_ui_primary_actions(reader, context), [])
        self.assertEqual(
            plugin.get_ui_primary_actions(editor, {"target_model": "part"}), []
        )
        (action,) = plugin.get_ui_primary_actions(editor, context)
        self.assertEqual(action["context"]["category"], self.category.pk)
        self.assertEqual(
            action["context"]["url"], "/plugin/kicad-library-plugin/import/"
        )
        (index,) = plugin.get_ui_primary_actions(
            editor, {"target_model": "partcategory"}
        )
        self.assertIsNone(index["context"]["category"])

    def test_review_create_update_and_repeat(self):
        token = self.preview(self.row)[0]["token"]
        self.assertFalse(Part.objects.filter(category=self.category).exists())
        self.assertEqual(self.apply(token)[0]["action"], "Created")
        self.assertIn("error", self.apply(token)[0])
        part = ManufacturerPart.objects.get(
            manufacturer=self.maker, MPN=self.row["mpn"]
        ).part
        parameter = Parameter.objects.get(
            model_type=ContentType.objects.get_for_model(Part),
            model_id=part.pk,
            template=self.template,
        )
        self.assertEqual(parameter.data, "16 V")
        self.row["parameters"][str(self.template.pk)] = "25 V"
        result = self.preview(self.row)[0]
        self.assertEqual(result["fields"][-1]["current"], "16 V")
        self.assertEqual(result["fields"][-1]["proposed"], "25 V")
        self.assertEqual(self.apply(result["token"])[0]["action"], "Updated")
        self.assertEqual(self.preview(self.row)[0]["action"], "Unchanged")
        self.assertNotIn("token", self.preview(self.row)[0])

    def test_review_is_bound_to_user_and_target(self):
        token = self.preview(self.row)[0]["token"]
        with self.assertRaises(PermissionDenied):
            review_batch(self.reader, [token], True)
        with self.assertRaises(ValueError):
            self.apply(token + "x")
        self.assertIn("error", review_batch(self.reader, [self.row], False)[0])
        self.apply(token)
        self.row["description"] = "Reviewed description"
        update = self.preview(self.row)[0]["token"]
        Part.objects.filter(category=self.category).update(description="New edit")
        self.assertIn("error", self.apply(update)[0])
        self.assertEqual(
            Part.objects.get(category=self.category).description, "New edit"
        )

    def test_duplicates_and_partial_failure(self):
        token = self.preview(self.row)[0]["token"]
        self.assertTrue(all("error" in r for r in self.apply(token, token)))
        bad = dict(
            self.row,
            name="Invalid",
            mpn="INVALID",
            parameters={str(self.template.pk): "x" * 501},
        )
        results = self.apply(token, self.preview(bad)[0]["token"])
        self.assertEqual(results[0]["action"], "Created")
        self.assertIn("error", results[1])
        self.assertFalse(Part.objects.filter(name="Invalid").exists())
        self.assertFalse(
            ManufacturerPart.objects.filter(
                manufacturer=self.maker, MPN="INVALID"
            ).exists()
        )

    def test_ambiguous_match(self):
        for name in ("First", "Second"):
            part = Part.objects.create(
                name=name, description=name, category=self.category, purchaseable=True
            )
            ManufacturerPart.objects.create(
                part=part, manufacturer=self.maker, MPN=self.row["mpn"]
            )
        result = self.preview(self.row)[0]
        self.assertIn("error", result)
        self.assertNotIn("token", result)

    def test_profile_permissions_defaults_and_conflicts(self):
        from inventree_kicad.library_import import templates
        from inventree_kicad.profiles import profile_action

        def run(action, payload, actor=None):
            return profile_action(
                actor or self.user, "profile-" + action, payload, templates()
            )

        config = {
            "manufacturer": "Maker",
            "mpn": "Number",
            "description": "",
            "category": self.category.pathstring,
            "mappings": [["Voltage", self.template.name]],
        }
        payload = {"name": "Capacitors", "configuration": config}
        with self.assertRaises(PermissionDenied):
            run("create", payload, self.reader)
        created = run("create", payload)
        with self.assertRaises(ValueError):
            run("create", {**payload, "name": "capacitors"})
        ref = {"id": created["selected"], "revision": 1}
        for action in ("rename", "save", "delete"):
            with self.assertRaises(PermissionDenied):
                run(action, ref, self.reader)
        self.assertEqual(run("default", ref, self.reader)["default"], ref["id"])
        changed = run("rename", {**ref, "name": "New name"})
        self.assertIsNone(changed["default"])
        with self.assertRaises(ValueError):
            run("save", {**ref, **payload})
        with self.assertRaises(ValueError):
            run("delete", ref)
        run("delete", {**ref, "revision": 2})
        self.assertIsNone(
            profile_action(self.reader, "profiles", None, templates())["default"]
        )

    def test_sets(self):
        from inventree_kicad.library_import import templates
        from inventree_kicad.profiles import ImportProfile, profile_action

        def run(action, payload, user=None):
            return profile_action(
                user or self.user, "profile-set-" + action, payload, templates()
            )

        cfg = {
            "manufacturer": "M",
            "mpn": "N",
            "description": "",
            "mappings": [],
            "category": "",
            "rules": {
                "enabled": True,
                "priority": 50,
                "mode": "ANY",
                "conditions": [["Reference", "Equals", "R"]],
            },
        }
        item = {"name": "R", "configuration": cfg}
        bundle = {"name": "Board", "profiles": [item]}
        with self.assertRaises(PermissionDenied):
            run("import", bundle, self.reader)
        response = run("import", bundle)
        ref = {"id": response["selectedSet"], "revision": 1}
        self.assertEqual(run("default", ref, self.reader)["defaultSet"], ref["id"])
        self.assertIsNone(run("import", dict(bundle, name="Other"))["defaultSet"])
        with self.assertRaises(ValueError):
            run(
                "import",
                {
                    "name": "Bad",
                    "profiles": [
                        dict(item, name="Temp"),
                        dict(item, configuration=dict(cfg, mpn="Other")),
                    ],
                },
            )
        self.assertFalse(ImportProfile.objects.filter(name="Temp").exists())
        with self.assertRaises(ValueError):
            run(
                "import",
                {
                    "name": "Bad",
                    "profiles": [dict(item, configuration=dict(cfg, rules={}))],
                },
            )
        run("save", dict(ref, name="Board2", profiles=response["sets"][0]["profiles"]))
        with self.assertRaises(ValueError):
            run("delete", ref)
        run("delete", dict(ref, revision=2))
        self.assertTrue(ImportProfile.objects.filter(name="R").exists())

    def test_invalid_profile_targets(self):
        from inventree_kicad.library_import import templates
        from inventree_kicad.profiles import validate_configuration

        config = {
            "manufacturer": "Maker",
            "mpn": "MPN",
            "description": "",
            "category": "",
            "mappings": [],
        }
        for change in (
            {"manufacturer": "MPN"},
            {"category": "Unknown category"},
            {"mappings": [["Voltage", "Deleted template"]]},
            {"mappings": [["A", self.template.name], ["B", self.template.name]]},
            {"mappings": [["incomplete"]]},
            {"extra": "unknown"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_configuration({**config, **change}, templates())

    def test_profile_permission_in_login_response(self):
        from django.contrib.auth.models import Permission
        from inventree_kicad.profiles import MANAGE
        from users.serializers import get_user_permissions

        app, codename = MANAGE.split(".")
        permission = Permission.objects.get(
            content_type__app_label=app, codename=codename
        )
        self.reader.user_permissions.add(permission)
        self.assertIn("manage", get_user_permissions(self.reader)["importprofile"])
