/**
 * KiCad categories: a table of the part categories shown in KiCad, and a dialog to add or
 * edit one, including its footprint mappings. Uses the plugin's category API endpoint.
 *
 * Unlike the other parts of the panel, nothing is saved until "Save" is pressed, so
 * unfinished entries never reach KiCad.
 */

import { BUTTON_STYLE, INPUT_STYLE, escapeHtml } from './kicad_common.js';

const ERROR_STYLE = 'font-size: 0.85em; color: var(--mantine-color-red-text, #e03131);';
const HINT_STYLE = 'font-size: 0.85em; opacity: 0.75;';
const CELL_STYLE = `text-align: left; padding: 4px 8px; vertical-align: middle;
    border-bottom: 1px solid var(--mantine-color-default-border, #ccc);`;

const TEXT_FIELDS = [
    {
        name: 'default_symbol',
        label: 'Default Symbol',
        placeholder: 'e.g. Device:R',
        maxLength: 200,
        help: 'Used if a part does not specify its own symbol',
    },
    {
        name: 'default_footprint',
        label: 'Default Footprint',
        placeholder: 'e.g. Resistor_SMD:R_0603_1608Metric',
        maxLength: 200,
        help: 'Used if a part does not specify its own footprint',
    },
    {
        name: 'default_reference',
        label: 'Default Reference',
        placeholder: 'e.g. R',
        maxLength: 20,
        help: 'Used if a part does not specify its own reference',
    },
];

const TEMPLATE_FIELDS = [
    {
        name: 'default_value_parameter_template',
        label: 'Default Value Parameter',
        help: 'Parameter used as the value, if a part does not specify its own',
    },
    {
        name: 'footprint_parameter_template',
        label: 'Footprint Parameter',
        help: 'Overrides the "Footprint Parameter" plugin setting for this category',
    },
];

function errorMessage(error) {
    if (error?.response?.status === 403) {
        return 'You do not have permission to change KiCad categories';
    }

    return error?.response?.data?.detail ?? error?.message ?? String(error);
}

// All text in an error value of the API, which can be a string, list or object
function errorText(value) {
    if (value && typeof value === 'object') {
        return Object.values(value).map(errorText).filter(Boolean).join(' ');
    }

    return String(value ?? '');
}

function listResults(response) {
    return response.data?.results ?? response.data ?? [];
}

export function renderCategoryEditor(section, api, context) {
    const categoryUrl = context.category_url ?? '/plugin/kicad-library-plugin/api/category/';

    section.innerHTML = `
    <div style="display: flex; flex-direction: column; gap: 8px;">
        <div>
            <strong>KiCad Categories</strong>
            <div style="${HINT_STYLE}">
                The part categories shown in KiCad's symbol chooser, with their default values
                and footprint mappings.
            </div>
        </div>
        <div data-role="table" style="overflow-x: auto;"></div>
        <div>
            <button data-role="add" type="button" disabled style="${BUTTON_STYLE}">Add category</button>
        </div>
        <div data-role="status" style="${HINT_STYLE}">Loading categories...</div>
    </div>
    <div data-role="dialog-host"></div>
    `;

    const tableDiv = section.querySelector('[data-role="table"]');
    const addButton = section.querySelector('[data-role="add"]');
    const statusDiv = section.querySelector('[data-role="status"]');
    const dialogHost = section.querySelector('[data-role="dialog-host"]');

    let categories = [];

    function setStatus(text) {
        statusDiv.textContent = text;
    }

    function renderTable() {
        if (categories.length === 0) {
            tableDiv.innerHTML = `<em style="font-size: 0.9em; opacity: 0.75;">
                No categories yet, so KiCad shows no parts</em>`;
            return;
        }

        const headers = ['Category', 'Symbol', 'Footprint', 'Reference', 'Value Parameter',
            'Footprint Parameter', 'Mappings', ''];

        const rows = categories.map((c, i) => {
            const cells = [
                c.category?.pathstring,
                c.default_symbol,
                c.default_footprint,
                c.default_reference,
                c.default_value_parameter_template?.name,
                c.footprint_parameter_template?.name,
                c.footprint_mappings?.length ?? 0,
            ];

            return `<tr>
                ${cells.map((value) => `<td style="${CELL_STYLE}">${escapeHtml(String(value || '-'))}</td>`).join('')}
                <td style="${CELL_STYLE} white-space: nowrap; text-align: right;">
                    <button data-edit="${i}" type="button" style="${BUTTON_STYLE}">Edit</button>
                    <button data-delete="${i}" type="button" style="${BUTTON_STYLE}">Delete</button>
                </td>
            </tr>`;
        });

        tableDiv.innerHTML = `
        <table style="width: 100%; border-collapse: collapse; font-size: 0.9em;">
            <thead><tr>${headers.map((h) => `<th style="${CELL_STYLE}">${h}</th>`).join('')}</tr></thead>
            <tbody>${rows.join('')}</tbody>
        </table>`;
    }

    function load() {
        return api.get(categoryUrl)
            .then((response) => {
                categories = listResults(response).sort(
                    (a, b) => (a.category?.pathstring ?? '').localeCompare(b.category?.pathstring ?? '')
                );
                renderTable();
                addButton.disabled = false;
                setStatus('');
            })
            .catch((error) => setStatus(`Error loading categories: ${errorMessage(error)}`));
    }

    function remove(entry) {
        const name = entry.category?.pathstring;

        if (!window.confirm(`Remove "${name}" and its footprint mappings from KiCad?\n\n`
            + 'The part category and its parts are not deleted.')) {
            return;
        }

        setStatus('Deleting...');
        api.delete(`${categoryUrl}${entry.pk}/`)
            .then(() => load())
            .catch((error) => setStatus(`Error deleting category: ${errorMessage(error)}`));
    }

    // Fetch the choices for the dialog when it is opened, so they are up to date
    function openEditor(entry) {
        setStatus('Loading...');

        Promise.all([
            api.get('/api/part/category/'),
            api.get('/api/parameter/template/'),
        ])
            .then(([categoryResponse, templateResponse]) => {
                setStatus('');
                showDialog(entry, listResults(categoryResponse), listResults(templateResponse));
            })
            .catch((error) => setStatus(`Error loading the editor: ${errorMessage(error)}`));
    }

    function showDialog(entry, partCategories, templates) {
        const listId = `kicad-categories-${Math.random().toString(36).slice(2)}`;

        // Categories which are not set up yet, plus the one being edited
        const used = new Set(categories.filter((c) => c !== entry).map((c) => c.category?.id));
        const available = partCategories
            .filter((c) => !used.has(c.pk))
            .sort((a, b) => a.pathstring.localeCompare(b.pathstring));

        const templateOptions = [...templates].sort((a, b) => a.name.localeCompare(b.name));

        // Each row: { parameter_value, kicad_footprint }
        const rows = (entry?.footprint_mappings ?? [])
            .map((mapping) => ({ ...mapping }))
            .sort((a, b) => a.parameter_value.localeCompare(b.parameter_value, undefined, { numeric: true }));

        const field = (name, label, control, help) => `
            <label style="display: flex; flex-direction: column; gap: 2px;">
                <span style="font-weight: 500; font-size: 0.9em;">${label}</span>
                ${control}
                <span style="${HINT_STYLE}">${help}</span>
                <span data-error="${name}" style="${ERROR_STYLE}"></span>
            </label>`;

        const categoryField = field(
            'category',
            'Category',
            `<input name="category" type="text" list="${listId}" autocomplete="off" spellcheck="false"
                placeholder="Type to search..." value="${escapeHtml(entry?.category?.pathstring)}"
                style="${INPUT_STYLE}" />
            <datalist id="${listId}">
                ${available.map((c) => `<option value="${escapeHtml(c.pathstring)}"></option>`).join('')}
            </datalist>`,
            'The InvenTree part category to show in KiCad'
        );

        const textFields = TEXT_FIELDS.map((f) => field(
            f.name,
            f.label,
            `<input name="${f.name}" type="text" autocomplete="off" spellcheck="false" maxlength="${f.maxLength}"
                placeholder="${f.placeholder}" value="${escapeHtml(entry?.[f.name])}" style="${INPUT_STYLE}" />`,
            f.help
        ));

        const templateFields = TEMPLATE_FIELDS.map((f) => {
            const selected = entry?.[f.name]?.id;
            const options = templateOptions.map(
                (t) => `<option value="${t.pk}" ${t.pk === selected ? 'selected' : ''}>${escapeHtml(t.name)}</option>`
            );

            return field(
                f.name,
                f.label,
                `<select name="${f.name}" style="${INPUT_STYLE}">
                    <option value="">None</option>
                    ${options.join('')}
                </select>`,
                f.help
            );
        });

        const dialog = document.createElement('dialog');
        // The dialog clips its content, and only the middle part scrolls, so the scrollbar
        // does not cover the rounded corners and the buttons are always visible
        dialog.style.cssText = `width: min(1000px, 95vw); max-height: 90vh; overflow: hidden; padding: 0;
            box-sizing: border-box; border-radius: 12px;
            border: 1px solid var(--mantine-color-default-border, #ccc);
            background: var(--mantine-color-body, #fff); color: var(--mantine-color-text, inherit);`;

        dialog.innerHTML = `
        <div style="display: flex; flex-direction: column; max-height: 90vh;">
            <strong style="font-size: 1.1em; padding: 16px 24px 8px;">
                ${entry ? 'Edit' : 'Add'} KiCad Category</strong>
            <div style="display: flex; flex-direction: column; gap: 12px; overflow-y: auto; min-height: 0;
                padding: 4px 24px 16px;">
            <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
                gap: 12px 16px; align-items: start;">
                ${categoryField}
                ${textFields.join('')}
                ${templateFields.join('')}
            </div>
            <div style="display: flex; flex-direction: column; gap: 6px;">
                <div>
                    <span style="font-weight: 500; font-size: 0.9em;">Footprint Mappings</span>
                    <div style="${HINT_STYLE}">
                        Translate values of the footprint parameter (e.g. 0603) into KiCad footprints.
                    </div>
                </div>
                <div data-role="rows" style="display: flex; flex-direction: column; gap: 6px;"></div>
                <div>
                    <button data-role="add-row" type="button" style="${BUTTON_STYLE}">Add mapping</button>
                </div>
                <span data-error="footprint_mappings" style="${ERROR_STYLE}"></span>
            </div>
            </div>
            <div style="display: flex; justify-content: flex-end; align-items: center; gap: 8px;
                padding: 12px 24px; border-top: 1px solid var(--mantine-color-default-border, #ccc);">
                <div data-role="dialog-status" style="${ERROR_STYLE} margin-right: auto;"></div>
                <button data-role="cancel" type="button" style="${BUTTON_STYLE}">Cancel</button>
                <button data-role="save" type="button" style="${BUTTON_STYLE} font-weight: 600;">Save</button>
            </div>
        </div>`;

        const rowsDiv = dialog.querySelector('[data-role="rows"]');
        const saveButton = dialog.querySelector('[data-role="save"]');
        const dialogStatus = dialog.querySelector('[data-role="dialog-status"]');
        const categoryInput = dialog.querySelector('[name="category"]');
        let changed = false;

        // Stops Mantine (InvenTree's UI library) from closing its own drawer on Escape
        function keepEscape() {
            [dialog, ...dialog.querySelectorAll('input, select, button')]
                .forEach((element) => element.setAttribute('data-mantine-stop-propagation', 'true'));
        }

        function renderRows() {
            rowsDiv.innerHTML = rows.length === 0
                ? `<em style="${HINT_STYLE}">No mappings</em>`
                : rows.map((row, i) => `
                    <div data-row="${i}" style="display: flex; flex-direction: column; gap: 2px;">
                        <div style="display: flex; gap: 8px; align-items: center;">
                            <input data-field="parameter_value" type="text" autocomplete="off" spellcheck="false"
                                maxlength="200" placeholder="Parameter value (e.g. 0603)"
                                aria-label="Parameter value" value="${escapeHtml(row.parameter_value)}"
                                style="flex: 1; min-width: 0; ${INPUT_STYLE}" />
                            <span style="opacity: 0.75;">&rarr;</span>
                            <input data-field="kicad_footprint" type="text" autocomplete="off" spellcheck="false"
                                maxlength="200" placeholder="KiCad footprint" aria-label="KiCad footprint"
                                value="${escapeHtml(row.kicad_footprint)}"
                                style="flex: 2; min-width: 0; ${INPUT_STYLE}" />
                            <button data-remove="${i}" type="button" title="Remove"
                                style="${BUTTON_STYLE}">&times;</button>
                        </div>
                        <span data-role="row-error" style="${ERROR_STYLE}"></span>
                    </div>`).join('');

            keepEscape();
        }

        function close() {
            dialog.close();
            dialog.remove();
        }

        function requestClose() {
            if (!changed || window.confirm('Discard your changes?')) {
                close();
            }
        }

        function clearErrors() {
            dialog.querySelectorAll('[data-error], [data-role="row-error"]')
                .forEach((element) => { element.textContent = ''; });
            dialogStatus.textContent = '';
        }

        function showError(name, message) {
            const element = dialog.querySelector(`[data-error="${name}"]`);

            if (element) {
                element.textContent = message;
            } else {
                dialogStatus.textContent = message;
            }
        }

        // sent: the index in the table of each mapping which was sent to the server
        function showServerErrors(error, sent) {
            const data = error?.response?.data;

            if (error?.response?.status !== 400 || !data || typeof data !== 'object') {
                dialogStatus.textContent = `Error saving category: ${errorMessage(error)}`;
                return;
            }

            Object.entries(data).forEach(([name, value]) => {
                const perRow = name === 'footprint_mappings'
                    && Object.values(value).some((item) => item && typeof item === 'object');

                if (!perRow) {
                    showError(name, errorText(value));
                    return;
                }

                Object.entries(value).forEach(([index, item]) => {
                    const rowDiv = rowsDiv.querySelector(`[data-row="${sent[index]}"]`);

                    if (rowDiv && errorText(item)) {
                        rowDiv.querySelector('[data-role="row-error"]').textContent = Object.entries(item)
                            .map(([key, message]) => `${key.replaceAll('_', ' ')}: ${errorText(message)}`)
                            .join(' ');
                    }
                });
            });

            dialogStatus.textContent ||= 'Not saved - please fix the errors above';
        }

        function save() {
            clearErrors();

            const name = categoryInput.value.trim().toLowerCase();
            const category = available.find((c) => c.pathstring.toLowerCase() === name);

            if (!category) {
                showError('category', 'Select a category from the list which is not set up yet');
                categoryInput.focus();
                return;
            }

            // Empty rows are ignored, incomplete ones are reported by the server
            const sent = [];
            const mappings = [];

            rows.forEach((row, index) => {
                if (row.parameter_value.trim() || row.kicad_footprint.trim()) {
                    sent.push(index);
                    mappings.push(row);
                }
            });

            const data = { category: category.pk, footprint_mappings: mappings };

            TEXT_FIELDS.forEach((f) => {
                data[f.name] = dialog.querySelector(`[name="${f.name}"]`).value.trim();
            });
            TEMPLATE_FIELDS.forEach((f) => {
                const value = dialog.querySelector(`[name="${f.name}"]`).value;
                data[f.name] = value ? Number(value) : null;
            });

            saveButton.disabled = true;

            const request = entry
                ? api.patch(`${categoryUrl}${entry.pk}/`, data)
                : api.post(categoryUrl, data);

            request
                .then(() => {
                    close();
                    load();
                })
                .catch((error) => {
                    saveButton.disabled = false;
                    showServerErrors(error, sent);
                });
        }

        dialog.addEventListener('input', (event) => {
            changed = true;

            const rowDiv = event.target.closest('[data-row]');

            if (rowDiv && event.target.dataset.field) {
                rows[Number(rowDiv.dataset.row)][event.target.dataset.field] = event.target.value;
            }
        });

        dialog.addEventListener('click', (event) => {
            const index = event.target.closest('[data-remove]')?.dataset.remove;

            if (index !== undefined) {
                rows.splice(Number(index), 1);
                changed = true;
                renderRows();
            }
        });

        dialog.querySelector('[data-role="add-row"]').addEventListener('click', () => {
            rows.push({ parameter_value: '', kicad_footprint: '' });
            changed = true;
            renderRows();
            rowsDiv.querySelector(`[data-row="${rows.length - 1}"] input`).focus();
        });

        dialog.querySelector('[data-role="cancel"]').addEventListener('click', requestClose);
        saveButton.addEventListener('click', save);

        // Keys must not reach the panel around the dialog, e.g. Escape would close it too
        dialog.addEventListener('keydown', (event) => {
            event.stopPropagation();

            if (event.key === 'Escape') {
                event.preventDefault();
                requestClose();
            }
        });
        dialog.addEventListener('cancel', (event) => {
            event.preventDefault();
            requestClose();
        });

        renderRows();
        dialogHost.replaceChildren(dialog);
        dialog.showModal();
    }

    addButton.addEventListener('click', () => openEditor(null));

    tableDiv.addEventListener('click', (event) => {
        const { edit, delete: deleteIndex } = event.target.closest('button')?.dataset ?? {};

        if (edit !== undefined) {
            openEditor(categories[Number(edit)]);
        } else if (deleteIndex !== undefined) {
            remove(categories[Number(deleteIndex)]);
        }
    });

    load();
}
