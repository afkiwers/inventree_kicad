"""Read library metadata without interpreting nested graphical or unit symbols."""

import re

TOKEN = re.compile(r'\s+|;[^\n]*|[()]|"(?:[^"\\]|\\.)*"|[^\s()";]+')
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}


def _unescape(match):
    return ESCAPES.get(match[1], match[0])


def _entries(text):
    """Keep only the library header, symbol name and direct field arguments."""
    stack = []
    end = 0
    complete = False
    for match in TOKEN.finditer(text):
        if match.start() != end:
            raise ValueError(f"Invalid string near character {end}")
        end = match.end()
        token = match[0]
        if token.isspace() or token.startswith(";"):
            continue
        if complete or (not stack and token != "("):
            raise ValueError("Unexpected data outside the KiCad library")
        if token == "(":
            if len(stack) >= 128:
                raise ValueError("Library nesting is too deep")
            stack.append([])
        elif token == ")":
            node = stack.pop()
            if not stack:
                if node[:1] != ["kicad_symbol_lib"]:
                    raise ValueError("Expected a KiCad symbol library")
                complete = True
            elif len(stack) == 1 and node[:1] == ["symbol"]:
                yield node
            elif len(stack) == 2 and node[:1] in (["extends"], ["property"]):
                stack[-1].append(node)
        elif len(stack) <= 3:
            if token.startswith('"'):
                token = re.sub(r"\\(.)", _unescape, token[1:-1])
            stack[-1].append(token)
    if end != len(text) or not complete:
        raise ValueError("Incomplete KiCad library")


def scan(text):
    records = {}
    rows = []
    for node in _entries(text.lstrip("\ufeff")):
        name = node[1] if len(node) > 1 and isinstance(node[1], str) else ""
        row = {"name": name, "fields": {}, "error": ""}
        rows.append(row)
        if not name:
            row["error"] = "Missing symbol name"
            continue
        if name in records:
            records[name]["error"] = row["error"] = "Duplicate symbol name"
            continue
        records[name] = row
        for item in node[2:]:
            if not isinstance(item, list) or len(item) < 2 or not item[1]:
                row["error"] = "Malformed symbol field"
            elif item[0] == "extends" and len(item) == 2 and "base" not in row:
                row["base"] = item[1]
            elif (
                item[0] == "property"
                and len(item) == 3
                and item[1] not in row["fields"]
            ):
                row["fields"][item[1]] = item[2]
            else:
                row["error"] = "Malformed or duplicate property or base"

    remaining = 32 * 1024 * 1024
    for row in rows:
        chain = []
        current = row
        while current and not current["error"]:
            if len(chain) >= 64 or current["name"] in chain:
                row["error"] = "Circular or excessively deep inheritance"
                break
            chain.append(current["name"])
            if "base" not in current:
                break
            current = records.get(current["base"])
        if not current or current["error"]:
            row["error"] = row["error"] or "Missing or invalid base symbol"
        if not row["error"]:
            fields = {}
            for name in reversed(chain):
                fields.update(records[name]["fields"])
            remaining -= sum(len(key) + len(value) for key, value in fields.items())
            if remaining < 0:
                raise ValueError("Expanded library exceeds the metadata limit")
            row["fields"] = fields
            if not fields:
                row["error"] = "No properties found"
    if not rows:
        raise ValueError("No library symbols found")
    return rows
