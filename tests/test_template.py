"""Sanity checks for the web UI template's inline JavaScript.

A JavaScript syntax error stops the whole page script, so no button works.
Node is not available in every dev setup, so this catches the most likely
mistake cheaply: a '...' or "..." string that runs past the end of a line.
"""

from image_metadata_overlay.paths import resource_path


def _script_lines() -> tuple[int, list[str]]:
    html = resource_path("templates", "index.html").read_text(encoding="utf-8")
    start = html.index("<script>\n")
    end = html.rindex("</script>")
    first_line = html[:start].count("\n") + 2
    return first_line, html[start + len("<script>\n"):end].split("\n")


def _unterminated_string_lines(first_line: int, lines: list[str]) -> list[str]:
    problems = []
    in_template = False  # `...` template literals may span lines
    for offset, line in enumerate(lines):
        quote = None
        i = 0
        while i < len(line):
            c = line[i]
            if in_template:
                if c == "\\":
                    i += 2
                    continue
                if c == "`":
                    in_template = False
            elif quote:
                if c == "\\":
                    i += 2
                    continue
                if c == quote:
                    quote = None
            elif c == "/" and line[i + 1:i + 2] == "/":
                break  # line comment
            elif c == "/" and line[i + 1:i + 2] != "*" and _starts_regex(line, i):
                i = _skip_regex(line, i)
                continue
            elif c in "'\"":
                quote = c
            elif c == "`":
                in_template = True
            i += 1
        if quote:
            problems.append(f"line {first_line + offset}: {line.strip()[:80]}")
    return problems


def _starts_regex(line: str, i: int) -> bool:
    """A '/' starts a regex literal when it follows an operator or opening bracket."""
    before = line[:i].rstrip()
    return not before or before[-1] in "(,=:[!&|?{};+-*%<>~^"


def _skip_regex(line: str, i: int) -> int:
    i += 1
    in_class = False
    while i < len(line):
        c = line[i]
        if c == "\\":
            i += 2
            continue
        if c == "[":
            in_class = True
        elif c == "]":
            in_class = False
        elif c == "/" and not in_class:
            return i + 1
        i += 1
    return i


def test_no_string_literal_runs_past_end_of_line():
    assert _unterminated_string_lines(*_script_lines()) == []


def test_scanner_catches_a_broken_string():
    # Guard against the check itself silently passing everything
    broken = ["confirm('first line", "second line');"]
    assert len(_unterminated_string_lines(1, broken)) == 2
    fine = ["const re = /['\"]/g; const t = `a", "b`; f('x', \"y\"); // it's"]
    assert _unterminated_string_lines(1, fine) == []
