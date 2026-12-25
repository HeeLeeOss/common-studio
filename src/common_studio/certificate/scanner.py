"""The scanner the certificate writer runs: no credential and no machine-specific path may be published.

``scan(value)`` reads every string in plain JSON data, names as well as values, and returns one ``Found`` for each kind
of thing it sees in each place. It never repeats what it found.

Refused:

* ``private-key``: the first line of a private key block, in PEM, OpenSSH, PGP, SSH2 or PuTTY form.
* ``token``: a token in a format listed in ``TOKEN_FORMATS``.
* ``url-credentials``: a URL with a user name or password before the host.
* ``url-token``: a query or fragment parameter whose name speaks of a token, key, secret, password, signature,
  authorisation, credential or session. The names are the ones the evidence gate refuses in a source URL.
* ``absolute-path``: a POSIX path from the root, a Windows drive or root path, a UNC path, a ``file:`` or network-share
  URL, or a path that starts at a home-folder variable.
* ``home-path``: a path that starts with ``~``.
* ``climbing-path``: a path with a ``..`` step.

Repository-relative paths are allowed. So is the path of an ``http``, ``https`` or ``ftp`` URL, which names a place on a
server and not on this machine; its credentials and parameters are still checked.

The scanner knows formats, not secrets. A password written in a sentence, or a token of a provider not listed, looks
like any other text and passes, so a clean result is no proof that there is none. Where a rule could be read two ways
it refuses: the cost is a certificate that has to be reworded.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from typing import Any, Iterator, Mapping
from urllib.parse import unquote

from ..ingest.evidence import _SECRET_PARAM

# By provider. Each is a fixed prefix and the shape that follows it, so ordinary words and SHA-256 text do not match.
TOKEN_FORMATS: Mapping[str, str] = {
    "GitHub": r"gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,}",
    "GitLab": r"gl(?:pat|ptt|dt|rt)-[A-Za-z0-9_-]{20,}",
    "AWS": r"(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])",
    "Google": r"AIza[A-Za-z0-9_-]{35}|ya29\.[A-Za-z0-9_-]{20,}|GOCSPX-[A-Za-z0-9_-]{28}",
    "Slack": r"xox[abposr]-[A-Za-z0-9-]{10,}|xapp-[A-Za-z0-9-]{20,}|hooks\.slack\.com/services/T\w+/B\w+/\w+",
    "Stripe": r"(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}|whsec_[A-Za-z0-9]{24,}",
    "npm": r"npm_[A-Za-z0-9]{36}",
    "PyPI": r"pypi-AgE[A-Za-z0-9_-]{30,}",
    "Anthropic": r"sk-ant-[A-Za-z0-9_-]{20,}",
    "OpenAI": r"sk-(?:proj|svcacct|admin)-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{32,}",
    "Hugging Face": r"hf_[A-Za-z0-9]{34,}",
    "SendGrid": r"SG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}",
    "DigitalOcean": r"do[opr]_v1_[a-f0-9]{64}",
    "JSON Web Token": r"eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}",
}

_TOKEN = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(TOKEN_FORMATS.values()) + ")")
_PRIVATE_KEY = re.compile(r"-{4,5} ?BEGIN [A-Z0-9 ]*PRIVATE KEY|PuTTY-User-Key-File-", re.I)
_URL_CREDENTIALS = re.compile(r"://[^/\\?#\s\"'<>]*@")
_URL_PARAMETER = re.compile(r"[?&#]([^\s?&#;=/\"'<>]+)=")

_SERVER_URL = re.compile(r"(?<![A-Za-z0-9+.-])(?:https?|ftps?)://[^\s\"'<>`\\]*", re.I)
_ABSOLUTE = re.compile("|".join((
    r"(?<![A-Za-z])(?:file|smb|afp|nfs):[/\\]",
    r"(?<![A-Za-z0-9])[A-Za-z]:(?=[\\/]|[\w.-]+\\)",       # a Windows drive
    r"\\\\(?=[^\\\s])",                                    # UNC
    r"(?<![\w./:\\-])//(?=[^\s/])",                        # UNC with forward slashes
    r"(?<![\w.\\)-])\\(?=[\w.-]+\\)",                      # a Windows path from the root of the drive
    # A "/" that does not follow something it could be joined to: "and/or", "3/4" and "C#/E" are not paths.
    r"(?<![\w.~)\]}+%#♯♭/-])/(?=[^\s/])",
    r"(?:\$\{?(?:HOME|USERPROFILE)\}?|%(?:USERPROFILE|HOMEPATH|APPDATA|LOCALAPPDATA)%)(?=[\\/])",
)))
_HOME = re.compile(r"(?<![\w.~/\\-])~(?:[A-Za-z_][\w.-]*)?(?=[\\/])|^\s*~\s*$")
_CLIMBING = re.compile(r"(?<![\w.])\.\.(?=[\\/])|(?<=[\\/])\.\.(?![\w.])|^\s*\.\.\s*$")


@dataclass(frozen=True)
class Found:
    """``kind`` is one of the names in the module documentation; ``where`` says which value or name holds it."""

    kind: str
    where: str


def _kinds(text: str) -> list[str]:
    found = []
    # Percent and HTML escapes are undone as well, so that an escaped URL or token is still seen.
    forms = {text, html.unescape(unquote(text))}
    if any(_PRIVATE_KEY.search(form) for form in forms):
        found.append("private-key")
    if any(_TOKEN.search(form) for form in forms):
        found.append("token")
    if any(_URL_CREDENTIALS.search(form) for form in forms):
        found.append("url-credentials")
    if any(_SECRET_PARAM.search(name) for form in forms for name in _URL_PARAMETER.findall(form)):
        found.append("url-token")
    local = _SERVER_URL.sub(" ", text)
    for kind, pattern in (("absolute-path", _ABSOLUTE), ("home-path", _HOME), ("climbing-path", _CLIMBING)):
        if pattern.search(local):
            found.append(kind)
    return found


def _walk(value: Any, where: str) -> Iterator[Found]:
    if isinstance(value, str):
        for kind in _kinds(value):
            yield Found(kind, where or "the value")
    elif isinstance(value, Mapping):
        for number, (name, item) in enumerate(value.items(), 1):
            kinds = _kinds(str(name))
            # A name that was itself found is referred to by its position, so that it is not repeated.
            label = f"name {number}" if kinds else str(name)
            inner = f"{where}.{label}" if where else label
            for kind in kinds:
                yield Found(kind, f"the name at {inner}")
            yield from _walk(item, inner)
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            yield from _walk(item, f"{where}[{index}]")


def scan(value: Any) -> list[Found]:
    """Everything in ``value`` that may not be published; an empty list when there is nothing."""
    return list(_walk(value, ""))
