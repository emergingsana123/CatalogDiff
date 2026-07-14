"""Optional .env loading for local development.

`python-dotenv` is only in the `probe` extra, so this degrades to a no-op
if it isn't installed — the probe engine still works from a real
environment variable either way. Never overrides a real env var that's
already set: an explicit `export ANTHROPIC_API_KEY=...` always wins over
whatever is in a .env file.

IMPORTANT: `load_dotenv()`'s default search (`usecwd=False`) walks up from
the *calling source file's location* on disk, not `os.getcwd()` — inside
this project that means it finds this project's own .env regardless of
what directory the process was launched from or chdir'd into. We pass
`usecwd=True` explicitly so it searches from the actual working directory,
which is both the correct behavior for a CLI (find the .env in the
directory the user is running it from) and what makes chdir-based test
isolation actually work.
"""

from __future__ import annotations


def load_dotenv_if_available() -> None:
    try:
        from dotenv import find_dotenv, load_dotenv
    except ImportError:
        return
    load_dotenv(dotenv_path=find_dotenv(usecwd=True))
