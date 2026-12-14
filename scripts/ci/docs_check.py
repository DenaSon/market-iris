"""Lightweight offline check of tracked Markdown and local file links.

Not a full Markdown linter. External URLs and heading anchors are intentionally
not crawled; inline and reference-definition local file targets are checked.
"""
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

FENCE = re.compile(r"^\s*(" + chr(96) + r"{3,}|~{3,})")
INLINE = re.compile(r"\]\(\s*(?:<([^>\n]+)>|([^\s)\n]+))")
REFERENCE = re.compile(r"^\s{0,3}\[[^\]\n]+\]:\s*(?:<([^>\n]+)>|([^\s\n]+))")
CODE_SPAN = re.compile(r"(" + chr(96) + r"+).*?\1")


def targets(markdown):
    fence = None
    for line_no, line in enumerate(markdown.splitlines(), 1):
        marker = FENCE.match(line)
        if marker:
            mark = marker[1]
            if fence is None:
                fence = mark
            elif mark[0] == fence[0] and len(mark) >= len(fence):
                fence = None
            continue
        if fence is not None:
            continue
        line = CODE_SPAN.sub("", line)
        for match in INLINE.finditer(line):
            yield line_no, match[1] or match[2]
        reference = REFERENCE.match(line)
        if reference:
            yield line_no, reference[1] or reference[2]


def check_document(root, file, text):
    errors = []
    if not text.strip():
        errors.append("empty Markdown file")
    for line, target in targets(text):
        try:
            url = urlsplit(target)
        except ValueError:
            errors.append(f"line {line}: malformed link {target!r}")
            continue
        if url.scheme or url.netloc or not url.path:
            continue
        path = unquote(url.path)
        candidate = (root / path.lstrip("/") if path.startswith("/") else file.parent / path).resolve()
        if not candidate.is_relative_to(root) or not candidate.exists():
            errors.append(f"line {line}: invalid local link {target!r}")
    return errors


def main():
    root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip()).resolve()
    tracked = subprocess.check_output(["git", "-C", str(root), "ls-files", "-z"])
    files = [root / path.decode("utf-8") for path in tracked.split(b"\0") if path.endswith(b".md")]
    if not files:
        raise SystemExit("No tracked Markdown files found")
    failures = []
    for file in files:
        relative = file.relative_to(root)
        if file.is_symlink() or not file.is_file():
            failures.append(f"{relative}: expected regular Markdown file")
            continue
        try:
            text = file.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as exc:
            failures.append(f"{relative}: {exc}")
            continue
        failures.extend(f"{relative}: {error}" for error in check_document(root, file, text))
    if failures:
        raise SystemExit("\n".join(failures))
    print(f"DOCS PASS: {len(files)} tracked Markdown files; local links checked")


if __name__ == "__main__":
    main()
