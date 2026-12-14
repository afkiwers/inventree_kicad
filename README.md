[![PyPI](https://img.shields.io/pypi/v/inventree-kicad-plugin)](https://pypi.org/project/inventree-kicad-plugin/)
[![CI](https://github.com/afkiwers/inventree-kicad-plugin/actions/workflows/style.yaml/badge.svg)](https://github.com/afkiwers/inventree-kicad-plugin/actions/workflows/style.yaml)

# InvenTree KiCad - HTTP Library Plugin

A KiCad Conform API endpoint plugin, designed for integration with [InvenTree](https://inventree.org), empowers users to seamlessly incorporate InvenTree parts into KiCad's parts library tool. Please note that this plugin exclusively offers metadata and necessitates the presence of corresponding symbol and footprint libraries within the KiCad EDA environment.

As of the current stage of development, KiCad exclusively offers read-only access to parts through the HTTP lib interface.

## Import a native KiCad symbol library

Sign in to InvenTree and open `/plugin/kicad-library-plugin/import/` on your server.
Administrators can also follow **Import a KiCad symbol library** in the plugin settings.
Enable App and URL integration first. The operator needs view access to parts, categories
and companies, plus the permissions to add or change the affected parts, manufacturer
parts and parameters. Set up manufacturers, categories and parameter templates in InvenTree
before importing.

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

Try [the sample library](tests/library.kicad_sym) with an existing manufacturer named
`Example Components`. Select the two derived capacitors and map Voltage to a text
parameter. The sample includes a missing base to demonstrate error reporting.
Repeated previews show unchanged values once applied. The importer makes no supplier
queries. KiCad chooser visibility still follows the plugin's category configuration.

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

