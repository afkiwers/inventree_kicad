[![PyPI](https://img.shields.io/pypi/v/inventree-kicad-plugin)](https://pypi.org/project/inventree-kicad-plugin/)
[![CI](https://github.com/afkiwers/inventree-kicad-plugin/actions/workflows/style.yaml/badge.svg)](https://github.com/afkiwers/inventree-kicad-plugin/actions/workflows/style.yaml)

# InvenTree KiCad - HTTP Library Plugin

A KiCad Conform API endpoint plugin, designed for integration with [InvenTree](https://inventree.org), empowers users to seamlessly incorporate InvenTree parts into KiCad's parts library tool. Please note that this plugin exclusively offers metadata and necessitates the presence of corresponding symbol and footprint libraries within the KiCad EDA environment.

As of the current stage of development, KiCad exclusively offers read-only access to parts through the HTTP lib interface.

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

Prior to plugin installation, ensure that you've activated both **URL Integration** and **App Integration**. You can accomplish this by going to **Admin Center → Plugins** and opening the **Plugin Settings** section. Additionally, if you're operating within a Docker environment, be sure to enable **Check plugins on startup** as well.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/plugin_general_settings.png)

### Through GitHub

Go to **Admin Center → Plugins** and click the **Install Plugin** button above the plugin list. In the window which appears, enter the following information, switch on **Confirm plugin installation** and click **Install**:

- Package Name: inventree-kicad-plugin
- Source URL: <git+https://github.com/afkiwers/inventree_kicad>

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/install_plugin_via_github_url.png)

### Through PiP

The plugin can be found here: [inventree-kicad-plugin](https://pypi.org/project/inventree-kicad-plugin/).

- Package Name: inventree-kicad-plugin

Leave **Source URL** empty. Leave **Version** empty to install the latest version.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/pip_install.png)

**IMPORTANT**: Remember to restart your server and run the migrate command to implement the model changes required for this plugin. Failure to do so may result in the plugin encountering issues and not functioning correctly.

## Configure Plugin Settings

After installing the plugin, activate it: go to **Admin Center → Plugins**, look for **KiCadLibraryPlugin** in the list of plugins and select **Activate** from its `...` menu.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/plugin_settings.png)

Click on the plugin to open it and proceed with the setup.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/new_plugin.png)

The plugin is configured in two sections of this page:

- **Plugin Settings**: the options listed below.
- **Plugin Configuration** (closed by default, click to open it): [KiCad categories](#adding-categories-to-kicad), [supplier selection](#manufacturer-and-supplier-data), [stock format](#display-stock-information-in-kicad), [part name template](#part-name--symbol-link) and [field mapping](#kicad-field-mapping).

### Settings Reference

| Setting | Default | Description |
| ------- | ------- | ----------- |
| **Enable Sub-Category Parts** | on | A KiCad category also lists the parts of its sub-categories. |
| **Display Available Stock** | off | Show [stock information](#display-stock-information-in-kicad) in KiCad. |
| **Backup KiCad Symbol** | empty | Symbol used for parts which have none. |
| **Include IPN** | do not include | Send the IPN as a field (hidden or shown in the schematic), or as the value. |
| **Symbol / Footprint / Reference / Value Parameter** | not set | The part parameter which holds the [symbol, footprint, reference or value](#default-settings-for-categories). |
| **Field Visibility Parameter** | not set | Per-part list of [fields to show](#setting-default-visibility-of-footprint-parameters) in the schematic. |
| **Global Field Visibility Parameter** | `Kicad_Visible_Fields` | Comma-separated parameter names to show for all parts. |
| **BOM / Board / Simulation Exclusion Parameter** | not set | See [Excluding Parts](#excluding-parts). |
| **Use IPN Instead of Name** | off | Use the IPN as the [part name](#part-name--symbol-link). |
| **Add Manufacturer Data to KiCad Parts** | off | See [Manufacturer and Supplier Data](#manufacturer-and-supplier-data). |
| **Supplier Field Parameter** | not set | See [Manufacturer and Supplier Data](#manufacturer-and-supplier-data). |
| **Include Units in Parameters** | on | Append the unit to parameter values. |
| **Hide Inactive Parts** | on | Leave inactive parts out of the KiCad part lists. |
| **Hide Template Parts** | off | Leave template parts out of the KiCad part lists. |

## Adding Categories to KiCad

Open the plugin in InvenTree (Admin Center, **Plugins**, **KiCadLibraryPlugin**) and go to **Plugin Configuration**. The **KiCad Categories** table lists the categories which are visible in KiCad's Symbol Chooser dialog. Use **Add category** or **Edit** to set the default symbol, footprint, reference and parameters, together with the [footprint mappings](#utilizing-footprint-parameter-mapping). Nothing is changed until you press **Save**.

![KiCad Categories table in the plugin configuration](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/kicad_categories.png)

**Add category** and **Edit** open this dialog:

![Dialog to edit a KiCad category and its footprint mappings](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/kicad_category_dialog.png)

**Delete** removes a category from KiCad, together with its footprint mappings. The InvenTree part category and its parts are kept.

Changing categories requires the corresponding permissions for KiCad categories (superusers have them).

If **Plugin Configuration** or its categories don't show up, check that **URL Integration** and **App Integration** are enabled (see [Installing the Plugin](#installing-the-plugin)) and that the database migrations have run.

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
    },
    "footprint_mappings": [
      {"parameter_value": "0603", "kicad_footprint": "Capacitor_SMD:C_0603_1608Metric"}
    ]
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
    "footprint_parameter_template": null,      // optional
    "footprint_mappings": [                    // optional
        {"parameter_value": "0603", "kicad_footprint": "Resistor_SMD:R_0603_1608Metric"}
    ]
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

*Note:* If `footprint_mappings` is sent, it replaces all footprint mappings of the category (`[]` removes them). If it is left out, the mappings are not changed.

#### Delete Category
To remove a category from KiCad call

**`DELETE`** `/plugin/kicad-library-plugin/api/category/<id>/`

without any data, where `<id>` is the KiCad category id. 

*Note:* There is no undo! Be sure before calling.

### Default Settings for Categories

The plugin allows you to set default values when the child part lacks specific details regarding the KiCad symbol, footprint, or reference. This feature is particularly useful when dealing with components such as resistors or capacitors, as they often share the same symbols, reducing the need for repetitive data entry.

For each part, the first of these which is set is used:

| KiCad value | Taken from |
| ----------- | ---------- |
| Symbol | the part's **Symbol Parameter**, the category's default symbol, the **Backup KiCad Symbol** |
| Footprint | the part's footprint parameter (the category's **Footprint Parameter**, otherwise the **Footprint Parameter** setting), the category's default footprint |
| Reference | the part's **Reference Parameter**, the category's default reference (`X` if the part is in no KiCad category) |
| Value | the IPN if **Include IPN** is set to *Include as Value*, the part's **Value Parameter**, the category's **Default Value Parameter**, the part name |

**Datasheets:** to link a datasheet in KiCad, attach it to the part with the comment `datasheet`.

### Utilizing Footprint Parameter Mapping

If you have existing Footprint/Package Type parameters assigned to your components and prefer not to define a separate KiCad Footprint Parameter for them, you can leverage the Footprint Parameter Mapping functionality to establish a connection to KiCad Footprint names. Simply add the desired mappings under **Footprint Mappings** in the [category dialog](#adding-categories-to-kicad).

Additionally, you can combine this with the per-category **Footprint Parameter** to utilize a different parameter for mapping purposes.

### Setting Default Visibility of Footprint Parameters

If you want to make specific parameters always visible on a footprint, you can add a new parameter to your part parameter template to configure the default visibility.

By default, setting a parameter named `Kicad_Visible_Fields` with comma-separated names of the parameters you would like to be visible on your footprint will be set as visible. Spaces between commas and parameter names are tolerated.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/visible_parameter_field_example.png)

The parameter name used to check field visibility can be changed in settings. This parameter will not be visible from KiCad.

### Excluding Parts

To exclude single parts from the BOM, the board or the simulation, create a parameter for each, select it in the **BOM Exclusion Parameter**, **Board Exclusion Parameter** or **Simulation Exclusion Parameter** setting, and set it to `True` on the parts to be excluded. All other parts are included.

### Manufacturer and Supplier Data

With **Add Manufacturer Data to KiCad Parts** enabled, the manufacturers, MPNs, suppliers and SKUs of a part are added to its (hidden) fields, as `Manufacturer_1`, `MPN_1`, `Supplier_1_1`, `SPN_1_1` and so on.

To only include some suppliers, select them in the **Plugin Configuration** panel. Without a selection, all suppliers are included.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/supplier_selection.png)

A supplier can also get a field with a fixed name, e.g. `LCSC Part #`: create a parameter for companies, select it in the **Supplier Field Parameter** setting and set its value on the supplier. The SKUs of this supplier are then sent in that field instead of `Supplier_x` / `SPN_x`.

### KiCad Field Mapping

By default, the fields sent to KiCad use the InvenTree names: `IPN`, `Part URL`, the part parameter names (e.g. `Tolerance`), and, with manufacturer data enabled, `Manufacturer_1`, `MPN_1`, `Supplier_1_1`, `SPN_1_1`, and so on. If your libraries or BOM tools expect different names or other values, use the **KiCad Field Mapping** table in the **Plugin Configuration** panel on the plugin's settings page. Nothing changes until you add a row.

Each row has a source on the left and a KiCad field name on the right. The source is either:

- **a field name**, e.g. `IPN`: the field is **renamed** to the KiCad field name, or
- **a template**, e.g. `{part.IPN}`: the KiCad field is **filled** with the template's value. Templates can use any [part value or parameter](#formatting), e.g. `{part.keywords}` or `{param[Tolerance]}`, mixed with text, e.g. `{part.name} rev {part.revision}`.

Start typing in the left column to pick from the known field names, or type `{` to pick a part value or parameter. Below each row, the panel shows what it does, and for templates an example value. Changes are saved automatically.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/field_mapping.png)

#### Example: Renaming Fields

Say your company calls the internal part number `SKU`, links to InvenTree with a `Link` field, uses a short `Tol` field, and has a single manufacturer per part. You'd enter:

| Source | KiCad field |
| ------ | ----------- |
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

#### Example: Filling Fields from Templates

Templates add fields the plugin doesn't send by default, and can set the KiCad fields `value`, `description`, `keywords` and `datasheet`. No other setting is needed, e.g. `SKU` works without **Include IPN**:

| Source | KiCad field | Result for the part above |
| ------ | ----------- | ------------------------- |
| `{part.IPN}` | `SKU` | `R-0001` |
| `{param[Manufacturer Code]}` | `MPN` | the part's `Manufacturer Code` parameter |
| `{part.category}` | `Category` | `Electronics/Passives/Resistors` |
| `{part.keywords}` | `keywords` | the part's keywords (replaces KiCad's keywords) |
| `{part.name} rev {part.revision}` | `description` | `RES-10K-0603 rev A` (replaces KiCad's description) |

New fields are hidden in the schematic (`"visible": "False"`); when a template replaces an existing field, that field keeps its visibility. A parameter the part doesn't have is empty, so the field is still sent.

**Migrating from a database library:** if your existing schematics use a field such as `Part Number` for the internal part number, map `{part.IPN}` → `Part Number` (or rename `IPN` → `Part Number` with **Include IPN** enabled). To keep the link of placed symbols to the library as well, see [Part Name / Symbol Link](#part-name--symbol-link).

#### Rules

- Field names are matched case-insensitively (`ipn` matches `IPN`).
- Renaming: the KiCad fields `value`, `footprint`, `datasheet`, `reference`, `description`, `keywords` and the `InvenTree` part ID field can't be renamed, and can't be used as a new name. Renaming a field to a name another field already has is skipped, so no data is overwritten.
- Templates can fill any field except `footprint`, `reference` (use the **Footprint Parameter** / **Reference Parameter** settings) and `InvenTree`. A template replaces a field of the same name.
- Each source can only be renamed once, and each KiCad field name can only be used once.
- `{part.stock}` needs **Display Available Stock**, and `{part.used_in}` is slow (see [Formatting](#formatting)).
- Field visibility (`Kicad_Visible_Fields` and its global setting) keeps using the original parameter names.
- Symbols already placed in a schematic keep their old fields until they are updated from the library.

### Part Name / Symbol Link

KiCad links a placed symbol to the library through the part name sent by the plugin (`<library nickname>:<part name>`). By default this is the part name, or the IPN with **Use IPN Instead of Name** enabled.

The **Part Name Template** lets you use any other value, with the same template values as above. This is useful when migrating from a KiCad database library, whose symbols are linked by a key column:

| Part Name Template | Part name in KiCad |
| ------------------ | ------------------ |
| *(empty, default)* | the part name, or the IPN (see above) |
| `{part.IPN}` | `R-0001` |
| `{param[Legacy ID]}` | the part's `Legacy ID` parameter, e.g. the key of your old database library |
| `{part.IPN}_{part.revision}` | `R-0001_A` |

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/name_template.png)

The **Plugin Configuration** panel on the plugin's settings page has an editor for the template: typing `{` lists the available values, a preview using an example part is shown below, and **Save** stores it. The **▼** button lists them too. If the template is empty for a part (e.g. the parameter is missing), that part falls back to the default name.

**Please Note:**
- Changing the part name breaks the library link of symbols already placed in schematics, unless the new names match the old links.
- Part names should be unique, as KiCad looks parts up by name.

## Creating User Access Tokens

KiCad accesses InvenTree with an API token. Create a separate token for each user, rather than using one token for everyone.

Each user can create their own token in InvenTree:

1. Open **User Settings** (from the menu under your user name), go to **Security** and open **Access Tokens**.
2. Click the **+** button, enter a name such as `kicad` and click **Submit**.

   ![Generate Token dialog](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/generate_token.png)

3. Copy the token (`inv-...`) straight away, as it is only shown once. Keep it safe, it gives access to InvenTree as that user.

The **Access Tokens** table lists your tokens and when they expire. To stop a token from working, choose **Revoke** in its `...` menu.

![Access Tokens table in the user settings](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/user_access_tokens.png)

A token can also be requested from the API, using the user name and password:

```
curl -u <username> "https://inventree.server.url/api/user/token/?name=kicad"
```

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

Inside KiCad's project manager, navigate to `Preferences -> Manage Symbol Libraries` and click on it. Add a Global Library by pressing the folder in the bottom left corner.
![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/add_symbol_lib.png)

When choosing the `.kicad_httplib` file, KiCad will automatically detect that it is a HTTP lib file and only a Nickname needs to be set.

It's recommended to put a **#** as prefix to make sure it is at the top of the list. Otherwise one might end up scrolling a lot.

## Display Stock Information in KiCad
If activated KiCad will show stock data inside the symbol chooser. The data will be updated whenever the set category timeout expires ([`timeout_categories_seconds`](#kicad-http-library-file)). 

Enable **Display Available Stock** in the plugin settings:

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/stock_data_settings.png)

**Please Note:** Due to recent KiCad changes, the stock information is **NOW** transferred into the schematic.

The **Stock Count Display Format** defines how the stock is shown. It is edited in the **Plugin Configuration** panel (see [Format Editor](#format-editor)):

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/stock_format.png)

In this format, `{part.description}` (or `{0}`) is the part description and `{part.stock}` (or `{1}`) the stock count. An example of how this looks in KiCad:

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/stock_data.png)

### Formatting

The following part attributes are available, used as `{part.<parameter>}` (e.g. `{part.name}`):

| Parameter     | Type      | Description |
| ------------- | --------- | ----------- |
| `name`        | `str`     | The name of the part. |
| `IPN`         | `str`     | The internal part number. |
| `description` | `str`     | The part’s description (equivalent to `{0}`). |
| `revision`    | `str`     | The part’s revision. |
| `keywords`    | `str`     | The part’s keywords. |
| `units`       | `str`     | The part’s units. |
| `link`        | `str`     | The part’s external link. |
| `category`    | `str`     | The full category path, e.g. `Electronics/Passives/Resistors`. |
| `pk`          | `int`     | The part’s ID in InvenTree. |
| `stock`       | `Decimal` | The unallocated stock count for this part (equivalent to `{1}`). Only available with **Display Available Stock** enabled. |
| `used_in`     | `int`     | The number of assemblies whose BOM uses this part. |

Part parameters are available as `{param[<parameter name>]}`, e.g. `{param[Tolerance]}` (matched case-insensitively; empty if the part doesn't have the parameter).

These values work in the **Stock Count Display Format**, in [KiCad Field Mapping](#kicad-field-mapping) templates and in the [Part Name Template](#part-name--symbol-link).

**Note:** `part.used_in` is only looked up if `{part.used_in}` is part of the format. It uses the same count as InvenTree (including variants, substitutes and inherited BOMs), which requires several additional database queries for every part in a KiCad part list. Large categories can therefore load noticeably slower when it is used. Leave it out of the format if you don't need it; without it, no additional queries are made.

**Note:** `part.stock` is a number, not a string.  
When formatting this value, it’s recommended to include format specifiers to handle decimals gracefully.  

For example: `{part.stock:.0f}`. Here, (`:.0f`) formats the number as a floating point, with no padding, and zero digits trailing the decimal point. For more details, see [Python’s documentation on format strings](https://docs.python.org/3/library/string.html#formatstrings).

### Format Editor

When **Display Available Stock** is enabled, the **Plugin Configuration** panel on the plugin's settings page provides an editor for the **Stock Count Display Format**. Typing `{` lists the available placeholders (insert one with the arrow keys and `Enter`/`Tab`, or by clicking it). A preview using an example part is shown below the input, and the format is saved automatically once it is valid.

All template inputs turn red, with the reason, for a syntax error or a placeholder or parameter which doesn't exist.

### Legacy Format
Still supported: `{0}` and `{1}` which will display as:  {1} Stock information, {0} description of the part.

## Use in KiCad

Once everything has been configured properly, KiCad should be able to display all the categories and parts using the Symbol Picker.

Inside the schematic, one can either use the shortcut and press **A** or navigate to the ribbon at the top and press `Place -> Add Symbol`.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/eeschema_open_chooser.png)

The Symbol Chooser should open up and display the parts sourced from InvenTree.

![image](https://raw.githubusercontent.com/afkiwers/inventree_kicad/main/images/symbol_chooser.png)

