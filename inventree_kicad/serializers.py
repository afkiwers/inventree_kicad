import logging
from decimal import Decimal

from common.models import Parameter
from company.models import Company, ManufacturerPart, SupplierPart
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from InvenTree.helpers import decimal2string, str2bool
from InvenTree.helpers_model import construct_absolute_url
from part.filters import (
    annotate_build_order_allocations,
    annotate_sales_order_allocations,
    annotate_total_stock,
    annotate_variant_quantity,
    variant_stock_query,
)
from part.models import Part, PartCategory
from rest_framework import serializers
from rest_framework.reverse import reverse_lazy

from .models import FootprintParameterMapping, SelectedCategory
from .templates import ParameterValues, render_template, template_error

logger = logging.getLogger("inventree")

# Default KiCad fields, which must not be overwritten by custom supplier fields
KICAD_RESERVED_FIELDS = {
    "value",
    "footprint",
    "datasheet",
    "reference",
    "description",
    "keywords",
}

# Fields which can neither be renamed by the field mapping nor be used as a new field name.
# 'InvenTree' holds the part ID, which other tools rely on.
KICAD_PROTECTED_FIELDS = KICAD_RESERVED_FIELDS | {"inventree"}

# Fields which cannot be filled from a template in the field mapping.
# The other default KiCad fields (value, description, keywords, datasheet) can be.
KICAD_TEMPLATE_PROTECTED_FIELDS = {"footprint", "reference", "inventree"}


def is_template(source: str) -> bool:
    """Field mapping rows whose source contains '{' fill a field from a template."""
    return "{" in source


def _determine_part_name(part, use_ipn: bool = False) -> str:
    """Resolve part name for KiCad based on plugin setting."""
    return part.IPN or part.name if use_ipn else part.name


def format_stock_description(format_string: str, part, stock, params=None) -> str:
    """Format the KiCad description of a part using the stock count display format.

    {0} is the part description, {1} the formatted stock count, and {part.<attr>}
    gives access to selected part attributes. Raises an exception if the format is invalid.
    """
    return render_template(
        format_string,
        part,
        stock=stock,
        params=params,
        args=(part.description, decimal2string(stock)),
    )


class KicadPartSerializer(serializers.ModelSerializer):
    """Custom model serializer for a single KiCad part instance."""

    def get_api_url(self):
        """Return the API url associated with this serializer"""
        return reverse_lazy("api-kicad-part-list")

    def __init__(self, *args, **kwargs):
        """Custom initialization for this serializer.

        As we need to have access to the parent plugin instance,
        we pass it in via the kwargs.
        """
        self.plugin = kwargs.pop("plugin")
        self.enable_stock_count = self.stock_count_enabled(self.plugin)
        super().__init__(*args, **kwargs)

    @staticmethod
    def stock_count_enabled(plugin):
        """Return True if stock information should be computed and exported."""
        return str2bool(plugin.get_setting("KICAD_ENABLE_STOCK_COUNT", False))

    def get_fields(self):
        """Only expose the 'stock' field if stock information is enabled.

        The stock annotations are only added to the queryset when the setting is
        enabled (see annotate_queryset), so the field must be dropped otherwise.
        """
        fields = super().get_fields()

        if not self.enable_stock_count:
            fields.pop("stock", None)

        return fields

    class Meta:
        """Metaclass defining serializer fields"""

        model = Part

        fields = [
            "id",
            "name",
            "description",
            "symbolIdStr",
            "stock",
            "fields",
            "exclude_from_bom",
            "exclude_from_board",
            "exclude_from_sim",
        ]

    # Serializer field definitions
    id = serializers.CharField(source="pk", read_only=True)
    symbolIdStr = serializers.SerializerMethodField("get_symbol")
    exclude_from_bom = serializers.SerializerMethodField("get_exclude_from_bom")
    exclude_from_board = serializers.SerializerMethodField("get_exclude_from_board")
    exclude_from_sim = serializers.SerializerMethodField("get_exclude_from_sim")

    name = serializers.SerializerMethodField("get_name")
    description = serializers.SerializerMethodField("get_description")
    stock = serializers.SerializerMethodField("get_stock")
    fields = serializers.SerializerMethodField("get_kicad_fields")

    def get_name(self, part):
        """Return the part name sent to KiCad, which links placed symbols to the library.

        If the part name template is set, it is used; otherwise (or if it renders empty)
        the part name, or the IPN if 'Use IPN Instead of Name' is enabled.
        """
        # Cache the settings
        if not hasattr(self, "use_ipn"):
            self.use_ipn = str2bool(
                self.plugin.get_setting("KICAD_USE_IPN_AS_NAME", False)
            )
            self.name_template = self.plugin.get_name_template()

        if self.name_template:
            try:
                name = render_template(
                    self.name_template, part, params=self.get_parameter_values(part)
                )
            except Exception as exc:
                self.warn_once(
                    "KiCad part name template '%s' failed: %s",
                    self.name_template,
                    template_error(exc),
                )
                name = ""

            if name:
                return name

        return _determine_part_name(part, self.use_ipn)

    @staticmethod
    def get_unallocated_stock(part):
        """Compute the 'unallocated stock' quantity for the given part instance.

        The underlying quantities (in_stock, variant_stock, allocated_to_sales_orders,
        allocated_to_build_orders) are annotated onto the queryset as raw subquery
        aggregates. This final combination is deliberately done in Python rather than
        as further chained `.annotate()` calls: Django cannot reference a SELECT alias
        from within the same query, so each `F('in_stock')`-style reference in a later
        annotation gets the *entire* originating subquery re-inlined into the SQL. That
        turned each of these (already subquery-heavy) annotations into 2-3 copies of
        themselves per part in the generated query.
        """
        in_stock = Decimal(part.in_stock or 0)
        variant_stock = Decimal(str(part.variant_stock or 0))
        allocated_to_sales_orders = Decimal(part.allocated_to_sales_orders or 0)
        allocated_to_build_orders = Decimal(part.allocated_to_build_orders or 0)

        total_in_stock = in_stock + variant_stock
        unallocated_stock = (
            total_in_stock - allocated_to_sales_orders - allocated_to_build_orders
        )

        return max(unallocated_stock, Decimal(0))

    def get_stock(self, part):
        """Custom name function.

        This will extract stock information and add it to a separate key variable which
        can be displayed inside the symbol picker
        """
        # In-stock quantity should be annotated to the queryset
        stock_count = self.get_unallocated_stock(part)

        try:
            stock_count = decimal2string(stock_count)
        except Exception:
            logger.exception("Failed to format stock count")

        return stock_count

    def get_description(self, part):
        """Custom name function.

        This will allow users to display stock information
        if they enable it.
        """
        description = part.description

        if self.enable_stock_count:
            if not hasattr(self, "stock_count_format"):
                self.stock_count_format = self.plugin.get_stock_format()

            # In-stock quantity should be annotated to the queryset
            stock_count = self.get_unallocated_stock(part)

            try:
                description = format_stock_description(
                    self.stock_count_format,
                    part,
                    stock_count,
                    params=self.get_parameter_values(part),
                )
            except Exception:
                logger.exception("Failed to format stock count")

        return description

    def get_plugin_setting(self, key, default=None):
        """Helper function to get plugin settings.

        Here, we cache the entire plugin settings dict on first access,
        to reduce the number of database hits.
        """
        if not hasattr(self, "_plugin_settings"):
            self._plugin_settings = self.plugin.get_settings_dict()

        return self._plugin_settings.get(key, default)

    def get_kicad_category(self, part):
        """For the provided part instance, find the associated SelectedCategory instance.

        If there are multiple possible associations, return the "deepest" one.
        """
        if not hasattr(self, "_kicad_category_cache"):
            self._kicad_category_cache = {}

        # If the selected part does not have a category, return None
        if not part.category_id:
            return None

        # Prevent duplicate lookups for parts which share the same category
        if part.category_id in self._kicad_category_cache:
            return self._kicad_category_cache[part.category_id]

        # Get the category tree for the selected part
        categories = part.category.get_ancestors(include_self=True)

        kicad_category = (
            SelectedCategory.objects
            .filter(category__in=categories)
            .order_by("-category__level")
            .first()
        )

        self._kicad_category_cache[part.category_id] = kicad_category

        return kicad_category

    def get_parameter_value(self, part, template_id, backup_value=""):
        """Return the value of the specified parameter for the given part instance.

        - If the parameter template is not specified, return empty string
        - If the part does not have a matching parameter, return empty string
        """
        if template_id in [None, ""]:
            return backup_value

        # Find a matching parameter
        # Note: We have already pre-fetched the parameters, so it is cheaper to iterate in Python
        for param in part.parameters:
            if str(param.template_id) == str(template_id):
                return param.data

        # Did not find a matching parameter - return backup value
        return backup_value

    def get_reference(self, part):
        """Return the reference associated with this part

        - First, check if the part has a reference assigned (via parameter)
        - Otherwise, fallback to the default reference for the KiCad Category
        """
        # Default value is "X"
        reference = "X"

        # Fallback to the "default" reference for the associated SelectedCategory instance
        if kicad_category := self.get_kicad_category(part):
            reference = kicad_category.default_reference

        # Find the reference parameter value associated with this part instance
        template_id = self.get_plugin_setting("KICAD_REFERENCE_PARAMETER")

        reference = self.get_parameter_value(part, template_id, backup_value=reference)

        return str(reference)

    def get_symbol(self, part):
        """Return the symbol associated with this part.

        - First, check if the part has a symbol assigned (via parameter)
        - Otherwise, fallback to the default symbol for the KiCad Category
        """
        # By default, empty (unspecified) symbol value
        symbol = ""

        # Fallback to the "default" symbol for the associated SelectedCategory instance
        if kicad_category := self.get_kicad_category(part):
            symbol = kicad_category.default_symbol

        # Find the symbol parameter value associated with this part instance
        template_id = self.get_plugin_setting("KICAD_SYMBOL_PARAMETER", None)

        symbol = self.get_parameter_value(part, template_id, backup_value=symbol)

        if not symbol:
            symbol = template_id = self.get_plugin_setting(
                "DEFAULT_FOR_MISSING_SYMBOL", ""
            )

        # KiCad does not like colons in their symbol names.
        # Check if there is more than one colon present, if so rebuild string and honour only the first
        # colon. Replace the other colons with underscores.
        cnt = symbol.count(":")
        if cnt != 1 and len(symbol) != 0:
            spilt_str = symbol.split(":")
            tmp_str = ""

            for iter, s in enumerate(spilt_str):
                tmp_str += s

                if iter < 1:
                    tmp_str += ":"
                elif iter < cnt:  # make sure we suppress postfixes
                    tmp_str += "_"

            symbol = tmp_str

        return str(symbol)

    def get_footprint(self, part):
        """Return the footprint associated with this part.

        - First, check if the part has a footprint assigned (via parameter)
        - Then, check if there is a valid footprint mapping
        - Otherwise, fallback to the default footprint for the KiCad Category
        """
        footprint = ""
        footprint_mappings = None
        template_id = None

        if kicad_category := self.get_kicad_category(part):
            footprint = kicad_category.default_footprint
            footprint_mappings = self.get_footprint_mappings(kicad_category)
            template = kicad_category.footprint_parameter_template

            if template:
                template_id = kicad_category.footprint_parameter_template.id

        if not template_id:
            template_id = self.get_plugin_setting("KICAD_FOOTPRINT_PARAMETER", None)

        footprint = self.get_parameter_value(part, template_id, backup_value=footprint)

        if footprint_mappings:
            footprint_mapping = next(
                (fm for fm in footprint_mappings if fm.parameter_value == footprint),
                None,
            )
            if footprint_mapping:
                footprint = footprint_mapping.kicad_footprint

        return str(footprint)

    def get_footprint_mappings(self, kicad_category):
        """Return the list of FootprintParameterMapping objects for the given category.

        Results are cached per-category on this serializer instance, as the
        same (reused) instance handles every part in the response list.
        """
        if not hasattr(self, "_footprint_mappings_cache"):
            self._footprint_mappings_cache = {}

        if kicad_category.id not in self._footprint_mappings_cache:
            self._footprint_mappings_cache[kicad_category.id] = list(
                FootprintParameterMapping.objects.filter(kicad_category=kicad_category)
            )

        return self._footprint_mappings_cache[kicad_category.id]

    def get_datasheet(self, part):
        """Return the datasheet associated with this part.

        Here, we look at the attachments associated with the part,
        and return the first one which has a comment matching "datasheet"
        """
        if not hasattr(self, "_datasheet_cache"):
            self._datasheet_cache = self._build_datasheet_cache()

        datasheet = self._datasheet_cache.get(part.pk)

        if datasheet:
            try:
                return datasheet.fully_qualified_url()
            except AttributeError:
                # This version of InvenTree does not seem to support fully_qualified_urls
                return _("Unable to create a URL for the datasheet")

        # Default, return empty string
        return ""

    def _build_datasheet_cache(self):
        """Bulk-fetch the 'datasheet' attachment for every part being serialized.

        This serializer instance is reused across the whole response list, so a
        single query here replaces what would otherwise be one query per part.
        """
        from common.models import Attachment

        # For a list response, `self.parent` is the wrapping ListSerializer,
        # which holds the full page of part instances. For a single-part
        # response (e.g. PartDetail), fall back to this serializer's instance.
        parts = self.parent.instance if self.parent is not None else self.instance

        if parts is None:
            return {}

        try:
            part_ids = [obj.pk for obj in parts]
        except TypeError:
            part_ids = [parts.pk]

        attachments = Attachment.objects.filter(
            model_type="part",
            model_id__in=part_ids,
            comment__iexact="datasheet",
        ).order_by("id")

        cache = {}

        for attachment in attachments:
            # Match the original .first() semantics: keep the lowest-id match per part
            cache.setdefault(attachment.model_id, attachment)

        return cache

    def get_value(self, part):
        """Return the value associated with this part.

        If the part value has been specified via parameter, return that.
        Otherwise, simply return the name of the part
        """
        # Return IPN as value if desired
        if self.get_plugin_setting("KICAD_INCLUDE_IPN") == "include_as_value":
            return str(part.IPN)

        # Fallback to the part name
        value = part.name

        # Find the value parameter value associated with this part instance
        template_id = self.get_plugin_setting("KICAD_VALUE_PARAMETER", None)

        value = self.get_parameter_value(part, template_id, backup_value=value)

        # it looks like there's not value parameter specified
        if value == part.name and (kicad_category := self.get_kicad_category(part)):
            value_parameter = kicad_category.default_value_parameter_template

            if value_parameter:
                value = self.get_parameter_value(
                    part, value_parameter.id, backup_value=value
                )

        return str(value)

    def get_custom_fields(self, part, excluded_field_names):
        """Return a set of 'custom' fields for this part

        Here, we return all the part parameters which are not already used
        """
        excluded_templates = [
            self.get_plugin_setting("KICAD_SYMBOL_PARAMETER", None),
            self.get_plugin_setting("KICAD_FOOTPRINT_PARAMETER", None),
            self.get_plugin_setting("KICAD_REFERENCE_PARAMETER", None),
            self.get_plugin_setting("KICAD_EXCLUDE_FROM_BOM_PARAMETER", None),
            self.get_plugin_setting("KICAD_EXCLUDE_FROM_BOARD_PARAMETER", None),
            self.get_plugin_setting("KICAD_EXCLUDE_FROM_SIM_PARAMETER", None),
            self.get_plugin_setting("KICAD_VALUE_PARAMETER", None),
            self.get_plugin_setting("KICAD_FIELD_VISIBILITY_PARAMETER", None),
        ]

        # exclude default value parameter template. This will be used for the actual value
        # so we don't want it to appear as an additional field.
        if kicad_category := self.get_kicad_category(part):
            if kicad_category.default_value_parameter_template:
                excluded_templates.append(
                    str(kicad_category.default_value_parameter_template.id)
                )

        # Build out an absolute URL for the part instance
        url = construct_absolute_url(
            f"/{settings.FRONTEND_URL_BASE}/part/{part.id}/",
            request=self.context.get("request"),
        )

        # Always include the InvenTree field, which has the ID of the part
        fields = {
            "InvenTree": {"value": f"{part.id}", "visible": "False"},
            "Part URL": {"value": url, "visible": "False"},
        }

        include_ipn = self.get_plugin_setting("KICAD_INCLUDE_IPN")

        if include_ipn in ("include_hidden", "include_visible"):
            fields["IPN"] = {
                "value": f"{part.IPN}",
                "visible": str(include_ipn == "include_visible"),
            }

        # Find the value parameter value associated with this part instance
        template_id = self.get_plugin_setting("KICAD_FIELD_VISIBILITY_PARAMETER", None)
        kicad_local_field_visibility = None
        try:
            # check if local parameter set, if so extract fields that need displaying in KiCad
            kicad_local_field_visibility = self.get_parameter_value(
                part, template_id, None
            ).split(",")

            # make lower case and strip
            kicad_local_field_visibility = [
                field.strip().lower() for field in kicad_local_field_visibility
            ]

        except AttributeError:
            pass  # ignore if there are any issues

        # load the global visibility settings if available and valid
        try:
            kicad_global_field_visibility = self.get_plugin_setting(
                "KICAD_FIELD_VISIBILITY_PARAMETER_GLOBAL", None
            ).split(",")

            kicad_global_field_visibility = [
                field.strip().lower() for field in kicad_global_field_visibility
            ]

        except AttributeError:
            pass  # ignore if there are any issues

        # Check if we should include the parameter units in custom parameters
        kicad_include_units_in_parameters = str2bool(
            self.get_plugin_setting("KICAD_INCLUDE_UNITS_IN_PARAMETERS", True)
        )

        # Note: `parameters_list` (and its `template`) is prefetched at the queryset
        # level. Chaining `.prefetch_related(...)` here would clone the queryset and
        # discard that prefetch cache, forcing a fresh DB query for every part.
        parameters = part.parameters_list.all()

        for parameter in parameters:
            # Exclude any which have already been used for default KiCad fields
            if str(parameter.template.pk) in excluded_templates:
                continue

            # Skip any which conflict with KiCad field names
            if parameter.template.name.lower() in excluded_field_names:
                continue

            # Skip empty parameters (e.g. created from category templates but never filled in)
            if not str(parameter.data or "").strip():
                continue

            is_visible = (
                "True"
                if parameter.template.name.lower().strip()
                in kicad_global_field_visibility
                else "False"
            )

            # Check if there is a local override
            if kicad_local_field_visibility is not None:
                is_visible = (
                    "True"
                    if parameter.template.name.lower().strip()
                    in kicad_local_field_visibility
                    else "False"
                )

            units = ""
            if kicad_include_units_in_parameters:
                units = f"{parameter.units}"

            fields[parameter.template.name] = {
                "value": f"{parameter.data}{units}".strip(),
                "visible": is_visible,
            }

        return fields

    def get_allowed_supplier_ids(self):
        """Return the set of supplier IDs selected in the plugin settings.

        An empty set means that no filter is applied (all suppliers are allowed).
        """
        if not hasattr(self, "_allowed_supplier_ids"):
            self._allowed_supplier_ids = set(self.plugin.get_supplier_filter())

        return self._allowed_supplier_ids

    def is_supplier_allowed(self, supplier_part):
        """Check if the supplier of the provided SupplierPart passes the supplier filter."""
        allowed = self.get_allowed_supplier_ids()
        return not allowed or supplier_part.supplier_id in allowed

    def get_supplier_field_name(self, supplier_part):
        """Return the custom KiCad field name for the supplier of the provided SupplierPart.

        The field name is taken from the supplier (company) parameter selected in the
        KICAD_SUPPLIER_FIELD_PARAMETER setting. Returns None if not configured / not set.
        """
        if not hasattr(self, "_supplier_field_names"):
            self._supplier_field_names = {}
            template_id = self.get_plugin_setting(
                "KICAD_SUPPLIER_FIELD_PARAMETER", None
            )

            if template_id not in [None, ""]:
                parameters = Parameter.objects.filter(
                    model_type=ContentType.objects.get_for_model(Company),
                    template_id=template_id,
                )

                self._supplier_field_names = {
                    p.model_id: str(p.data).strip()
                    for p in parameters
                    if str(p.data or "").strip()
                }

        return self._supplier_field_names.get(supplier_part.supplier_id, None)

    def add_custom_supplier_fields(self, kicad_fields, supplier_parts):
        """Add custom supplier fields for supplier parts whose supplier defines a custom field name.

        Returns the list of supplier parts which do *not* have a custom field (default handling).
        """
        remaining = []

        for sp_part in supplier_parts:
            field_name = self.get_supplier_field_name(sp_part)

            # Never overwrite the default KiCad fields (value, footprint, ...)
            if not field_name or field_name.lower() in KICAD_RESERVED_FIELDS:
                remaining.append(sp_part)
                continue

            # Multiple supplier parts from the same supplier are combined into one field
            values = [
                v
                for v in kicad_fields.get(field_name, {}).get("value", "").split(", ")
                if v
            ]

            if sp_part.SKU and sp_part.SKU not in values:
                values.append(sp_part.SKU)

            kicad_fields[field_name] = {
                "value": ", ".join(values),
                "visible": "False",
            }

        return remaining

    def get_supplier_part_fields(self, part):
        """Return a set of fields for supplier and manufacturer information to be used in the KiCad symbol library"""
        manufacturer_parts = ManufacturerPart.objects.filter(
            part=part.pk
        ).prefetch_related("supplier_parts")

        supplier_parts_used = set()
        kicad_fields = {}
        filter_active = bool(self.get_allowed_supplier_ids())
        mp_idx = 0

        for mp_part in manufacturer_parts:
            all_supplier_parts = list(mp_part.supplier_parts.all())

            supplier_parts = [
                sp for sp in all_supplier_parts if self.is_supplier_allowed(sp)
            ]

            supplier_parts_used.update(supplier_parts)
            supplier_parts = self.add_custom_supplier_fields(
                kicad_fields, supplier_parts
            )

            # Skip the manufacturer part if none of its supplier parts are left for the
            # default fields, i.e. all suppliers were filtered out or have a custom field.
            # Manufacturer parts without any supplier parts are only kept if no supplier
            # filter is active.
            if not supplier_parts and (filter_active or all_supplier_parts):
                continue

            mp_idx += 1

            # get manufacturer and MPN
            manufacturer_name = (
                mp_part.manufacturer.name if mp_part and mp_part.manufacturer else ""
            )
            manufacturer_mpn = mp_part.MPN if mp_part else ""

            # create fields for manufacturer and MPN
            kicad_fields[f"Manufacturer_{mp_idx}"] = {
                "value": manufacturer_name,
                "visible": "False",
            }
            kicad_fields[f"MPN_{mp_idx}"] = {
                "value": manufacturer_mpn,
                "visible": "False",
            }

            for sp_idx, sp_part in enumerate(supplier_parts):
                # get supplier and SKU
                supplier_name = (
                    sp_part.supplier.name if sp_part and sp_part.supplier else ""
                )
                supplier_sku = sp_part.SKU if sp_part else ""

                # create fields for supplier and SKU
                kicad_fields[f"Supplier_{mp_idx}_{sp_idx + 1}"] = {
                    "value": supplier_name,
                    "visible": "False",
                }
                kicad_fields[f"SPN_{mp_idx}_{sp_idx + 1}"] = {
                    "value": supplier_sku,
                    "visible": "False",
                }

        # add any supplier parts that are not associated with a manufacturer part
        supplier_parts = [
            sp
            for sp in SupplierPart.objects.filter(part__pk=part.pk)
            if sp not in supplier_parts_used and self.is_supplier_allowed(sp)
        ]

        supplier_parts_used.update(supplier_parts)
        supplier_parts = self.add_custom_supplier_fields(kicad_fields, supplier_parts)

        for sp_idx, sp_part in enumerate(supplier_parts):
            supplier_parts_used.add(sp_part)

            supplier_name = (
                sp_part.supplier.name if sp_part and sp_part.supplier else ""
            )
            supplier_sku = sp_part.SKU if sp_part else ""

            kicad_fields[f"Supplier_{sp_idx + 1}"] = {
                "value": supplier_name,
                "visible": "False",
            }
            kicad_fields[f"SPN_{sp_idx + 1}"] = {
                "value": supplier_sku,
                "visible": "False",
            }

        return kicad_fields

    def get_kicad_fields(self, part):
        """Return a set of fields to be used in the KiCad symbol library"""
        # Default KiCad Fields
        kicad_default_fields = {
            "value": {
                "value": self.get_value(part),
            },
            "footprint": {"value": self.get_footprint(part), "visible": "False"},
            "datasheet": {"value": self.get_datasheet(part), "visible": "False"},
            "reference": {
                "value": self.get_reference(part),
                "visible": "True",
            },
            "description": {
                "value": str(part.description) if part.description else "",
                "visible": "False",
            },
            "keywords": {
                "value": str(part.keywords) if part.keywords else "",
                "visible": "False",
            },
        }

        fields = kicad_default_fields | self.get_custom_fields(
            part, list(kicad_default_fields.keys())
        )

        if str2bool(self.get_plugin_setting("KICAD_ENABLE_MANUFACTURER_DATA", False)):
            fields = fields | self.get_supplier_part_fields(part)

        return self.apply_field_mapping(fields, part)

    def get_field_mapping(self):
        """Return the field mapping, split into (renames, templates).

        - renames: {lower-case source field name: new name}
        - templates: [(template, field name), ...] for rows whose source contains '{'

        Read once per serializer instance, which is reused for the whole response list.
        """
        if not hasattr(self, "_field_mapping"):
            rows = self.plugin.get_field_mapping()

            self._field_mapping = (
                {
                    row["from"].lower(): row["to"]
                    for row in rows
                    if not is_template(row["from"])
                },
                [(row["from"], row["to"]) for row in rows if is_template(row["from"])],
            )

        return self._field_mapping

    def apply_field_mapping(self, fields, part):
        """Apply the field mapping (issue #169) to the KiCad fields of a part.

        - Without a mapping, the fields are returned unchanged.
        - Renames: source names match case-insensitively; protected fields are never
          renamed. A rename onto a name which another (not renamed) field already uses
          is skipped, so no field is silently overwritten.
        - Templates: fill a field from a template, e.g. {part.IPN} -> 'SKU'. This
          deliberately replaces a field of the same name (keeping its visibility).
        """
        renames, templates = self.get_field_mapping()

        if not renames and not templates:
            return fields

        if renames:
            fields = self.rename_fields(fields, renames)

        if templates:
            fields = self.fill_template_fields(fields, templates, part)

        return fields

    def rename_fields(self, fields, renames):
        """Rename fields, see apply_field_mapping."""
        new_names = {
            name: name
            if name.lower() in KICAD_PROTECTED_FIELDS
            else renames.get(name.lower(), name)
            for name in fields
        }

        # Names which stay as they are, and therefore cannot be used as a new name
        kept = {
            name.lower() for name, new_name in new_names.items() if name == new_name
        }

        result = {}

        for name, field in fields.items():
            new_name = new_names[name]

            if new_name != name and (
                new_name.lower() in kept
                or new_name.lower() in {key.lower() for key in result}
            ):
                self.warn_once(
                    "KiCad field mapping: not renaming '%s' to '%s', a field with that name already exists",
                    name,
                    new_name,
                )
                new_name = name

            result[new_name] = field

        return result

    def fill_template_fields(self, fields, templates, part):
        """Fill fields from templates, see apply_field_mapping."""
        fields = dict(fields)
        stock = self.get_template_stock(part)
        params = self.get_parameter_values(part)

        for template, target in templates:
            if target.lower() in KICAD_TEMPLATE_PROTECTED_FIELDS:
                continue

            try:
                value = render_template(template, part, stock=stock, params=params)
            except Exception as exc:
                self.warn_once(
                    "KiCad field mapping: cannot fill '%s' from '%s': %s",
                    target,
                    template,
                    template_error(exc),
                )
                continue

            # Replace an existing field of the same name (e.g. 'description'), keeping its name and visibility
            existing = next(
                (name for name in fields if name.lower() == target.lower()), None
            )

            if existing:
                fields[existing] = {**fields[existing], "value": value}
            else:
                fields[target] = {"value": value, "visible": "False"}

        return fields

    def get_template_stock(self, part):
        """Unallocated stock for {part.stock} in templates (None if stock information is disabled)."""
        return self.get_unallocated_stock(part) if self.enable_stock_count else None

    @staticmethod
    def get_parameter_values(part):
        """Parameter values of a part for {param[<name>]} in templates.

        Uses the prefetched parameters (no extra queries), cached on the part instance.
        """
        if not hasattr(part, "_kicad_parameter_values"):
            part._kicad_parameter_values = ParameterValues({
                parameter.template.name: str(parameter.data or "")
                for parameter in part.parameters_list.all()
            })

        return part._kicad_parameter_values

    def warn_once(self, message, *args):
        """Log a warning once per serializer instance, not once per part."""
        if not hasattr(self, "_warnings"):
            self._warnings = set()

        if (message, args) not in self._warnings:
            self._warnings.add((message, args))
            logger.warning(message, *args)

    def get_exclude_from_bom(self, part):
        """Return whether or not the part should be excluded from the bom.

        If the part exclusion has been specified via parameter, return that.
        Otherwise, simply return false
        """
        # Fallback to not exclude
        value = "False"

        # Find the value parameter value associated with this part instance
        template_id = self.get_plugin_setting("KICAD_EXCLUDE_FROM_BOM_PARAMETER", None)

        value = self.get_parameter_value(part, template_id, backup_value=value)

        return value

    def get_exclude_from_board(self, part):
        """Return whether or not the part should be excluded from the netlist when passing from schematic to board.

        If the part exclusion has been specified via parameter, return that.
        Otherwise, simply return false
        """
        # Fallback to not exclude
        value = "False"

        # Find the value parameter value associated with this part instance
        template_id = self.get_plugin_setting(
            "KICAD_EXCLUDE_FROM_BOARD_PARAMETER", None
        )

        value = self.get_parameter_value(part, template_id, backup_value=value)

        return value

    def get_exclude_from_sim(self, part):
        """Return whether or not the part should be excluded from the sim.

        If the part exclusion has been specified via parameter, return that.
        Otherwise, simply return false
        """
        # Fallback to not exclude
        value = "False"

        # Find the value parameter value associated with this part instance
        template_id = self.get_plugin_setting("KICAD_EXCLUDE_FROM_SIM_PARAMETER", None)

        value = self.get_parameter_value(part, template_id, backup_value=value)

        return value

    @staticmethod
    def annotate_queryset(queryset):
        """Add extra annotations to the queryset.

        Note: We deliberately stop at these four raw annotations, and combine them
        into 'unallocated stock' in Python (see get_unallocated_stock) rather than
        with further chained `.annotate()` calls. Each of these is already a fairly
        expensive correlated subquery, and Django re-inlines the full expression of
        an earlier annotation wherever it's later referenced via F() - so a further
        `total_in_stock = F('in_stock') + F('variant_stock')` (say) does not reuse
        the already-computed `in_stock` column, it duplicates that entire subquery
        in the generated SQL. Chaining a couple more annotations like that turned
        each of these into 2-3 copies of themselves per part in the query plan.
        """
        variant_query = variant_stock_query()
        queryset = queryset.annotate(
            in_stock=annotate_total_stock(),
            allocated_to_sales_orders=annotate_sales_order_allocations(),
            allocated_to_build_orders=annotate_build_order_allocations(),
            variant_stock=annotate_variant_quantity(
                variant_query, reference="quantity"
            ),
        )

        return queryset


class KicadCategorySerializer(serializers.ModelSerializer):
    """Custom model serializer for a single KiCad category instance"""

    class Meta:
        """Metaclass defining serializer fields"""

        model = PartCategory
        fields = ["id", "name", "description"]

    id = serializers.CharField(source="pk", read_only=True)
    name = serializers.CharField(source="pathstring", read_only=True)


class FootprintMappingSerializer(serializers.ModelSerializer):
    """A footprint mapping, nested in its KiCad category"""

    class Meta:
        """Metaclass defining serializer fields"""

        model = FootprintParameterMapping
        fields = ["parameter_value", "kicad_footprint"]


class KicadDetailedCategorySerializer(serializers.ModelSerializer):
    """Custom model serializer for a single KiCad category instance

    "footprint_mappings" is optional when writing: if it is sent, it replaces all mappings
    of the category, otherwise they are left unchanged.
    """

    footprint_mappings = FootprintMappingSerializer(
        source="footprintparametermapping_set", many=True, required=False
    )

    class Meta:
        """Metaclass defining serializer fields"""

        model = SelectedCategory
        fields = [
            "pk",
            "category",
            "default_symbol",
            "default_footprint",
            "default_reference",
            "default_value_parameter_template",
            "footprint_parameter_template",
            "footprint_mappings",
        ]

    def validate_footprint_mappings(self, mappings):
        """Each parameter value can only be mapped once per category."""
        values = set()

        for mapping in mappings:
            value = mapping["parameter_value"]

            if value in values:
                raise serializers.ValidationError(
                    f"The parameter value '{value}' is mapped more than once"
                )

            values.add(value)

        return mappings

    @transaction.atomic
    def create(self, validated_data):
        """Create the category together with its footprint mappings."""
        mappings = validated_data.pop("footprintparametermapping_set", None)
        category = super().create(validated_data)
        self.set_footprint_mappings(category, mappings)
        return category

    @transaction.atomic
    def update(self, instance, validated_data):
        """Update the category, and its footprint mappings if they are provided."""
        mappings = validated_data.pop("footprintparametermapping_set", None)
        category = super().update(instance, validated_data)
        self.set_footprint_mappings(category, mappings)
        return category

    @staticmethod
    def set_footprint_mappings(category, mappings):
        """Replace the footprint mappings of the category (None = leave unchanged)."""
        if mappings is None:
            return

        FootprintParameterMapping.objects.filter(kicad_category=category).delete()

        for mapping in mappings:
            FootprintParameterMapping.objects.create(kicad_category=category, **mapping)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.method in ["POST", "PUT", "PATCH"]:
            self.Meta.depth = 0
        else:
            self.Meta.depth = 1
