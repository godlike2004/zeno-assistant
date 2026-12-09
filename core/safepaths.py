"""File-access whitelist. Only folders listed in config.yaml are reachable, and sensitive
names/locations are blocked even inside them."""
from __future__ import annotations

import re
from pathlib import Path


class PathDenied(Exception):
    pass


# Matched against each path component (and the filename) below the allowed root.
_BLOCKED_NAME = re.compile(
    r"(^\.env(\..*)?$|^\.ssh$|^\.gnupg$|^\.aws$|^\.azure$|^\.kube$|^\.git-credentials$|^\.netrc$|"
    r"id_rsa|id_ed25519|\.pem$|\.key$|\.pfx$|\.p12$|\.kdbx$|\.ppk$|"
    r"passw|credential|secret|token|api[_ -]?key|keychain|wallet|seed[_ -]?phrase|"
    r"bank|passport|aadhaa?r|\bpan[_ -]?card|driving[_ -]?licen|licen[cs]e[_ -]?no|"
    r"\bssn\b|social[_ -]?security|national[_ -]?id|id[_ -]?card|visa[_ -]?(copy|doc)|tax[_ -]?return|"
    r"^cookies$|^login data$|^web data$|^key[34]\.db$|^logins\.json$)",
    re.I,
)

# Matched against the full resolved path: browser profiles and credential stores.
_BLOCKED_DIRS = (
    r"\appdata\local\google\chrome",
    r"\appdata\local\microsoft\edge",
    r"\appdata\local\bravesoftware",
    r"\appdata\roaming\mozilla",
    r"\appdata\roaming\opera",
    r"\appdata\local\microsoft\credentials",
    r"\appdata\roaming\microsoft\credentials",
    r"\appdata\roaming\microsoft\protect",
    r"\.ssh",
    r"\.gnupg",
    r"\windows\system32\config",
)


class PathPolicy:
    def __init__(self, allowed_dirs: list[Path]):
        self.allowed = [Path(d).expanduser().resolve() for d in allowed_dirs]
        if not self.allowed:
            raise ValueError("At least one allowed folder is required")

    @property
    def base(self) -> Path:
        return self.allowed[0]

    def resolve(self, path_str: str) -> Path:
        """Return the real path if it is allowed, else raise PathDenied."""
        if not path_str or "\x00" in path_str:
            raise PathDenied("Invalid path.")
        p = Path(path_str).expanduser()
        if not p.is_absolute():
            p = self.base / p
        real = p.resolve()  # resolves '..' and symlinks, so they can't escape the whitelist
        root = next((r for r in self.allowed if _is_within(real, r)), None)
        if root is None:
            raise PathDenied("That location is outside the folders I'm allowed to access.")
        low = str(real).lower().replace("/", "\\")
        if any(frag in low for frag in _BLOCKED_DIRS):
            raise PathDenied("That location is blocked for security reasons.")
        for part in real.relative_to(root).parts:
            if _BLOCKED_NAME.search(part):
                raise PathDenied("That file looks sensitive, so it is blocked.")
        return real


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False
