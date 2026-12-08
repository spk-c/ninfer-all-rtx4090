import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


SOURCE_SUFFIXES = {
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".h",
    ".hh",
    ".hpp",
    ".hxx",
    ".cu",
    ".cuh",
}
EXCLUDED_ROOTS = {"third_party"}


def collect_candidates(value: object, candidates: set[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if key in {"file_path", "path"} and isinstance(child, str):
                candidates.add(child)
            collect_candidates(child, candidates)
        return

    if isinstance(value, list):
        for child in value:
            collect_candidates(child, candidates)
        return

    if not isinstance(value, str):
        return

    # Codex patch input may contain Windows CRLF line endings.
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    for match in re.finditer(r"(?m)^\*\*\* (?:Add|Update) File: (.+)$", value):
        candidates.add(match.group(1))
    for match in re.finditer(r"(?m)^\*\*\* Move to: (.+)$", value):
        candidates.add(match.group(1))


def find_clang_format() -> str:
    formatter = shutil.which("clang-format")
    if formatter:
        return formatter
    if sys.platform == "win32":
        for variable in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
            directory = os.environ.get(variable)
            if directory:
                candidate = Path(directory) / "LLVM" / "bin" / "clang-format.exe"
                if candidate.is_file():
                    return str(candidate)
    raise FileNotFoundError(
        "clang-format not found; install LLVM and add clang-format to PATH."
    )


def main() -> None:
    event = json.load(sys.stdin)
    cwd = Path(event["cwd"]).resolve()
    root = Path(__file__).resolve().parents[2]
    if not cwd.is_relative_to(root):
        raise ValueError(f"Hook working directory is outside its repository: {cwd}")

    candidates: set[str] = set()
    collect_candidates(event.get("tool_input", {}), candidates)

    files: set[Path] = set()
    for candidate in sorted(candidates):
        path = Path(candidate)
        if not path.is_absolute():
            path = cwd / path
        path = path.resolve()

        if not path.is_relative_to(root) or not path.is_file():
            continue
        relative = path.relative_to(root)
        if relative.parts[0].lower() in EXCLUDED_ROOTS:
            continue
        if path.suffix.lower() not in SOURCE_SUFFIXES:
            continue
        files.add(path)

    if files:
        subprocess.run(
            [
                find_clang_format(),
                "-i",
                "--style=file",
                "--fallback-style=none",
                *(str(path) for path in sorted(files)),
            ],
            cwd=root,
            check=True,
        )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, RuntimeError,
            subprocess.SubprocessError) as exc:
        print(f"clang-format hook: {exc}", file=sys.stderr)
        sys.exit(1)
