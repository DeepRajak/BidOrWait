"""Look for things that should not be published: run this before making the project public.

    python scripts/check_publish.py [folder] [--max-mb 10]

Reports the Windows user name, email addresses, absolute local paths, keys and tokens, large files,
and files it cannot look inside. Prints file:line for each and exits with 1 if there are any.
The user name is read from the computer, so run it on the one where the work was done.
It does not decode pictures: look at those yourself.
"""
import argparse
import getpass
import io
import os
import re
import sys
import zipfile
from pathlib import Path
from urllib.parse import unquote

SKIP_ANYWHERE = {".git", ".venv", "__pycache__", ".pytest_cache", ".ipynb_checkpoints", ".ruff_cache", ".mypy_cache"}
SKIP_AT_TOP = {"data", "private"}
MUST_BE_IGNORED = (".venv", "data", "private")    # skipped here, so .gitignore has to keep them out
SKIP_FILES = {".pbi/localSettings.json", ".pbi/cache.abf"}      # ignored by powerbi/.gitignore
SECRET_FILES = re.compile(r"(\.env(\..+)?|id_(rsa|ed25519|ecdsa)|credentials\.json|.+\.(pem|pfx|p12|key))", re.I)
ZIPS = {".pbix", ".pbit", ".xlsx", ".docx", ".pptx", ".zip"}
OPAQUE = {".parquet", ".pkl", ".pickle", ".joblib", ".pdf", ".gz", ".7z", ".abf", ".duckdb"}
GENERIC_NAMES = {"admin", "administrator", "root", "runner", "user", "users", "default", "public"}

# Reviewed and harmless: (file, text found). Split so that this file does not report itself.
ALLOWED = {("tests/test_ask.py", "C:" + "/secret.txt")}      # invented path in a test that must be refused

EMAIL = re.compile(r"(?<![\w.%+-])[\w.%+-]{1,64}@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?![\w-])")
NOT_EMAIL = re.compile(r"@(.+\.)?example\.(com|org|net)$|\.(png|jpe?g|svg|gif)$", re.I)
PATH = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]{1,4}(?=[\w.~-])[^\s\"'<>|*?,;)]*"
                  r"|(?<![\w.:/-])/(?:home|Users|mnt/[a-z]|[a-z]/Users)/[\w.-]+[^\s\"'<>|*?,;)]*")
PLACEHOLDER_PATH = re.compile(r"[A-Za-z]:[\\/]+path\b", re.I)      # C:\path\to\... in instructions
PATH_HINTS = (":/", ":\\", "/home/", "/users/", "/mnt/")
# Each pattern with words, in lower case, that any match contains: looking for those first is much faster.
SECRETS = [(hints, re.compile(pattern)) for hints, pattern in (
    (("private key",), r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    (("akia", "asia"), r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    (("gh", "glpat-", "hf_"), r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|glpat-[\w-]{20,}|hf_[A-Za-z0-9]{30,})"),
    (("sk-",), r"\bsk-[\w-]{20,}"),
    (("xox",), r"\bxox[abprs]-[\w-]{10,}"),
    (("aiza",), r"\bAIza[\w-]{35}"),
    (("eyj",), r"\beyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]+"),
    (("://",), r"://[^\s/:@]+:[^\s/@]+@"),
    (("bearer",), r"(?i)\bbearer\s+[\w.~+/-]{20,}"),
    (("key", "token", "secret", "passw", "pwd"), r"(?i)(?:api[_-]?key|account[_-]?key|access[_-]?key|token|secret|passw(?:or)?d|pwd)[\"']?\s*[:=]\s*"
    r"[\"']?(?=[\w+/=-]*\d)[\w+/=-]{16,}"),
)]
ESCAPE = re.compile(r'\\(u[0-9a-fA-F]{4}|["\\/bfnrt])')
ANSI = re.compile(r"\x1b\[[0-9;]*m")
CHARACTER = {"b": " ", "f": " ", "n": "\n", "r": "\n", "t": "\t"}


def user_names() -> set[str]:
    """Names of the current user that are specific enough to search for."""
    found = {os.environ.get("USERNAME", ""), os.environ.get("USER", ""), Path.home().name}
    try:
        found.add(getpass.getuser())
    except (OSError, KeyError, ImportError):
        pass
    return {name for name in found if len(name) >= 3 and name.lower() not in GENERIC_NAMES}


def readings(line: str) -> set[str]:
    """The line as written, and with JSON escapes, terminal colours and %-codes undone."""
    plain = ESCAPE.sub(lambda m: chr(int(m[1][1:], 16)) if m[1][0] == "u" else CHARACTER.get(m[1], m[1]), line)
    plain = ANSI.sub("", plain)
    return {line, plain, unquote(plain)}


def check_line(line: str, names: set[str], name_only: bool = False) -> set[tuple[str, str]]:
    """(problem, text) pairs in one line. Secrets are cut short so that the report does not leak them."""
    hits = set()
    for text in readings(line):
        lower = text.lower()
        for name in names:
            if name.lower() in lower and re.search(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", text, re.I):
                hits.add(("user name", name))
        if name_only:
            continue
        if "@" in text:
            hits |= {("email", m[0]) for m in EMAIL.finditer(text) if not NOT_EMAIL.search(m[0])}
        if any(hint in lower for hint in PATH_HINTS):
            hits |= {("local path", re.sub(r"[\\/]+", "/", m[0]).rstrip("/")) for m in PATH.finditer(text)
                     if not PLACEHOLDER_PATH.match(m[0])}
        hits |= {("key or token", m[0][:8] + "...") for hints, pattern in SECRETS
                 if any(hint in lower for hint in hints) for m in pattern.finditer(text)}
    return hits


def as_text(data: bytes) -> str | None:
    """The text of a text file, or None for a binary one."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def check_bytes(name: str, data: bytes, names: set[str]) -> list[tuple[str, int | None, str, str]]:
    """Findings (file, line, problem, text) in one file; zip files, such as .pbix, are opened."""
    suffix = Path(name).suffix.lower()
    if suffix in ZIPS:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                return [hit for item in archive.infolist() if not item.is_dir()
                        for hit in check_bytes(f"{name}!{item.filename}", archive.read(item), names)]
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
            return [(name, None, "cannot look inside", "damaged or locked archive")]
    if suffix in OPAQUE or name.endswith("!DataModel"):
        return [(name, None, "cannot look inside", "compressed data, check it by hand")]
    text = as_text(data)
    if text is not None:
        return [(name, number, *hit) for number, line in enumerate(text.split("\n"), 1)
                for hit in sorted(check_line(line, names))]
    runs = [m[0].decode("ascii") for m in re.finditer(rb"[\x20-\x7e]{3,}", data)]
    runs += [m[0].replace(b"\0", b"").decode("ascii") for m in re.finditer(rb"(?:[\x20-\x7e]\0){3,}", data)]
    # Short runs in a binary file are mostly noise, so look only for the user name in them.
    return [(name, None, *hit) for hit in sorted({h for run in runs for h in check_line(run, names, len(run) < 12)})]


def published_files(root: Path):
    for folder, folders, files in os.walk(root):
        top = Path(folder) == root
        folders[:] = sorted(f for f in folders if f not in SKIP_ANYWHERE and not (top and f in SKIP_AT_TOP))
        for file in sorted(files):
            path = Path(folder) / file
            if "/".join(path.parts[-2:]) not in SKIP_FILES:
                yield path


def check_ignored(root: Path) -> list[tuple[str, int | None, str, str]]:
    """The folders skipped here are only safe if .gitignore leaves them out completely."""
    file = root / ".gitignore"
    lines = [line.strip() for line in file.read_text(encoding="utf-8-sig").splitlines()] if file.exists() else []
    hits = []
    for folder in MUST_BE_IGNORED:
        if not (root / folder).exists():
            continue
        rules = {line.removeprefix("**").removesuffix("*").removesuffix("*").strip("/")
                 for line in lines if line and line[0] not in "#!"}
        if folder not in rules:
            hits.append((".gitignore", None, "not ignored", f"{folder}/ is not listed"))
        hits += [(".gitignore", number, "not ignored", line) for number, line in enumerate(lines, 1)
                 if line.startswith("!") and line[1:].strip("/").split("/")[0] == folder]
    return hits


def scan(root: Path, names: set[str], max_mb: float = 10) -> list[tuple[str, int | None, str, str]]:
    hits = check_ignored(root)
    for path in published_files(root):
        name = path.relative_to(root).as_posix()
        hits += [(name, None, problem, f"in the file name: {text}") for problem, text in sorted(check_line(name, names))]
        if SECRET_FILES.fullmatch(path.name):
            hits.append((name, None, "key or token", "this kind of file usually holds secrets"))
        try:
            size = path.stat().st_size / 1e6
            if size > max_mb:
                hits.append((name, None, "large file", f"{size:.1f} MB"))
            hits += check_bytes(name, path.read_bytes(), names)
        except OSError as error:
            hits.append((name, None, "cannot look inside", type(error).__name__))
    return [hit for hit in hits if (hit[0], hit[3]) not in ALLOWED]


def main() -> int:
    parser = argparse.ArgumentParser(description="Look for things that should not be published.")
    parser.add_argument("folder", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--max-mb", type=float, default=10)
    args = parser.parse_args()
    if not args.folder.is_dir():
        parser.error("the folder does not exist")
    sys.stdout.reconfigure(errors="replace")
    names = user_names()
    hits = scan(args.folder.resolve(), names, args.max_mb)
    if not names:
        print("Note: this computer's user name is too general to search for, so that check was left out.")
    for file, line, problem, text in hits:
        print(f"{file}{f':{line}' if line else ''}: {problem}: {text}")
    print(f"{len(hits)} finding(s) in {len({hit[0] for hit in hits})} file(s)." if hits else "Nothing found.")
    return bool(hits)


if __name__ == "__main__":
    sys.exit(main())
