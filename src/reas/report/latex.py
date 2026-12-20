from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

_ESCAPES = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def escape(text: str) -> str:
    return "".join(_ESCAPES.get(ch, ch) for ch in text)


def stack(top: str, bottom: str) -> str:
    # \shortstack leaves no room above its first line, so a strut keeps it off the rule.
    return f"\\shortstack{{\\rule{{0pt}}{{2.4ex}}{top}\\\\{bottom}}}"


def table(path: Path, spec: str, header: list[str], rows: list[list[str]]) -> None:
    lines = [
        f"\\begin{{tabular}}{{{spec}}}",
        "  \\hline",
        "  " + " & ".join(header) + " \\\\",
        "  \\hline",
    ]
    lines += ["  " + " & ".join(r) + " \\\\" for r in rows]
    lines += ["  \\hline", "\\end{tabular}", ""]
    path.write_text("\n".join(lines))


def write_numbers(path: Path, values: dict[str, str]) -> None:
    lines = [f"\\newcommand{{\\{name}}}{{{escape(value)}}}" for name, value in values.items()]
    path.write_text("\n".join(lines) + "\n")
