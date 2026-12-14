"""Run with the InvenTree Django test runner and the KiCad plugin enabled."""

import unittest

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
from part.models import Part, PartCategory

from inventree_kicad.library_import import review_batch


class LibraryImportTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(username="library-editor", is_superuser=True)
        self.reader = User.objects.create(username="library-reader")
        self.category = PartCategory.objects.create(name="Example capacitors")
        self.maker = Company.objects.create(
            name="Example Components", is_manufacturer=True
        )
        self.template = ParameterTemplate.objects.create(name="Rated voltage example")
        self.row = {
            "name": "C-100n",
            "manufacturer": self.maker.name,
            "mpn": "C100N-25V/R",
            "category": self.category.pk,
            "parameters": {str(self.template.pk): "16 V"},
        }

    def preview(self, *rows):
        return review_batch(self.user, rows, False)

    def apply(self, *tokens):
        return review_batch(self.user, tokens, True)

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
