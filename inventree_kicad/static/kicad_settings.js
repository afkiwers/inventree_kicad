/**
 * Custom settings panel for the KiCad Library plugin.
 *
 * - Supplier selection: lets the user select which suppliers are included in the KiCad
 *   manufacturer / supplier data. The selection is stored by the plugin
 *   (as plugin metadata) via the plugin's own supplier-filter API endpoint.
 *   An empty selection means that all suppliers are included.
 * - Stock count display format: editor with placeholder autocompletion and a live preview,
 *   stored via the plugin's stock-format API endpoint.
 * - Part name template: editor with placeholder autocompletion and a preview, stored via the
 *   plugin's name-template API endpoint.
 * - KiCad field mapping: table which renames fields sent to KiCad (e.g. IPN -> SKU) or fills
 *   them from templates (e.g. {part.IPN} -> SKU), stored as plugin metadata via the plugin's
 *   field-mapping API endpoint.
 * - Templates ({part.*}, {param[...]}) get autocompletion.
 */

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text ?? '';
    return div.innerHTML;
}

function isTrue(value) {
    return ['true', '1', 'yes', 'on'].includes(String(value).toLowerCase());
}

const INPUT_STYLE = `padding: 6px 10px; border-radius: 4px;
    border: 1px solid var(--mantine-color-default-border, #ccc);
    background: var(--mantine-color-body, #fff);
    color: var(--mantine-color-text, inherit);`;

// Placeholders for templates (without the braces), see templates.py
const PART_PLACEHOLDERS = [
    { text: 'part.name', description: 'Part name' },
    { text: 'part.IPN', description: 'Internal part number' },
    { text: 'part.description', description: 'Part description' },
    { text: 'part.keywords', description: 'Part keywords' },
    { text: 'part.revision', description: 'Part revision' },
    { text: 'part.units', description: 'Part units' },
    { text: 'part.link', description: 'External link' },
    { text: 'part.category', description: 'Category path' },
    { text: 'part.pk', description: 'Part ID' },
    { text: 'part.stock', description: 'Unallocated stock (needs Display Available Stock)' },
    { text: 'part.stock:.0f', description: 'Stock, no decimals (needs Display Available Stock)' },
    { text: 'part.used_in', description: 'Number of assemblies using this part (slower)' },
];

// Stock count display format: also {0} and {1}
const STOCK_PLACEHOLDERS = [
    { text: '0', description: 'Part description' },
    { text: '1', description: 'Unallocated stock' },
    ...PART_PLACEHOLDERS,
];

// Field mapping templates and the part name template
const TEMPLATE_PLACEHOLDERS = [...PART_PLACEHOLDERS];

// Set once the parameter names are known, so unknown {param[...]} names can be reported
let parameterNamesLoaded = false;

// Add {param[<name>]} for every parameter template (in place, so attached inputs see them too)
function addParameterPlaceholders(names) {
    const placeholders = (names ?? []).map((name) => ({ text: `param[${name}]`, description: 'Parameter' }));

    parameterNamesLoaded ||= Array.isArray(names);

    [STOCK_PLACEHOLDERS, TEMPLATE_PLACEHOLDERS].forEach((list) => {
        const known = new Set(list.map((p) => p.text));
        list.push(...placeholders.filter((p) => !known.has(p.text)));
    });
}

/**
 * Check a template: syntax and placeholder names by the server, parameter names here
 * (the server renders a missing parameter as empty). type 'template' disallows {0} and {1}.
 * Resolves to null if fine, otherwise to { message, fromServer }.
 */
function templateValidator(api, previewUrl, placeholders, type) {
    return async (value) => {
        if (!/[{}]/.test(value)) {
            return null;
        }

        try {
            await api.post(previewUrl, { format: value, type });
        } catch (error) {
            const message = error?.response?.data?.error;
            return message ? { message, fromServer: true } : null;
        }

        if (!parameterNamesLoaded) {
            return null;
        }

        const known = new Set(placeholders.map((p) => p.text.toLowerCase()));
        const unknown = [...value.matchAll(/(?<!\{)\{param\[([^\]{}]*)\]/g)]
            .find((match) => !known.has(`param[${match[1]}]`.toLowerCase()));

        return unknown ? { message: `No parameter named "${unknown[1]}"`, fromServer: false } : null;
    };
}

/**
 * Add placeholder autocompletion to a text input: typing "{" lists the placeholders,
 * which are inserted with the arrow keys and Enter / Tab, or by clicking them.
 *
 * The value is set through the native setter and an "input" event is dispatched.
 *
 * With a validate function (see templateValidator), the input is shown in red if the template
 * is wrong, and the reason is written to messageElement (created below the input if not given).
 */
function attachPlaceholderAutocomplete(input, placeholders, { validate, messageElement, onError } = {}) {
    const valueSetter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;

    let menu = null;
    let matches = [];
    let activeIndex = 0;
    let checkTimer = null;
    let checkSeq = 0;

    function showError(error) {
        input.style.borderColor = error ? 'var(--mantine-color-red-filled, #e03131)' : '';
        input.style.backgroundColor = error ? 'rgba(224, 49, 49, 0.12)' : '';
        input.setAttribute('aria-invalid', error ? 'true' : 'false');

        if (!messageElement && error) {
            messageElement = document.createElement('div');
            messageElement.style.cssText = `font-size: 0.85em; margin-top: 4px;
                color: var(--mantine-color-red-text, #e03131);`;
            // Below Mantine's input wrapper, so the input layout is not changed
            (input.closest('.mantine-Input-wrapper') ?? input).insertAdjacentElement('afterend', messageElement);
        }

        if (messageElement) {
            messageElement.textContent = error?.message ?? '';
        }

        onError?.(error);
    }

    async function check() {
        const value = input.value;
        const seq = ++checkSeq;
        const token = currentToken();

        // Still typing a placeholder: no error while there are suggestions for it
        if (menu) {
            showError(null);
            return;
        }

        if (token && input === document.activeElement && value[token.end] !== '}') {
            const known = placeholders.some((p) => p.text === token.token);

            if (!known) {
                showError({ message: `No placeholder matches {${token.token}` });
                return;
            }
        }

        const error = await validate(value);

        if (seq === checkSeq && value === input.value) {
            showError(error);
        }
    }

    function scheduleCheck() {
        if (validate) {
            clearTimeout(checkTimer);
            checkTimer = setTimeout(check, 250);
        }
    }

    // Return the placeholder being typed at the caret, i.e. the text after an unclosed "{"
    function currentToken() {
        if (input.selectionStart !== input.selectionEnd) {
            return null;
        }

        const caret = input.selectionStart ?? input.value.length;
        const before = input.value.slice(0, caret);
        const open = before.lastIndexOf('{');

        // No brace, or an escaped brace ("{{")
        if (open < 0 || before[open - 1] === '{') {
            return null;
        }

        const token = before.slice(open + 1);

        if (/[{}]/.test(token)) {
            return null;
        }

        return { start: open + 1, end: caret, token };
    }

    // Below the input, or above it if there is more room there, limited to the visible window
    function positionMenu(event) {
        if (!menu || (event && menu.contains(event.target))) {
            return;
        }

        const rect = input.getBoundingClientRect();
        const below = window.innerHeight - rect.bottom - 10;
        const above = rect.top - 10;

        menu.style.maxHeight = '240px';
        const openUp = below < menu.offsetHeight && above > below;

        menu.style.maxHeight = `${Math.max(0, Math.min(240, openUp ? above : below))}px`;
        menu.style.left = `${rect.left}px`;
        menu.style.width = `${rect.width}px`;
        menu.style.top = openUp ? '' : `${rect.bottom + 2}px`;
        menu.style.bottom = openUp ? `${window.innerHeight - rect.top + 2}px` : '';
    }

    function closeMenu() {
        // Capture: also catches scrolling of the drawer or dialog around the input
        window.removeEventListener('scroll', positionMenu, true);
        window.removeEventListener('resize', positionMenu);
        menu?.remove();
        menu = null;
        matches = [];
    }

    function renderMenu() {
        if (!menu) {
            // Attached to the body with a fixed position, so it is not clipped by dialogs
            menu = document.createElement('div');
            menu.style.cssText = `position: fixed; z-index: 10000; max-height: 240px; overflow-y: auto;
                border-radius: 4px; border: 1px solid var(--mantine-color-default-border, #ccc);
                background: var(--mantine-color-body, #fff); color: var(--mantine-color-text, inherit);
                box-shadow: 0 4px 12px rgba(0,0,0,.15); font-size: 14px;`;

            // mousedown (not click), so the input keeps the focus and the caret position
            menu.addEventListener('mousedown', (event) => {
                event.preventDefault();
                const index = parseInt(event.target.closest('[data-index]')?.dataset?.index, 10);
                if (!Number.isNaN(index)) {
                    accept(matches[index]);
                }
            });

            document.body.appendChild(menu);
            window.addEventListener('scroll', positionMenu, true);
            window.addEventListener('resize', positionMenu);
        }

        menu.innerHTML = matches
            .map(
                (p, i) => `<div data-index="${i}" style="display: flex; justify-content: space-between; gap: 12px;
                    padding: 4px 10px; cursor: pointer;
                    ${i === activeIndex ? 'background: var(--mantine-primary-color-light, #e7f5ff);' : ''}">
                    <span style="font-family: monospace;">{${escapeHtml(p.text)}}</span>
                    <span style="font-size: 0.85em; opacity: 0.75;">${escapeHtml(p.description)}</span>
                </div>`
            )
            .join('');

        positionMenu();
        menu.querySelector(`[data-index="${activeIndex}"]`)?.scrollIntoView({ block: 'nearest' });
    }

    function updateMenu() {
        const token = currentToken();

        if (!token) {
            closeMenu();
            return;
        }

        const query = token.token.toLowerCase();
        const closed = input.value[token.end] === '}';

        // Placeholders starting with the typed text first, then those containing it
        const startsWith = placeholders.filter((p) => p.text.toLowerCase().startsWith(query));
        const contains = placeholders.filter(
            (p) => !startsWith.includes(p)
                && (p.text.toLowerCase().includes(query) || p.description.toLowerCase().includes(query))
        );
        const found = [...startsWith, ...contains];

        // Nothing to suggest, or the placeholder is already complete
        if (found.length === 0 || (closed && found.some((p) => p.text === token.token))) {
            closeMenu();
            return;
        }

        matches = found;
        activeIndex = Math.min(activeIndex, matches.length - 1);
        clearTimeout(checkTimer);
        checkSeq++;
        showError(null);
        renderMenu();
    }

    function accept(placeholder) {
        const token = currentToken();
        const value = input.value;
        let text;
        let caret;

        if (token) {
            const closing = value[token.end] === '}' ? '' : '}';
            text = value.slice(0, token.start) + placeholder.text + closing + value.slice(token.end);
            caret = token.start + placeholder.text.length + 1;
        } else {
            // Picked from the full list: insert the placeholder at the caret
            const start = input.selectionStart ?? value.length;
            const end = input.selectionEnd ?? start;
            text = `${value.slice(0, start)}{${placeholder.text}}${value.slice(end)}`;
            caret = start + placeholder.text.length + 2;
        }

        closeMenu();

        valueSetter.call(input, text);
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.setSelectionRange(caret, caret);
    }

    input.setAttribute('autocomplete', 'off');

    input.addEventListener('input', () => {
        activeIndex = 0;
        updateMenu();
        scheduleCheck();
    });

    input.addEventListener('keydown', (event) => {
        if (matches.length === 0) {
            return;
        }

        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            const step = event.key === 'ArrowDown' ? 1 : -1;
            activeIndex = (activeIndex + step + matches.length) % matches.length;
            renderMenu();
        } else if (event.key === 'Enter' || event.key === 'Tab') {
            // Also keeps Enter from submitting the setting dialog
            accept(matches[activeIndex]);
        } else if (event.key === 'Escape') {
            // Close only the suggestions, not the setting dialog
            closeMenu();
            scheduleCheck();
        } else {
            return;
        }

        event.preventDefault();
        event.stopPropagation();
    });

    // Caret moved without changing the text
    input.addEventListener('keyup', (event) => {
        if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
            updateMenu();
            scheduleCheck();
        }
    });
    input.addEventListener('click', () => {
        updateMenu();
        scheduleCheck();
    });
    input.addEventListener('blur', () => {
        closeMenu();
        scheduleCheck();
    });

    // A value which is already there
    scheduleCheck();

    return {
        // Open the list of all placeholders, or close it, e.g. for a dropdown button
        toggle() {
            if (menu) {
                closeMenu();
                scheduleCheck();
                return;
            }

            input.focus();
            matches = [...placeholders];
            activeIndex = 0;
            showError(null);
            renderMenu();
        },
    };
}


/**
 * Editor for the part name template. Saved with a button rather than automatically, as
 * changing the part name breaks the library link of symbols already placed in schematics.
 */
function renderNameTemplateEditor(section, api, context) {
    const templateUrl = context.name_template_url
        ?? '/plugin/kicad-library-plugin/api/name-template/';
    const previewUrl = context.stock_format_preview_url
        ?? '/plugin/kicad-library-plugin/api/stock-format-preview/';

    section.innerHTML = `
    <div style="display: flex; flex-direction: column; gap: 8px;">
        <div>
            <strong>Part Name Template</strong>
            <div style="font-size: 0.85em; opacity: 0.75;">
                The part name sent to KiCad, which links placed symbols to the library.
                Type <code>{</code> to insert a placeholder. Leave empty to use the part name (or IPN).
                Changing it breaks the library link of already placed symbols; names should be unique.
            </div>
        </div>
        <div style="display: flex; gap: 8px; align-items: center;">
            <div style="position: relative; flex: 1; min-width: 0; display: flex;">
                <input data-role="name-template" type="text" spellcheck="false" autocomplete="off" disabled
                    placeholder="e.g. {part.IPN}"
                    style="flex: 1; min-width: 0; font-family: monospace; ${INPUT_STYLE} padding-right: 32px;" />
                <button data-role="dropdown" type="button" title="Show placeholders" disabled
                    style="position: absolute; right: 2px; top: 0; bottom: 0; width: 28px; cursor: pointer;
                           border: none; background: none; font-size: 10px;
                           color: var(--mantine-color-text, inherit);">&#9660;</button>
            </div>
            <button data-role="save" type="button" disabled
                style="padding: 6px 10px; border-radius: 4px; cursor: pointer;
                       border: 1px solid var(--mantine-color-default-border, #ccc);
                       background: var(--mantine-color-default, #fff);
                       color: var(--mantine-color-text, inherit);">Save</button>
        </div>
        <div data-role="name-error"
            style="font-size: 0.85em; color: var(--mantine-color-red-text, #e03131);"></div>
        <div style="font-size: 0.85em;">
            <span style="opacity: 0.75;">Preview (example part):</span>
            <span data-role="name-preview" style="font-family: monospace;"></span>
        </div>
        <div data-role="name-status" style="font-size: 0.85em; opacity: 0.75;">Loading...</div>
    </div>
    `;

    const input = section.querySelector('[data-role="name-template"]');
    const saveButton = section.querySelector('[data-role="save"]');
    const dropdownButton = section.querySelector('[data-role="dropdown"]');
    const errorDiv = section.querySelector('[data-role="name-error"]');
    const previewSpan = section.querySelector('[data-role="name-preview"]');
    const statusDiv = section.querySelector('[data-role="name-status"]');

    let savedValue = '';
    let valid = false;
    let previewTimer = null;
    let previewSeq = 0;

    function update() {
        const changed = input.value !== savedValue;
        saveButton.disabled = !changed || !valid;
        saveButton.style.opacity = saveButton.disabled ? '0.5' : '';
        statusDiv.textContent = changed ? 'Not saved' : '';
    }

    function updatePreview() {
        const value = input.value;
        const seq = ++previewSeq;

        api.post(previewUrl, { format: value, type: 'template' })
            .then((response) => {
                if (seq !== previewSeq) {
                    return;
                }

                valid = true;
                previewSpan.style.color = '';
                previewSpan.textContent = response.data?.preview
                    || '(empty - the part name or IPN is used)';
                update();
            })
            .catch((error) => {
                if (seq !== previewSeq) {
                    return;
                }

                valid = false;
                previewSpan.style.color = 'var(--mantine-color-red-text, #e03131)';
                previewSpan.textContent = error?.response?.data?.error ?? error?.message ?? String(error);
                update();
            });
    }

    function save() {
        if (saveButton.disabled) {
            return;
        }

        const value = input.value;
        saveButton.disabled = true;
        statusDiv.textContent = 'Saving...';

        api.put(templateUrl, { template: value })
            .then(() => {
                savedValue = value;
                update();
                statusDiv.textContent = 'Saved';
            })
            .catch((error) => {
                update();
                const message = error?.response?.data?.error ?? error?.message ?? error;
                statusDiv.textContent = `Error saving template: ${message}`;
            });
    }

    function load(value) {
        savedValue = value;
        input.value = value;
        updatePreview();
    }

    input.addEventListener('input', () => {
        // Not valid until the server has checked the new value
        valid = false;
        update();
        clearTimeout(previewTimer);
        previewTimer = setTimeout(updatePreview, 300);
    });

    saveButton.addEventListener('click', save);

    api.get(templateUrl)
        .then((response) => {
            load(response.data?.template ?? '');
            input.disabled = false;
            statusDiv.textContent = '';

            // Attached once the value is there, so it is checked right away
            const autocomplete = attachPlaceholderAutocomplete(input, TEMPLATE_PLACEHOLDERS, {
                validate: templateValidator(api, previewUrl, TEMPLATE_PLACEHOLDERS, 'template'),
                messageElement: errorDiv,
                // Server errors are already shown in place of the preview
                onError: (error) => {
                    if (error?.fromServer) {
                        errorDiv.textContent = '';
                    }
                },
            });

            dropdownButton.disabled = false;
            // Keep the focus and the caret position in the input
            dropdownButton.addEventListener('mousedown', (event) => event.preventDefault());
            dropdownButton.addEventListener('click', () => autocomplete.toggle());

            // Added after the autocompletion, which uses Enter to insert a suggestion
            input.addEventListener('keydown', (event) => {
                if (event.key === 'Enter' && !event.defaultPrevented) {
                    save();
                }
            });
        })
        .catch((error) => {
            statusDiv.textContent = `Error loading template: ${error?.message ?? error}`;
        });
}

export function renderPluginSettings(target, data) {
    const api = data.api;
    const context = data.context ?? {};
    const filterUrl = context.supplier_filter_url ?? '/plugin/kicad-library-plugin/api/supplier-filter/';
    const enableSettingUrl = context.enable_setting_url
        ?? '/api/plugins/kicad-library-plugin/settings/KICAD_ENABLE_MANUFACTURER_DATA/';

    target.innerHTML = `
    <div style="display: flex; flex-direction: column; gap: 24px;">
        <div data-role="supplier-section"></div>
        <div data-role="stock-section"></div>
        <div data-role="name-section"></div>
        <div data-role="field-mapping-section"></div>
    </div>
    `;

    const stockEditor = renderStockFormatEditor(target.querySelector('[data-role="stock-section"]'), api, context);
    renderNameTemplateEditor(target.querySelector('[data-role="name-section"]'), api, context);
    renderFieldMappingEditor(target.querySelector('[data-role="field-mapping-section"]'), api, context);

    const supplierSection = target.querySelector('[data-role="supplier-section"]');

    let suppliers = [];
    let selected = new Set();
    let saveTimer = null;

    supplierSection.innerHTML = `
    <div data-role="disabled-note" style="display: none; font-size: 0.9em; opacity: 0.75;">
        Enable "Add Manufacturer Data to KiCad Parts" in the plugin settings to select the suppliers
        whose data is added to KiCad parts.
    </div>
    <div data-role="content" style="display: none; flex-direction: column; gap: 8px;">
        <div>
            <strong>Manufacturer Data Suppliers</strong>
            <div style="font-size: 0.85em; opacity: 0.75;">
                Only data from the selected suppliers is added to KiCad parts
                (requires "Add Manufacturer Data to KiCad Parts").
                If no supplier is selected, all suppliers are included.
            </div>
        </div>
        <div data-role="selected" style="display: flex; flex-wrap: wrap; gap: 4px;"></div>
        <div style="display: flex; gap: 8px; align-items: center;">
            <input data-role="search" type="search" placeholder="Filter suppliers..."
                style="flex: 1; ${INPUT_STYLE}" />
            <button data-role="clear" type="button"
                style="padding: 6px 10px; border-radius: 4px; cursor: pointer;
                       border: 1px solid var(--mantine-color-default-border, #ccc);
                       background: var(--mantine-color-default, #fff);
                       color: var(--mantine-color-text, inherit);">Clear selection</button>
        </div>
        <div data-role="list"
            style="max-height: 300px; overflow-y: auto; padding: 4px 8px; border-radius: 4px;
                   border: 1px solid var(--mantine-color-default-border, #ccc);"></div>
        <div data-role="status" style="font-size: 0.85em; opacity: 0.75;">Loading suppliers...</div>
    </div>
    `;

    const searchInput = supplierSection.querySelector('[data-role="search"]');
    const listDiv = supplierSection.querySelector('[data-role="list"]');
    const selectedDiv = supplierSection.querySelector('[data-role="selected"]');
    const statusDiv = supplierSection.querySelector('[data-role="status"]');
    const clearButton = supplierSection.querySelector('[data-role="clear"]');
    const contentDiv = supplierSection.querySelector('[data-role="content"]');
    const disabledNote = supplierSection.querySelector('[data-role="disabled-note"]');

    function setEnabled(value) {
        const enabled = isTrue(value);
        contentDiv.style.display = enabled ? 'flex' : 'none';
        disabledNote.style.display = enabled ? 'none' : 'block';
        return enabled;
    }

    // Small notification, styled like the InvenTree (Mantine) notifications.
    // Plugins have no access to the InvenTree notification system, so we render our own.
    function showNotification(title, message) {
        const toast = document.createElement('div');
        toast.style.cssText = `
            position: fixed; right: 16px; bottom: 120px; z-index: 10000;
            width: 440px; max-width: calc(100vw - 32px); box-sizing: border-box;
            display: flex; gap: 12px; align-items: flex-start;
            padding: 10px 12px 10px 18px; border-radius: 4px;
            background: var(--mantine-color-body, #fff);
            color: var(--mantine-color-text, inherit);
            box-shadow: 0 1px 3px rgba(0,0,0,.05), 0 10px 15px -5px rgba(0,0,0,.1), 0 7px 7px -5px rgba(0,0,0,.04);
            border-left: 6px solid var(--mantine-color-blue-filled, #228be6);
            font-family: var(--mantine-font-family, inherit);`;
        toast.innerHTML = `
            <div style="flex: 1;">
                <div style="font-weight: 500; font-size: 0.9em; margin-bottom: 2px;">${escapeHtml(title)}</div>
                <div style="font-size: 0.85em; color: var(--mantine-color-dimmed, #868e96);">${escapeHtml(message)}</div>
            </div>
            <button type="button" title="Close"
                style="border: none; background: none; cursor: pointer; font-size: 18px; line-height: 1;
                       color: var(--mantine-color-dimmed, #868e96);">&times;</button>`;

        const close = () => toast.remove();
        toast.querySelector('button').addEventListener('click', close);
        document.body.appendChild(toast);
        setTimeout(close, 8000);
    }

    // The settings list and this panel are separate components, so there is no change event.
    // Instead, watch the shared API client for the requests which save the relevant settings
    // in the settings list, and update the panel immediately.
    const interceptor = api.interceptors.response.use((response) => {
        if (!document.body.contains(target)) {
            // Panel has been closed - remove the interceptor
            api.interceptors.response.eject(interceptor);
        } else if (['patch', 'put'].includes(response?.config?.method)) {
            const url = String(response?.config?.url ?? '');

            if (url.endsWith(enableSettingUrl) && setEnabled(response.data?.value)) {
                showNotification(
                    'Supplier selection available',
                    'You can now select specific suppliers in "Plugin Configuration" further down. '
                    + 'If no supplier is selected, data from all suppliers is added to KiCad parts.'
                );
            }

            if (stockEditor.handleSettingSaved(url, response.data?.value)) {
                showNotification(
                    'Stock format editor available',
                    'You can now edit the stock count display format, with autocompletion and preview, '
                    + 'in "Plugin Configuration" further down.'
                );
            }
        }
        return response;
    });

    function setStatus(text) {
        statusDiv.textContent = text;
    }

    function supplierName(id) {
        return suppliers.find((s) => s.pk === id)?.name ?? `#${id}`;
    }

    function renderSelected() {
        if (selected.size === 0) {
            selectedDiv.innerHTML = '<em style="opacity: 0.75;">No filter - all suppliers are included</em>';
            return;
        }

        selectedDiv.innerHTML = [...selected]
            .map((id) => ({ id, name: supplierName(id) }))
            .sort((a, b) => a.name.localeCompare(b.name))
            .map(
                (s) => `<span style="display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px;
                    border-radius: 12px; font-size: 0.85em;
                    background: var(--mantine-primary-color-light, #e7f5ff);
                    color: var(--mantine-primary-color-light-color, inherit);">
                    ${escapeHtml(s.name)}
                    <a href="#" data-remove="${s.id}" title="Remove"
                       style="text-decoration: none; color: inherit; font-weight: bold;">&times;</a>
                </span>`
            )
            .join('');
    }

    function renderList() {
        const filter = searchInput.value.trim().toLowerCase();
        const matches = suppliers.filter((s) => !filter || s.name.toLowerCase().includes(filter));

        if (matches.length === 0) {
            listDiv.innerHTML = '<em style="opacity: 0.75;">No matching suppliers</em>';
            return;
        }

        listDiv.innerHTML = matches
            .map(
                (s) => `<label style="display: flex; align-items: center; gap: 8px; padding: 2px 0; cursor: pointer;">
                    <input type="checkbox" data-id="${s.pk}" ${selected.has(s.pk) ? 'checked' : ''} />
                    ${escapeHtml(s.name)}
                </label>`
            )
            .join('');
    }

    function save() {
        clearTimeout(saveTimer);
        saveTimer = setTimeout(() => {
            setStatus('Saving...');
            api.put(filterUrl, { suppliers: [...selected] })
                .then(() => setStatus(`Saved - ${selected.size || 'all'} supplier(s) included`))
                .catch((error) => setStatus(`Error saving selection: ${error?.message ?? error}`));
        }, 400);
    }

    function toggle(id, checked) {
        if (checked) {
            selected.add(id);
        } else {
            selected.delete(id);
        }
        renderSelected();
        save();
    }

    searchInput.addEventListener('input', renderList);

    listDiv.addEventListener('change', (event) => {
        const id = parseInt(event.target?.dataset?.id, 10);
        if (!Number.isNaN(id)) {
            toggle(id, event.target.checked);
        }
    });

    selectedDiv.addEventListener('click', (event) => {
        const id = parseInt(event.target?.dataset?.remove, 10);
        if (!Number.isNaN(id)) {
            event.preventDefault();
            toggle(id, false);
            renderList();
        }
    });

    clearButton.addEventListener('click', () => {
        selected = new Set();
        renderSelected();
        renderList();
        save();
    });

    api.get(enableSettingUrl)
        .then((response) => setEnabled(response.data?.value))
        .catch(() => setEnabled(true));

    Promise.all([
        api.get('/api/company/', { params: { is_supplier: true, ordering: 'name' } }),
        api.get(filterUrl)
    ])
        .then(([companyResponse, filterResponse]) => {
            const results = companyResponse.data?.results ?? companyResponse.data ?? [];
            suppliers = results.map((c) => ({ pk: c.pk, name: c.name }));
            selected = new Set(filterResponse.data?.suppliers ?? []);

            renderSelected();
            renderList();
            setStatus(`${suppliers.length} suppliers available`);
        })
        .catch((error) => setStatus(`Error loading suppliers: ${error?.message ?? error}`));
}

/**
 * Editor for the stock count display format, with placeholder autocompletion
 * (triggered by typing "{") and a live preview rendered by the server.
 *
 * Returns { handleSettingSaved(url, value) }, which keeps the editor in sync with
 * changes made in the regular settings list. It returns true if the editor just became available.
 */
function renderStockFormatEditor(section, api, context) {
    const enableUrl = context.stock_enable_setting_url
        ?? '/api/plugins/kicad-library-plugin/settings/KICAD_ENABLE_STOCK_COUNT/';
    const formatUrl = context.stock_format_url
        ?? '/plugin/kicad-library-plugin/api/stock-format/';
    const previewUrl = context.stock_format_preview_url
        ?? '/plugin/kicad-library-plugin/api/stock-format-preview/';

    section.innerHTML = `
    <div data-role="disabled-note" style="display: none; font-size: 0.9em; opacity: 0.75;">
        Enable "Display Available Stock" in the plugin settings to edit the stock count display format
        with autocompletion and preview.
    </div>
    <div data-role="content" style="display: none; flex-direction: column; gap: 8px;">
        <div>
            <strong>Stock Count Display Format</strong>
            <div style="font-size: 0.85em; opacity: 0.75;">
                Shown as the part description in the KiCad symbol chooser.
                Type <code>{</code> to insert a placeholder. Changes are saved automatically once the format is valid.
            </div>
        </div>
        <div style="position: relative;">
            <input data-role="format" type="text" spellcheck="false" autocomplete="off"
                style="width: 100%; box-sizing: border-box; font-family: monospace; ${INPUT_STYLE}" />
        </div>
        <div data-role="format-error"
            style="font-size: 0.85em; color: var(--mantine-color-red-text, #e03131);"></div>
        <div style="font-size: 0.85em;">
            <span style="opacity: 0.75;">Preview (example part):</span>
            <span data-role="preview" style="font-family: monospace;"></span>
        </div>
        <div data-role="status" style="font-size: 0.85em; opacity: 0.75;"></div>
    </div>
    `;

    const input = section.querySelector('[data-role="format"]');
    const previewSpan = section.querySelector('[data-role="preview"]');
    const statusDiv = section.querySelector('[data-role="status"]');
    const contentDiv = section.querySelector('[data-role="content"]');
    const disabledNote = section.querySelector('[data-role="disabled-note"]');

    let enabled = false;
    let savedValue = null;
    let previewTimer = null;
    let previewSeq = 0;

    function setEnabled(value) {
        enabled = isTrue(value);
        contentDiv.style.display = enabled ? 'flex' : 'none';
        disabledNote.style.display = enabled ? 'none' : 'block';
        return enabled;
    }

    function setStatus(text) {
        statusDiv.textContent = text;
    }

    const formatError = section.querySelector('[data-role="format-error"]');
    const validate = templateValidator(api, previewUrl, STOCK_PLACEHOLDERS);

    attachPlaceholderAutocomplete(input, STOCK_PLACEHOLDERS, {
        validate,
        messageElement: formatError,
        // Server errors are already shown in place of the preview
        onError: (error) => {
            if (error?.fromServer) {
                formatError.textContent = '';
            }
        },
    });
    input.addEventListener('input', schedulePreview);

    // --- Preview and saving ---

    function schedulePreview() {
        clearTimeout(previewTimer);
        previewTimer = setTimeout(updatePreview, 300);
    }

    function updatePreview() {
        const value = input.value;
        const seq = ++previewSeq;

        api.post(previewUrl, { format: value })
            .then((response) => {
                if (seq !== previewSeq) {
                    return;
                }

                previewSpan.style.color = '';
                previewSpan.textContent = response.data?.preview || '(empty)';
                save(value);
            })
            .catch((error) => {
                if (seq !== previewSeq) {
                    return;
                }

                previewSpan.style.color = 'var(--mantine-color-red-text, #e03131)';
                previewSpan.textContent = error?.response?.data?.error ?? error?.message ?? String(error);
                setStatus(value === savedValue ? '' : 'Not saved - the format is invalid');
            });
    }

    function save(value) {
        if (value === savedValue) {
            setStatus('');
            return;
        }

        setStatus('Saving...');
        api.put(formatUrl, { format: value })
            .then(() => {
                savedValue = value;
                setStatus('Saved');
            })
            .catch((error) => setStatus(`Error saving format: ${error?.message ?? error}`));
    }

    function loadFormat() {
        return api.get(formatUrl).then((response) => {
            input.value = response.data?.format ?? '';
            savedValue = input.value;
            updatePreview();
        });
    }

    api.get(enableUrl)
        .then((response) => {
            if (setEnabled(response.data?.value)) {
                loadFormat();
            }
        })
        .catch(() => setStatus('Error loading the stock count settings'));

    return {
        handleSettingSaved(url, value) {
            if (url.endsWith(enableUrl)) {
                const wasEnabled = enabled;

                if (setEnabled(value) && !wasEnabled) {
                    loadFormat();
                    return true;
                }
            }

            return false;
        },
    };
}

/**
 * Field mapping table (issue #169). Each row either
 * - renames a field sent to KiCad (e.g. IPN -> SKU), or
 * - fills a KiCad field from a template (e.g. {part.IPN} -> SKU), if the source contains "{".
 * Without any rows, the fields are sent unchanged.
 */
function renderFieldMappingEditor(section, api, context) {
    const mappingUrl = context.field_mapping_url ?? '/plugin/kicad-library-plugin/api/field-mapping/';
    const datalistId = `kicad-field-names-${Math.random().toString(36).slice(2)}`;

    const BUTTON_STYLE = `padding: 4px 10px; border-radius: 4px; cursor: pointer;
        border: 1px solid var(--mantine-color-default-border, #ccc);
        background: var(--mantine-color-default, #fff);
        color: var(--mantine-color-text, inherit);`;

    section.innerHTML = `
    <div style="display: flex; flex-direction: column; gap: 8px;">
        <div>
            <strong>KiCad Field Mapping</strong>
            <div style="font-size: 0.85em; opacity: 0.75;">
                Rename a field sent to KiCad (<code>IPN</code> &rarr; <code>SKU</code>), or fill a KiCad field
                from a template (<code>{part.IPN}</code> &rarr; <code>SKU</code>, <code>{param[Tolerance]}</code> &rarr;
                <code>Tol</code>). Type <code>{</code> for the available values. Without any rows, nothing changes.
                Changes are saved automatically.
            </div>
        </div>
        <datalist id="${datalistId}"></datalist>
        <div data-role="rows" style="display: flex; flex-direction: column; gap: 6px;"></div>
        <div>
            <button data-role="add" type="button" style="${BUTTON_STYLE}">Add row</button>
        </div>
        <div data-role="status" style="font-size: 0.85em; opacity: 0.75;">Loading field mapping...</div>
    </div>
    `;

    const previewUrl = context.stock_format_preview_url
        ?? '/plugin/kicad-library-plugin/api/stock-format-preview/';
    const datalist = section.querySelector('datalist');
    const rowsDiv = section.querySelector('[data-role="rows"]');
    const statusDiv = section.querySelector('[data-role="status"]');
    const addButton = section.querySelector('[data-role="add"]');

    // Each row: { from, to, preview }, preview = example value of a saved template row
    let rows = [];
    let saveTimer = null;
    let saveSeq = 0;

    function setStatus(text) {
        statusDiv.textContent = text;
    }

    function isTemplate(source) {
        return source.includes('{');
    }

    // What a row does, shown below its inputs
    function rowHint(row) {
        const from = row.from.trim();
        const to = row.to.trim();

        if (!from || !to) {
            return '';
        }

        if (!isTemplate(from)) {
            return `Renames the field "${from}" to "${to}"`;
        }

        if (row.preview === undefined) {
            return `Fills "${to}" from the template`;
        }

        return `Fills "${to}" - example: ${row.preview === '' ? '(empty)' : row.preview}`;
    }

    function updateHints() {
        rowsDiv.querySelectorAll('[data-row]').forEach((rowDiv) => {
            const row = rows[parseInt(rowDiv.dataset.row, 10)];
            rowDiv.querySelector('[data-role="hint"]').textContent = row ? rowHint(row) : '';
        });
    }

    function renderRows() {
        if (rows.length === 0) {
            rowsDiv.innerHTML = '<em style="font-size: 0.9em; opacity: 0.75;">No fields mapped</em>';
            return;
        }

        rowsDiv.innerHTML = rows
            .map(
                (row, i) => `<div data-row="${i}" style="display: flex; flex-direction: column; gap: 2px;">
                    <div style="display: flex; gap: 8px; align-items: center;">
                        <input data-field="from" type="text" list="${datalistId}" autocomplete="off" spellcheck="false"
                            placeholder="Field (e.g. IPN) or template (e.g. {part.IPN})" value="${escapeHtml(row.from)}"
                            style="flex: 1; min-width: 0; font-family: monospace; ${INPUT_STYLE}" />
                        <span style="opacity: 0.75;">&rarr;</span>
                        <input data-field="to" type="text" autocomplete="off"
                            placeholder="KiCad field (e.g. SKU)" value="${escapeHtml(row.to)}"
                            style="flex: 1; min-width: 0; ${INPUT_STYLE}" />
                        <button data-remove="${i}" type="button" title="Remove" style="${BUTTON_STYLE}">&times;</button>
                    </div>
                    <div data-role="hint" style="font-size: 0.85em; opacity: 0.75;"></div>
                    <div data-role="check" style="font-size: 0.85em; color: var(--mantine-color-red-text, #e03131);"></div>
                    <div data-role="error" style="font-size: 0.85em; color: var(--mantine-color-red-text, #e03131);"></div>
                </div>`
            )
            .join('');

        rowsDiv.querySelectorAll('[data-field="from"]').forEach((input) => {
            const rowDiv = input.closest('[data-row]');

            attachPlaceholderAutocomplete(input, TEMPLATE_PLACEHOLDERS, {
                validate: templateValidator(api, previewUrl, TEMPLATE_PLACEHOLDERS, 'template'),
                messageElement: rowDiv.querySelector('[data-role="check"]'),
                // Don't show the same problem twice
                onError: (error) => {
                    if (error) {
                        rowDiv.querySelector('[data-role="error"]').textContent = '';
                    }
                },
            });
        });

        updateHints();
    }

    function showErrors(errors) {
        rowsDiv.querySelectorAll('[data-row]').forEach((rowDiv) => {
            const checked = rowDiv.querySelector('[data-role="check"]').textContent;
            rowDiv.querySelector('[data-role="error"]').textContent = checked ? '' : errors[rowDiv.dataset.row] ?? '';
        });
    }

    function save() {
        clearTimeout(saveTimer);
        saveTimer = setTimeout(() => {
            const seq = ++saveSeq;

            // Rows which are not filled in completely yet are not sent
            const complete = rows
                .map((row, index) => ({ index, from: row.from.trim(), to: row.to.trim() }))
                .filter((row) => row.from && row.to);

            setStatus('Saving...');
            showErrors({});

            api.put(mappingUrl, { mapping: complete.map(({ from, to }) => ({ from, to })) })
                .then((response) => {
                    if (seq !== saveSeq) {
                        return;
                    }

                    // The saved rows are the complete rows, in the same order
                    const previews = response.data?.previews ?? [];
                    complete.forEach((row, i) => {
                        if (rows[row.index]) {
                            rows[row.index].preview = previews[i] ?? undefined;
                        }
                    });
                    updateHints();

                    const incomplete = rows.length - complete.length;
                    setStatus(incomplete
                        ? `Saved - ${incomplete} incomplete row(s) not used yet`
                        : `Saved - ${complete.length || 'no'} field(s) mapped`);
                })
                .catch((error) => {
                    if (seq !== saveSeq) {
                        return;
                    }

                    const errors = error?.response?.data?.errors;

                    if (errors && typeof errors === 'object') {
                        // Map the indexes of the sent rows back to the rows in the table
                        const rowErrors = {};
                        Object.entries(errors).forEach(([index, message]) => {
                            const row = complete[parseInt(index, 10)];
                            if (row) {
                                rowErrors[row.index] = message;
                            }
                        });
                        showErrors(rowErrors);
                        setStatus('Not saved - fix the highlighted rows');
                    } else {
                        setStatus(`Error saving field mapping: ${error?.message ?? error}`);
                    }
                });
        }, 400);
    }

    rowsDiv.addEventListener('input', (event) => {
        const rowDiv = event.target.closest('[data-row]');
        const field = event.target.dataset?.field;

        if (rowDiv && field) {
            const row = rows[parseInt(rowDiv.dataset.row, 10)];
            row[field] = event.target.value;
            row.preview = undefined;
            updateHints();
            save();
        }
    });

    rowsDiv.addEventListener('click', (event) => {
        const index = parseInt(event.target?.dataset?.remove, 10);

        if (!Number.isNaN(index)) {
            rows.splice(index, 1);
            renderRows();
            save();
        }
    });

    addButton.addEventListener('click', () => {
        rows.push({ from: '', to: '', preview: undefined });
        renderRows();
        rowsDiv.querySelector(`[data-row="${rows.length - 1}"] [data-field="from"]`)?.focus();
    });

    api.get(mappingUrl)
        .then((response) => {
            const previews = response.data?.previews ?? [];

            rows = (response.data?.mapping ?? []).map((row, i) => ({
                from: row.from,
                to: row.to,
                preview: previews[i] ?? undefined,
            }));

            datalist.innerHTML = (response.data?.suggestions ?? [])
                .map((name) => `<option value="${escapeHtml(name)}"></option>`)
                .join('');

            // {param[<name>]} for the templates here, the stock format and the part name template
            addParameterPlaceholders(response.data?.parameters);

            renderRows();
            setStatus(rows.length ? `${rows.length} field(s) mapped` : '');
        })
        .catch((error) => setStatus(`Error loading field mapping: ${error?.message ?? error}`));
}
