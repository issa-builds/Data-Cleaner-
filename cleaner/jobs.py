"""Job folders. Every run gets its own named folder, and an existing folder is never reused."""
from __future__ import annotations

import re
import sys
from pathlib import Path


def is_interactive() -> bool:
    return sys.stdin is not None and sys.stdin.isatty()


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip().strip("\"'")  # Windows "Copy as path" wraps paths in quotes
    except EOFError:
        return ""  # no keyboard attached, such as a scheduled run: fall back to the defaults


SUPPORTED = {".xlsx", ".csv", ".pdf"}


def list_candidates(root: Path) -> list:
    """The files someone most likely wants to clean: the data and input folders, plus tables that were
    already extracted from a PDF and never cleaned."""
    root = Path(root)
    found = []
    for folder in (root / "data", root / "input"):
        if folder.is_dir():
            found += sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED)
    if (root / "output").is_dir():
        found += sorted((root / "output").glob("*/*_extracted.csv"))
    return found


def describe_candidates(root: Path) -> str:
    root = Path(root)
    return "\n".join(f"  {i}) {c.relative_to(root)}" for i, c in enumerate(list_candidates(root), 1))


def find_file(text: str, root: Path, candidates=None):
    """Turn what someone typed into a real file, or None. Accepts a list number, a full path, or just a
    file name, which is looked for next to the program and in its data and input folders. A bare name
    is the common case on a phone, where the app starts in a folder you did not choose."""
    root = Path(root)
    candidates = list_candidates(root) if candidates is None else candidates
    text = text.strip()
    if text.isdigit() and 1 <= int(text) <= len(candidates):
        return candidates[int(text) - 1]
    path = Path(text).expanduser()
    if path.is_file():
        return path
    if not path.is_absolute():
        for folder in (root, root / "data", root / "input"):
            if (folder / path).is_file():
                return folder / path
        wanted = path.name.lower()
        for candidate in candidates:  # Android file names are case sensitive, people's typing is not
            if candidate.name.lower() == wanted:
                return candidate
    return None


def ask_for_file(label: str, default: Path, root: Path) -> Path:
    root = Path(root)
    candidates = list_candidates(root)
    if candidates:
        print("Files I can see:")
        print(describe_candidates(root))
    answer = ""
    for _ in range(3):
        answer = ask(f"{label}: type a number, a file name or a full path (Enter for the sample): ")
        if not answer:
            return default
        found = find_file(answer, root, candidates)
        if found:
            return found
        print(f"I could not find '{answer}'. Check the spelling, or type a number from the list.")
    return Path(answer)  # the caller reports it as not found


def ask_yes_no(question: str, default: bool = True) -> bool:
    for _ in range(3):
        answer = ask(f"{question} [{'Y/n' if default else 'y/N'}]: ").lower()
        if not answer:
            return default
        if answer[0] in "yn":
            return answer[0] == "y"
    return default


def safe_name(text, default: str = "job") -> str:
    """Letters, digits, dash and underscore only. A typed name becomes a folder, so it cannot hold a path."""
    cleaned = re.sub(r"[^\w\-]+", "-", str(text).strip()).strip("-_")
    return cleaned[:60] or default


def choose_name(requested, source_stem: str, always_ask: bool = False) -> str:
    default = safe_name(source_stem)
    if requested:
        return safe_name(requested)
    if always_ask or is_interactive():
        return safe_name(ask(f"Name for this job [{default}]: ") or default)
    return default


def new_job_folder(base, name: str) -> Path:
    """Create base/name, or base/name_2, base/name_3 and so on. mkdir fails if the folder exists,
    so two runs can never end up sharing one."""
    base = Path(base)
    base.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        folder = base / (name if n == 1 else f"{name}_{n}")
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            n += 1