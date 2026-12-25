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
* ``home-path``: a path that starts with ``~``, or a ``~`` standing alone (``cd ~``, ``--out=~``).
* ``climbing-path``: a path with a ``..`` step.

Paths are looked for after undoing percent and HTML escapes, and also where they are glued to an option, as in
``-I/include/dir`` or ``-/tmp/render``. A ``\\`` at the start of a word is read as a path from the root of a
Windows drive, even with no second ``\\`` (``\\secret.wav``).

Repository-relative paths are allowed. So is the path of a URL to a server (``SERVER_SCHEMES``), which names a place on
that server and not on this machine; its credentials and parameters are still checked. A URL does not cover what is
appended to it: it ends at ``,``, ``;`` or ``|`` as far as paths go, and a drive, a ``~``, a ``..`` or a folder such as
``/home`` or ``/tmp`` set off inside it by punctuation (``?file=/home/...``) is refused. A URL with no host
(``scheme:///...``) names a local file.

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
    "Atlassian": r"ATATT3[A-Za-z0-9_=-]{30,}",
    "Databricks": r"dapi[a-f0-9]{32}",
    "Discord": r"discord(?:app)?\.com/api/webhooks/[0-9]+/[A-Za-z0-9_-]{40,}",
    "Docker Hub": r"dckr_(?:pat|oat)_[A-Za-z0-9_-]{27,}",
    "Figma": r"figd_[A-Za-z0-9_-]{40,}",
    "Grafana": r"gl(?:sa|c)_[A-Za-z0-9_+/=]{32,}",
    "Groq": r"gsk_[A-Za-z0-9]{40,}",
    "HashiCorp": r"hv[sb]\.[A-Za-z0-9_-]{24,}|[A-Za-z0-9]{14}\.atlasv1\.[A-Za-z0-9_-]{60,}",
    "Linear": r"lin_api_[A-Za-z0-9]{40}",
    "Mailgun": r"key-[a-f0-9]{32}",
    "Microsoft Azure": r"AccountKey=[A-Za-z0-9+/]{40,}={0,2}",
    "New Relic": r"NRAK-[A-Z0-9]{27}",
    "Notion": r"ntn_[A-Za-z0-9]{40,}",
    "PlanetScale": r"pscale_(?:tkn|pw|oauth)_[A-Za-z0-9_.-]{32,}",
    "Postman": r"PMAK-[a-f0-9]{24}-[a-f0-9]{34}",
    "Replicate": r"r8_[A-Za-z0-9]{37}",
    "Sentry": r"sntr[ys]s?_[A-Za-z0-9_=+/-]{40,}",
    "Shopify": r"shp(?:at|ca|pa|ss)_[a-fA-F0-9]{32}",
    "Square": r"sq0(?:atp|csp)-[A-Za-z0-9_-]{22,}",
    "Supabase": r"sbp_[a-f0-9]{40}",
    "Telegram": r"[0-9]{8,10}:AA[A-Za-z0-9_-]{33}",
    "Twilio": r"SK[a-f0-9]{32}",
    "JSON Web Token": r"eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}",
}

_TOKEN = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(TOKEN_FORMATS.values()) + ")")
_PRIVATE_KEY = re.compile(r"-{4,5} ?BEGIN [A-Z0-9 ]*PRIVATE KEY|PuTTY-User-Key-File-|AGE-SECRET-KEY-1", re.I)
_URL_CREDENTIALS = re.compile(r"://[^/\\?#\s\"'<>]*@")
_URL_PARAMETER = re.compile(r"[?&#]([^\s?&#;=/\"'<>]+)=")

SERVER_SCHEMES = ("http", "https", "ftp", "ftps", "sftp", "ssh", "git", "ws", "wss")

# A server URL has a host. It is read as ending where a list of things would go on.
_SERVER_URL = re.compile(
    r"(?<![A-Za-z0-9+.-])(?:" + "|".join(SERVER_SCHEMES) + r")://(?P<host>[^/\\?#\s\"'<>`,;|]+)(?P<rest>[^\s\"'<>`\\,;|]*)",
    re.I)
# Folders that are on a machine and not in a repository.
_MACHINE_ROOT = r"/(?:home|Users|root|tmp|var|etc|mnt|media|opt|srv|private|Volumes|usr)(?=/|&|$)"
# Inside a URL, after its host: a machine path set off by punctuation.
_IN_URL = (
    ("absolute-path", re.compile(r"[=:(\[{+&](?:" + _MACHINE_ROOT + r"|[A-Za-z]:[\\/])")),
    ("home-path", re.compile(r"[=:(\[{+&]~[\w.-]*/")),
    ("climbing-path", re.compile(r"[=:(\[{+&]\.\.(?=/|&|$)")),
)
# An option with its value glued on: "-I/x", "-isystem../x", "-LC:\x". A space is put between them before looking.
# Only options that take a path are split anywhere, so that "-Isrc/include" stays a relative path; any option glued to a
# machine folder is split.
_GLUED_OPTION = re.compile(
    r"(?<![\w/\\.-])("
    r"-(?:[A-Za-z]|isystem|iquote|idirafter|include|sysroot|rpath)(?=/|\\\\|~|\.\.|[A-Za-z]:[\\/])"
    r"|-{1,2}[A-Za-z][A-Za-z-]*?(?=" + _MACHINE_ROOT + ")"
    # A bare "-" or "--" glued to a path from the root or the home folder: "-/tmp/x", "--~/x".
    r"|-{1,2}(?=[/\\~][^\s/\\]))")

_ABSOLUTE = re.compile("|".join((
    r"(?<![A-Za-z])(?:file|smb|afp|nfs):[/\\]",
    r"(?<=[A-Za-z0-9+.-]):///",                            # a URL with no host: a local file
    r"(?<![A-Za-z0-9])[A-Za-z]:(?=[\\/]|[\w.-]+\\)",       # a Windows drive
    r"[A-Za-z]:\\(?=[\w.~$ -])",                           # a drive glued to the word before it
    r"\\\\(?=[^\\\s])",                                    # UNC
    r"(?<![\w./\\-])//(?=[^\s/])",                         # UNC with forward slashes
    r"(?<![\w.\\)-])\\(?=[\w.$-])",                          # a Windows path from the root of the drive
    # A "/" that does not follow something it could be joined to: "and/or", "3/4" and "C#/E" are not paths.
    r"(?<![\w.~)\]}+%#♯♭/-])/(?=[^\s/])",
    # A user's folder names the user, so only a word or a "." before it can make it part of a relative path.
    r"(?<![\w./])/(?:home|Users|root)/[^/\s]",
    r"(?:\$\{?(?:HOME|USERPROFILE)\}?|%(?:USERPROFILE|HOMEPATH|APPDATA|LOCALAPPDATA)%)(?=[\\/])",
)))
# A "~" alone is the home folder too ("cd ~", "--out=~"); one before a number ("~3 dB") is not.
_HOME = re.compile(r"(?<![\w.~/\\-])~(?:[A-Za-z_][\w.-]*)?(?=[\\/])|(?<![\w.~/\\-])~(?![\w.~/\\-])")
_CLIMBING = re.compile(r"(?<![\w.])\.\.(?![\w.])|(?<![\w.])\.\.(?=[\\/])|(?<=[\\/])\.\.(?![\w.])")
_PATHS = (("absolute-path", _ABSOLUTE), ("home-path", _HOME), ("climbing-path", _CLIMBING))


def _unescaped(text: str) -> str:
    return html.unescape(unquote(text))


def _path_kinds(text: str) -> set[str]:
    """The kinds of machine-specific path in ``text``."""
    found: set[str] = set()

    def without_url(match: re.Match) -> str:
        for form in {match["rest"], _unescaped(match["rest"])}:
            found.update(kind for kind, pattern in _IN_URL if pattern.search(form))
        return " "

    # URLs are taken out before escapes are undone: an escaped space in a URL's path must not cut it in two.
    local = _SERVER_URL.sub(without_url, text)
    for form in {local, _SERVER_URL.sub(without_url, _unescaped(local))}:
        form = _GLUED_OPTION.sub(r"\1 ", form)
        found.update(kind for kind, pattern in _PATHS if pattern.search(form))
    return found


@dataclass(frozen=True)
class Found:
    """``kind`` is one of the names in the module documentation; ``where`` says which value or name holds it."""

    kind: str
    where: str


def _kinds(text: str) -> list[str]:
    found = []
    # Percent and HTML escapes are undone as well, so that an escaped URL or token is still seen.
    forms = {text, _unescaped(text)}
    if any(_PRIVATE_KEY.search(form) for form in forms):
        found.append("private-key")
    if any(_TOKEN.search(form) for form in forms):
        found.append("token")
    if any(_URL_CREDENTIALS.search(form) for form in forms):
        found.append("url-credentials")
    if any(_SECRET_PARAM.search(name) for form in forms for name in _URL_PARAMETER.findall(form)):
        found.append("url-token")
    paths = _path_kinds(text)
    return found + [kind for kind, _ in _PATHS if kind in paths]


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
