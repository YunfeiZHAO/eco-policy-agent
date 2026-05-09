"""One-shot script to modernize typing imports to Python 3.12+ syntax.

Transformations:
  - List[X]      → list[X]
  - dict[X, Y]   → dict[X, Y]
  - Tuple[X, Y]  → tuple[X, Y]
  - Set[X]       → set[X]
  - Optional[X]  → X | None
  - Union[X, Y]  → X | Y
  - Sequence     → from collections.abc
  - Iterator     → from collections.abc
  - Remove typing imports for the above; keep Any
  - Remove `from __future__ import annotations` (not needed in 3.12+)
"""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "schema_to_workforce"

# All .py files under src/
FILES = sorted(SRC.rglob("*.py"))

# Mapping of typing generics to their builtin replacements
GENERIC_MAP = {
    "List": "list",
    "dict": "dict",
    "Tuple": "tuple",
    "Set": "set",
    "FrozenSet": "frozenset",
}

# These should be imported from collections.abc instead
COLLECTIONS_ABC = {"Sequence", "Iterator", "Iterable", "Mapping", "MutableMapping"}


def replace_optional(text: str) -> str:
    """Replace Optional[X] with X | None, handling nested brackets."""
    pattern = r'\bOptional\['
    result = []
    i = 0
    while i < len(text):
        m = re.search(pattern, text[i:])
        if not m:
            result.append(text[i:])
            break
        result.append(text[i:i + m.start()])
        # Find the matching closing bracket
        start = i + m.end()
        depth = 1
        j = start
        while j < len(text) and depth > 0:
            if text[j] == '[':
                depth += 1
            elif text[j] == ']':
                depth -= 1
            j += 1
        inner = text[start:j - 1]
        result.append(f"{inner} | None")
        i = j
    return ''.join(result)


def replace_union(text: str) -> str:
    """Replace Union[X, Y] with X | Y, handling nested brackets."""
    pattern = r'\bUnion\['
    result = []
    i = 0
    while i < len(text):
        m = re.search(pattern, text[i:])
        if not m:
            result.append(text[i:])
            break
        result.append(text[i:i + m.start()])
        start = i + m.end()
        depth = 1
        j = start
        while j < len(text) and depth > 0:
            if text[j] == '[':
                depth += 1
            elif text[j] == ']':
                depth -= 1
            j += 1
        inner = text[start:j - 1]
        # Split on top-level commas only
        parts = []
        current = []
        d = 0
        for ch in inner:
            if ch == '[':
                d += 1
            elif ch == ']':
                d -= 1
            elif ch == ',' and d == 0:
                parts.append(''.join(current).strip())
                current = []
                continue
            current.append(ch)
        parts.append(''.join(current).strip())
        result.append(' | '.join(parts))
        i = j
    return ''.join(result)


def process_file(filepath: Path) -> bool:
    """Process a single file. Returns True if modified."""
    text = filepath.read_text(encoding="utf-8")
    original = text

    # --- Step 1: Identify what typing imports exist ---
    typing_line_match = re.search(
        r'^from typing import (.+)$', text, re.MULTILINE
    )
    if not typing_line_match:
        return False  # Nothing to do

    imports_str = typing_line_match.group(1)
    imported = {s.strip() for s in imports_str.split(',')}

    # --- Step 2: Replace generic types in body ---
    for old, new in GENERIC_MAP.items():
        if old in imported:
            text = re.sub(rf'\b{old}\[', f'{new}[', text)

    # --- Step 3: Replace Optional[X] → X | None ---
    if 'Optional' in imported:
        text = replace_optional(text)

    # --- Step 4: Replace Union[X, Y] → X | Y ---
    if 'Union' in imported:
        text = replace_union(text)

    # --- Step 5: Figure out new imports ---
    still_needed_typing = set()
    abc_needed = set()

    for name in imported:
        if name in GENERIC_MAP or name in ('Optional', 'Union'):
            continue  # Removed
        if name in COLLECTIONS_ABC:
            abc_needed.add(name)
        else:
            still_needed_typing.add(name)  # e.g. Any

    # --- Step 6: Rebuild the import line ---
    old_line = typing_line_match.group(0)

    new_lines = []
    if still_needed_typing:
        sorted_imports = sorted(still_needed_typing)
        new_lines.append(f"from typing import {', '.join(sorted_imports)}")
    if abc_needed:
        sorted_abc = sorted(abc_needed)
        new_lines.append(f"from collections.abc import {', '.join(sorted_abc)}")

    replacement = '\n'.join(new_lines)
    text = text.replace(old_line, replacement, 1)

    # --- Step 7: Remove `from __future__ import annotations` if present ---
    text = re.sub(
        r'^from __future__ import annotations\n\n?', '', text, count=1, flags=re.MULTILINE
    )

    if text != original:
        filepath.write_text(text, encoding="utf-8")
        return True
    return False


def main():
    modified = []
    for f in FILES:
        if process_file(f):
            modified.append(f.relative_to(SRC.parent.parent))
            print(f"  Updated: {f.relative_to(SRC.parent.parent)}")
    print(f"\nModified {len(modified)} files.")


if __name__ == "__main__":
    main()
