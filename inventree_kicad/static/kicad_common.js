/**
 * Helpers shared by the parts of the plugin configuration panel.
 */

export function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text ?? '';
    // Quotes too, as the result is also used in attribute values
    return div.innerHTML.replaceAll('"', '&quot;');
}

export const INPUT_STYLE = `padding: 6px 10px; border-radius: 4px;
    border: 1px solid var(--mantine-color-default-border, #ccc);
    background: var(--mantine-color-body, #fff);
    color: var(--mantine-color-text, inherit);`;

export const BUTTON_STYLE = `padding: 4px 10px; border-radius: 4px; cursor: pointer;
    border: 1px solid var(--mantine-color-default-border, #ccc);
    background: var(--mantine-color-default, #fff);
    color: var(--mantine-color-text, inherit);`;
