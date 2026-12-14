[![PyPI](https://img.shields.io/pypi/v/inventree-kicad-plugin)](https://pypi.org/project/inventree-kicad-plugin/)
[![CI](https://github.com/afkiwers/inventree-kicad-plugin/actions/workflows/style.yaml/badge.svg)](https://github.com/afkiwers/inventree-kicad-plugin/actions/workflows/style.yaml)

# InvenTree KiCad - HTTP Library Plugin

A KiCad Conform API endpoint plugin, designed for integration with [InvenTree](https://inventree.org), empowers users to seamlessly incorporate InvenTree parts into KiCad's parts library tool. Please note that this plugin exclusively offers metadata and necessitates the presence of corresponding symbol and footprint libraries within the KiCad EDA environment.

As of the current stage of development, KiCad exclusively offers read-only access to parts through the HTTP lib interface.

## Import a native KiCad symbol library

Open **Parts**, select a part category and click **Import KiCad Library** in the
page header. After scanning, the importer selects that category as the default if it
can contain parts. You can change it before previewing. Administrators can also use
the link in the plugin settings. The direct path is
`/plugin/kicad-library-plugin/import/`.

Enable App, URL and User Interface integration. Set up the manufacturer companies,
categories and parameter templates first. Operators need view access to the parts
and company records, and permission to create or change the affected records.
The import button is available to users with catalogue write access.
The importer follows InvenTree's browser color mode on the same origin and falls
back to the system preference. On narrow screens scroll the table horizontally.

1. **Scan library** reads a UTF-8 `.kicad_sym` file up to 16 MiB. Inherited properties
   appear on derived symbols. Nested units belong to their parent. Check any errors
   beside unreadable entries. Scanning leaves the library and inventory untouched.
2. Choose the manufacturer and MPN properties. Select a default category and override
   it on individual rows as needed. Use **Add mapping** for each property to import,
   such as Voltage or Footprint. Choose up to 100 symbols per preview. Filtering keeps
   previously checked symbols selected.
3. **Preview selection** shows current and proposed values. Match by exact existing
   manufacturer name and full MPN, including packaging suffixes. A new part uses the
   symbol name and receives a manufacturer part link. Existing part names are preserved.
   Unmapped and blank properties leave current values in place. Resolve ambiguous
   matches or duplicate rows separately.
4. **Apply** saves only the reviewed creates and updates. **Cancel** discards the
   preview. Each part is saved independently. After a failure, interruption or stale
   record warning, preview again to check which changes remain. Reviews expire after
   30 minutes and are specific to the signed-in user.

### Reuse a mapping profile

Run the plugin migrations when upgrading. Give designated managers the
**Manage shared KiCad import profiles** permission in Django. Other importers
can select and export shared profiles, adjust mappings for one run, and choose
their own default. They cannot overwrite shared profiles.

1. Scan a library, configure the identity properties, description, default category
   and parameter mappings, then open **Manage shared profiles → Save as new**.
2. Choose a unique name. **Save changes** updates the selected profile for everyone.
   **Duplicate** copies the saved configuration. Use **Save as new** to keep current
   temporary edits as a separate profile. Rename and delete also affect all users.
3. Select a profile and click **Make my default** to load it on future visits.
   **Clear my default** restores manual mapping on the next visit. A saved category
   takes precedence over the category where you launched the importer.
4. **Export JSON** downloads the saved configuration. Managers can use **Import JSON**
   to create a profile on another instance. Category paths and parameter names must
   match there. Resolve missing source properties after scanning by selecting another
   property or removing that mapping.

Profiles store settings and optional rules. Select symbols and confirm the preview for
each run. A changed or deleted profile must be reloaded before another shared edit.

### Automatically select profiles for mixed libraries

Upgrade through plugin migration 0011. Existing profiles stay available in **Manual or
single profile** mode. They do not match automatically until a manager enables rules.

1. In single-profile mode, save one profile per family with its category and parameter
   mappings. Select a saved profile and expand **Automatic matching rules**.
2. Enable matching and add up to 32 conditions. Use `Symbol name` or the exact KiCad
   property name, such as `Reference`. Comparisons ignore case and preserve spaces.
   Choose **ALL** for a conjunction or **ANY** for alternatives. Operators include
   equals, does not equal, starts with, does not start with, ends with, contains,
   does not contain, property exists and property has a value. Missing properties
   never satisfy a condition, including a negative comparison. An empty field exists
   but has no value. No regular expressions are needed.
3. Set a priority from 0 to 9999. For example, use Reference equals D at 50 for diodes
   and Reference equals D **ALL** Symbol name starts with LED at 100 for LEDs.
   A unique highest priority wins. A tie requires a manual choice.
4. Scan first, edit rules, then click **Test rules against library** to see a temporary
   report for the selected profile alongside the other profiles in the active set.
   Preview and apply are disabled during the test. **End rule test** discards the
   temporary rules. To keep them, use **Save rules for selected profile** before
   ending the test. Saving affects every set using that profile.
5. Choose **Automatic profile selection** and a **Profile set**, or use all shared
   profiles. Scan the library. The top profile selector edits a single profile.
   The profile column controls individual rows. Changing modes, sets or the active
   editor profile resets selections and overrides.

#### Sets and personal defaults

Under **Manage shared sets**, check 1–100 members and use **Save as new set**.
**Rename or update set** replaces the name and membership. Removing a set keeps its
profiles. Remove a profile from all sets before deleting it. Set edits require the
same manager permission as profile edits. Anyone with importer access can choose
**Make set my default**. A personal default set opens automatic mode on the next
visit and replaces any personal default profile. Selecting a default profile does
the reverse. Clearing a default restores manual mode.

**Export set JSON** downloads all member names, mappings, category paths, rules and
priorities. The version 1 file contains no symbols, inventory, selections, database
IDs or personal defaults. Managers can use **Import set JSON** (up to 2 MiB) and
give the new set a unique name. Pre-create referenced categories and templates.
Identical named profiles are reused. A conflicting name or invalid mapping rejects
the whole import. Exported configurations may reveal internal naming conventions.

#### Read the classification report

Click a count to filter by status, select a family, or search by name, manufacturer
or MPN. Counts describe the whole file. Expand **Why this profile?** to inspect rule
results and priorities. A match is a suggestion to review, not a purchasing approval.

| Status | What to do |
|---|---|
| Matched | Check the proposed profile and category. |
| Conflict / Unmatched | Pick a profile manually or refine the rules. |
| Override | Check the row manually. Changing profile resets its category override and uses the new mappings. Changing category alone keeps the mappings. |
| Invalid | Resolve identity, category or template problems. Missing optional source values are skipped. |
| Duplicate | Review the variants and select at most one per manufacturer and MPN. Selecting two blocks both in preview. Applying a different variant later can change existing parameters. |
| Excluded | Read the row error. Recognised net ties, Tag-Connect TC-series IDC-FP/NL programming pad footprints and malformed symbols cannot be checked. |

Symbols with explicit or inherited `in_bom no` are labelled **Outside KiCad BOM**.
The flag is informational. These components remain eligible for individual and
bulk selection. The programming pad exclusion uses the footprint, not the MPN.
A derived symbol can opt back in with `in_bom yes`.

The symbol table has a fixed header and scrolls independently. On narrow windows
use its bottom scrollbar or focus the table and press the arrow keys.

**Select visible matches** fills the current selection up to 100, skipping overrides
and duplicate groups. Filters preserve checked rows. **Clear selection** unchecks
all rows. Preview verifies database identity and permissions. Resolve errors before
applying. **Hide completed rows** hides unchanged previews and successful writes for
this scan so the next batch is easy to select. Clear the checkbox to see them again.
Rescan to verify the same records now show **Unchanged**. Scanning and rule tests
do not write inventory.

Developers can run `node tests/matching.cjs` from the repository root for rule and
mapping checks, and run the Python tests with the plugin enabled in a disposable
InvenTree Django test environment.

### Walk through the sample

Scan [the sample library](tests/library.kicad_sym) after creating a manufacturer
called `Example Components`, a capacitor category and a text parameter template
called `Rated voltage example`.

| Control | Sample choice | What it does |
|---|---|---|
| Manufacturer | Manufacturer | Reads the company name from this KiCad property. Choose Manufacturer Name instead if that is your library's spelling. |
| Manufacturer part number | MPN | Matches the complete ordering code within that manufacturer. The suffix in C100N-25V/R is significant. |
| Description | Description | Copies the selected property into the part description. Choose Keep existing to preserve current descriptions. New parts without a description use the symbol name. |
| Default category | Your capacitor category | Assigns new parts here and can move existing parts. Each row can override this choice. |
| Add mapping | Voltage → Rated voltage example | Copies the KiCad value into the chosen InvenTree parameter. Add another mapping for each additional property you want to import. |

Check **C-100n** and **C-220n** only. Both inherit the manufacturer and footprint
from **Capacitor base**. C-220n inherits its 16 V rating, while C-100n overrides
that rating with 25 V. Leave the base unchecked because it has no ordering code.
The broken example has a missing parent and cannot be selected.

If neither part exists, expect two creates. To reproduce the screenshot, start
with C-100n linked to Example Components and MPN C100N-25V/R, with the mapped
parameter set to 16 V. Preview shows its correction to 25 V and one new part.
After applying, repeat the preview to verify both are unchanged.

Open the part's **Parameters** tab to verify the voltage. To verify the ordering
code, open **Suppliers**, scroll to **Manufacturers** and read the **MPN** column.
The supplier table can be empty because this workflow makes no supplier queries.
In InvenTree 1.7.6, the Suppliers tab requires a purchasable part and visibility
of Purchasing through the Purchase Orders view role. KiCad chooser visibility
still follows the plugin's category configuration.

![Selecting two derived symbols](images/library-selection.png)

![Reviewing a voltage correction and a new capacitor](images/library-preview.png)

## Compatibility Matrix

> [!IMPORTANT]
> Due to major version differences in the InvenTree software, not all plugin versions are intercompatible.

The following table shows the compatibility between the **InvenTree KiCad Plugin** and **InvenTree** versions.

| InvenTree Version | Plugin Version | Notes |
|-------------------|--------------------------------|-------|
| `< 1.2.0`         | `< 2.0.0`                      | Older InvenTree releases require plugin versions prior to `2.0.0` |
| `>= 1.2.0`        | `>= 2.0.0`                     | InvenTree `1.2.0` and newer require plugin version `2.0.0` or later |

### Notes

- InvenTree versions **1.2.0 and newer** introduced API changes requiring `inventree_kicad` **v2.0.0+**
- If using an older InvenTree installation, ensure the plugin version remains below `2.0.0`
- Always verify compatibility before upgrading either InvenTree or the KiCad plugin


## Installing the Plugin

There are several methods available for installing this plugin. To gain a comprehensive understanding of the installation process, please refer to the [InvenTree - Installing a Plugin Guide](https://docs.inventree.org/en/latest/plugins/install/#installation-methods). Depending on your preferred approach, the following instructions will provide you with the necessary information.

Prior to plugin installation, ensure that you've activated both **URL Integration** and **App Integration**. You can accomplish this by going to Settings → Plugin Settings → Plugins. Additionally, if you're operating within a Docker environment, be sure to enable **Check plugins on startup** as well.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/plugin_general_settings.png)

### Through GitHub

Navigate to the **Plugin Settings** and click on the Install Plugin button. This will trigger a new window to appear, prompting you to enter the following information:

- Package Name: inventree-kicad-plugin
- Source URL: <git+https://github.com/afkiwers/inventree_kicad>

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/install_plugin_via_github_url.png)

### Through PiP

The plugin can be found here: [inventree-kicad-plugin](https://pypi.org/project/inventree-kicad-plugin/).

- Package Name: inventree-kicad-plugin

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/pip_install.png)

**IMPORTANT**: Remember to restart your server and run the migrate command to implement the model changes required for this plugin. Failure to do so may result in the plugin encountering issues and not functioning correctly.

## Configure Plugin Settings

After installing the plugin, head over to the Plugin Settings and activate it. Look for **KiCadLibraryPlugin** in the list of available plugins. 

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/plugin_settings.png)


Once activated, you'll see a new plugin **KiCad Library Endpoint** on the left hand side. Click on it to open the plugin and proceed with the setup process.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/new_plugin.png)


## Adding Categories to KiCad

Navigate to the admin backend (URL: https://inventree.server.url/admin/inventree_kicad/), and scroll down until you find the **INVENTREE_KICAD** section. Within this section, click on **KiCad Categories**.
If the section is not visible, ensure you've enabled the "Enable URL integration" and "Enable app integration" options in the Plugin Settings and run a database migration. If you still can't see those inventree_kicad tables, check your user; you might lack permissions to access those.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/admin_model.png)

Once opened the "KiCad Categories" model, you'll have the option to add new categories which, once added, will be visible in KiCad's Symbol Chooser dialog.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/admin_add_change_categories.png)

### Adding Categories to KiCad via REST API
Alternatively you can use the REST API to add categories to KiCad. 
The API can be accessed via the endpoint `/plugin/kicad-library-plugin/api/category/`

#### Retrieve Active Categories

##### To get a list of all active categories
**`GET`** `/plugin/kicad-library-plugin/api/category/`

Returns
```
[
  {
    "pk": 2,
    "category": {
      "id": 12,
      "name": "Tantalum",
      "pathstring": "Capacitors/Tantalum",
      ...
    },
    "default_symbol": "Device:C_Polarized",
    "default_footprint": "",
    "default_reference": "C",
    "default_value_parameter_template": {
      "id": 49,
      "name": "Value",
      ...
    },
    "footprint_parameter_template": {
      "id": 8,
      "name": "Footprint",
      ...
    }
  },
  {
    "pk": 1,
    "category": {
      "id": 6,
      "name": "Ceramic",
      "pathstring": "Capacitors/Ceramic",
      ...
    },
    "default_symbol": "Device:C",
    "default_footprint": "",
    "default_reference": "C",
    "default_value_parameter_template": {
      "id": 49,
      "name": "Value",
      ...
    },
    "footprint_parameter_template": {
      "id": 8,
      "name": "Footprint",
      ...
    }
  },
  ...
]
```

##### Get a Specific Category

**`GET`** `/plugin/kicad-library-plugin/api/category/<id>/`

where `<id>` is the primary key of the KiCad category, not the InvenTree category.

Returns (for `/plugin/kicad-library-plugin/api/category/1/`)
```
{
    "pk": 1,
    "category": {
      "id": 6,
      "name": "Ceramic",
      "pathstring": "Capacitors/Ceramic",
      ...
    },
    "default_symbol": "Device:C_Polarized",
    "default_footprint": "",
    "default_reference": "C",
    "default_value_parameter_template": {
      "id": 49,
      "name": "Value",
      ...
    },
    "footprint_parameter_template": {
      "id": 8,
      "name": "Footprint",
      ...
    }
}
```

#### Add a New Category
To add a category to KiCad call

**`POST`** `/plugin/kicad-library-plugin/api/category/`

JSON data:
```
{
    "category": <INVENTREE_CATEGORY_PK>,       // mandatory
    "default_symbol": "",                      // optional
    "default_footprint": "",                   // optional
    "default_reference": "",                   // optional
    "default_value_parameter_template": null,  // optional
    "footprint_parameter_template": null       // optional
}
```

*Note:* The parameter templates can be set either via `id`, or `name`. Set the value to a `number` or `string` respectively.

#### Update Category
To update an existing category call

**`PATCH`** `/plugin/kicad-library-plugin/api/category/<id>/`

The request data only has to contain the values you want to change, e. g.: 
```
{
    "default_symbol": "Device:C",
    "default_value_parameter_template": "Value",
    "footprint_parameter_template": 2
}
```

*Note:* The parameter templates can be set either via `id`, or `name`. Set the value to a `number` or `string` respectively.

#### Delete Category
To remove a category from KiCad call

**`DELETE`** `/plugin/kicad-library-plugin/api/category/<id>/`

without any data, where `<id>` is the KiCad category id. 

*Note:* There is no undo! Be sure before calling.

### Default Settings for Categories

The plugin allows you to set default values when the child part lacks specific details regarding the KiCad symbol, footprint, or reference. This feature is particularly useful when dealing with components such as resistors or capacitors, as they often share the same symbols, reducing the need for repetitive data entry.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/admin_add_category.png)

### Utilizing Footprint Parameter Mapping

If you have existing Footprint/Package Type parameters assigned to your components and prefer not to define a separate KiCad Footprint Parameter for them, you can leverage the Footprint Parameter Mapping functionality to establish a connection to KiCad Footprint names. Simply incorporate the desired mappings into the KiCad category:

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/admin_footprint_mappings.png)

Additionally, you can combine this with the per-category "Footprint Parameter Template" override to utilize a different parameter for mapping purposes.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/admin_footprint_parameter_override.png)

### Setting Default Visibility of Footprint Parameters

If you want to make specific parameters always visible on a footprint, you can add a new parameter to your part parameter template to configure the default visibility.

By default, setting a parameter named `Kicad_Visible_Fields` with comma-separated names of the parameters you would like to be visible on your footprint will be set as visible. Spaces between commas and parameter names are tolerated.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/visible_parameter_field_example.png)

The parameter name used to check field visibility can be changed in settings. This parameter will not be visible from KiCad.

### Rename KiCad Fields

By default, the fields sent to KiCad use the InvenTree names: `IPN`, `Part URL`, the part parameter names (e.g. `Tolerance`), and, with manufacturer data enabled, `Manufacturer_1`, `MPN_1`, `Supplier_1_1`, `SPN_1_1`, and so on. If your libraries or BOM tools expect different names, you can rename these fields in the **KiCad Field Names** table of the **Plugin Configuration** panel on the plugin's settings page. Nothing changes until you add a row.

Start typing in the left column to pick from the known field and parameter names. Changes are saved automatically.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/field_mapping.png)

#### Example

Say your company calls the internal part number `SKU`, links to InvenTree with a `Link` field, uses a short `Tol` field, and has a single manufacturer per part. You'd enter:

| InvenTree field | KiCad field |
| --------------- | ----------- |
| `IPN` | `SKU` |
| `Part URL` | `Link` |
| `Tolerance` | `Tol` |
| `Manufacturer_1` | `Manufacturer` |
| `MPN_1` | `MPN` |

With **Include IPN** and **Add Manufacturer Data to KiCad Parts** enabled, the `fields` of a part (`/plugin/kicad-library-plugin/v1/parts/<id>.json`) change like this. Values and visibility stay the same; only the names change.

Before:

```json
"fields": {
    "value": {"value": "10k"},
    "reference": {"value": "R", "visible": "True"},
    "InvenTree": {"value": "42", "visible": "False"},
    "Part URL": {"value": "https://inventree.example.com/web/part/42/", "visible": "False"},
    "IPN": {"value": "R-0001", "visible": "True"},
    "Tolerance": {"value": "1%", "visible": "False"},
    "Manufacturer_1": {"value": "Yageo", "visible": "False"},
    "MPN_1": {"value": "RC0603FR-0710KL", "visible": "False"}
}
```

After:

```json
"fields": {
    "value": {"value": "10k"},
    "reference": {"value": "R", "visible": "True"},
    "InvenTree": {"value": "42", "visible": "False"},
    "Link": {"value": "https://inventree.example.com/web/part/42/", "visible": "False"},
    "SKU": {"value": "R-0001", "visible": "True"},
    "Tol": {"value": "1%", "visible": "False"},
    "Manufacturer": {"value": "Yageo", "visible": "False"},
    "MPN": {"value": "RC0603FR-0710KL", "visible": "False"}
}
```

**Migrating from a database library:** if your existing schematics link symbols through a field such as `Part Number`, enable **Include IPN** and map `IPN` → `Part Number`. The IPN then arrives in the field your symbols already use, so updating symbols from the library keeps working.

#### Rules

- Field names are matched case-insensitively (`ipn` matches `IPN`).
- The KiCad fields `value`, `footprint`, `datasheet`, `reference`, `description`, `keywords` and the `InvenTree` part ID field can't be renamed, and can't be used as a new name.
- Each field can only be renamed once, and each new name can only be used once. Renaming a field to a name another field already has is skipped, so no data is overwritten.
- Field visibility (`Kicad_Visible_Fields` and its global setting) keeps using the original parameter names.
- Symbols already placed in a schematic keep their old field names until they are updated from the library.

## Creating User Access Tokens

Return to the administrative backend, navigate to the USER model, and access API Tokens. Select "ADD API Token" to generate a token designated for a specific user. It's crucial to highlight the importance of creating separate tokens for each user, rather than using a universal token for everyone.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/admin_tokens.png)

## KiCad HTTP Library File

Below is an example config which should help you get started reasonably quickly. The only thing needed here is to replace **<http://127.0.0.1:8000>** with your server's InvenTree URL, and replace usertokendatastring with a valid token. Save it as a file with `.kicad_httplib` extension, as specified in the [preliminary KiCad docs](https://docs.kicad.org/master/en/eeschema/eeschema_advanced.html#http-libraries). To use it, add it as a symbol library inside KiCad.

**Please Note**: The config file does not contain any part or category information. It merely tells KiCad what API to expect, what token to use and where to find it.

```json
{
    "meta": {
        "version": 1.0
    },
    "name": "KiCad HTTP Library",
    "description": "A KiCad library sourced from a REST API",
    "source": {
        "type": "REST_API",
        "api_version": "v1",
        "root_url": "http://127.0.0.1:8000/plugin/kicad-library-plugin",
        "token": "usertokendatastring",
        "timeout_parts_seconds": 60,
        "timeout_categories_seconds": 6000
    }
}
```

## Add the HTTP library to KiCad

Inside KiCad's project manager, navigate to `Preferences -> Manage Symbol Libraries` and click on it. Add a GLobal Library by pressing the folder in the bottom left corner.
![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/add_symbol_lib.png)

When choosing the `.kicad_httplib` file, KiCad will automatically detect that it is a HTTP lib file and only a Nickname needs to be set.

It's recommended to put a **#** as prefix to make sure it is at the top of the list. Otherwise one might end up scrolling a lot.

## Display Stock Information in KiCad
If activated KiCad will show stock data inside the symbol chooser. The data will be updated whenever the set category timeout expires ([`timeout_categories_seconds`](#kicad-http-library-file)). 

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/stock_data_settings.png)

**Please Note:** Due to recent KiCad changes, the stock information is **NOW** transferred into the schematic.

Users have the option to determine the presentation style of stock data through the **Stock Count Display Format** as shown above. In this setting, {0} represents the item description, while {1} represents the stock information as a numerical value. Using those placeholders, users can customize how this data is merged and showcased according to their preferences. An example of how this would look is shown below. 

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/stock_data.png)

### Formatting

The following part attributes are available, used as `{part.<parameter>}` (e.g. `{part.name}`):

| Parameter     | Type      | Description |
| ------------- | --------- | ----------- |
| `name`        | `str`     | The name of the part. |
| `IPN`         | `str`     | The internal part number. |
| `description` | `str`     | The part’s description (equivalent to `{0}`). |
| `revision`    | `str`     | The part’s revision. |
| `stock`       | `Decimal` | The unallocated stock count for this part (equivalent to `{1}`). |
| `used_in`     | `int`     | The number of assemblies whose BOM uses this part. |

**Note:** `part.used_in` is only looked up if `{part.used_in}` is part of the format. It uses the same count as InvenTree (including variants, substitutes and inherited BOMs), which requires several additional database queries for every part in a KiCad part list. Large categories can therefore load noticeably slower when it is used. Leave it out of the format if you don't need it; without it, no additional queries are made.

**Note:** `part.stock` is a number, not a string.  
When formatting this value, it’s recommended to include format specifiers to handle decimals gracefully.  

For example: `{part.stock:.0f}`. Here, (`:.0f`) formats the number as a floating point, with no padding, and zero digits trailing the decimal point. For more details, see [Python’s documentation on format strings](https://docs.python.org/3/library/string.html#formatstrings).

### Format Editor

When **Display Available Stock** is enabled, the **Plugin Configuration** panel on the plugin's settings page provides an editor for the **Stock Count Display Format**. Typing `{` lists the available placeholders (insert one with the arrow keys and `Enter`/`Tab`, or by clicking it). A preview using an example part is shown below the input, and the format is saved automatically once it is valid.

### Legacy Format
Still supported: `{0}` and `{1}` which will display as:  {1} Stock information, {0} description of the part.

## Use in KiCad

Once everything has been configured properly, KiCad should be able to display all the categories and parts using the Symbol Picker.

Inside the schematic, one can either use the shortcut and press **A** or navigate to the ribbon at the top and press `Place -> Add Symbol`.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/eeschema_open_chooser.png)

The Symbol Chooser should open up and display the parts sourced from InvenTree.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/symbol_chooser.png)

