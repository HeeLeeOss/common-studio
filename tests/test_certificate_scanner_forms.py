"""AC-29, further: each planted form is found as the kind it is, and nothing is written for it.

Every credential below is made up. Each is put together from pieces, so that no whole one stands in this file.
"""

import time

import pytest

from common_studio.certificate import CertificateRefused, scan, write_certificate
from common_studio.certificate.scanner import TOKEN_FORMATS

from test_certificate_scanner import (
    ABSOLUTE_POSIX, CLIMBING, HOME, PRIVATE_KEYS, TOKENS, UNC, URLS, WINDOWS_DRIVE, refused, release,
)

LETTERS = "aB3dE5gH7jK9mN1pQ2rS4tU6vW8xY0zA" * 4
HEX = "0a1b2c3d4e5f6789" * 6


def kinds(text):
    return {found.kind for found in scan([text])}


@pytest.mark.parametrize("texts, expected", [
    (PRIVATE_KEYS, {"private-key"}), (TOKENS, {"token"}), (URLS, {"url-credentials", "url-token"}),
    (ABSOLUTE_POSIX, {"absolute-path"}), (WINDOWS_DRIVE, {"absolute-path"}), (UNC, {"absolute-path"}),
    (HOME, {"home-path"}), (CLIMBING, {"climbing-path"}),
], ids=["private-key", "token", "url", "posix", "drive", "unc", "home", "climbing"])
def test_each_planted_form_is_found_as_its_own_kind(texts, expected):
    for text in texts:
        assert kinds(text) & expected, text


HIDDEN = [
    # glued to an option
    ("-I/home/someone/include", "absolute-path"),
    ("cc -L/usr/lib", "absolute-path"),
    ("-isystem/opt/include", "absolute-path"),
    ("-Wsomething/home/someone", "absolute-path"),
    ("-IC:\\takes\\include", "absolute-path"),
    ("-I\\\\server\\share", "absolute-path"),
    ("-I../include", "climbing-path"),
    ("-I~/include", "home-path"),
    # a URL with no host
    ("sqlite:////home/someone/takes.db", "absolute-path"),
    ("sqlite:///C:/takes.db", "absolute-path"),
    ("https:///home/someone/takes", "absolute-path"),
    ("label://nas/share", "absolute-path"),
    # appended to a URL
    ("https://example.org/a,/home/someone/takes", "absolute-path"),
    ("https://example.org/a;/data/takes", "absolute-path"),
    ("https://example.org/a|/srv/takes", "absolute-path"),
    ("https://example.org/a:/Users/someone/takes", "absolute-path"),
    ("https://example.org/?file=/home/someone/takes", "absolute-path"),
    ("https://example.org/?file=%2Fhome%2Fsomeone", "absolute-path"),
    ("https://example.org/?file=C:/takes", "absolute-path"),
    ("https://example.org/a,C:\\takes", "absolute-path"),
    ("https://example.org/?file=~/takes", "home-path"),
    ("https://example.org/a,../takes", "climbing-path"),
    ("https://example.org/?file=../takes", "climbing-path"),
    # other ways of being glued or written
    ("%2Fhome%2Fsomeone%2Ftakes", "absolute-path"),
    ("&#47;home/someone", "absolute-path"),
    ("}/home/someone/takes", "absolute-path"),
    ("pathC:\\takes", "absolute-path"),
    ("cd ..", "climbing-path"),
]


@pytest.mark.parametrize("text, kind", HIDDEN)
def test_a_path_that_is_glued_or_appended_is_found_and_nothing_is_written(tmp_path, text, kind):
    assert kind in kinds(text)
    arguments = release(tmp_path)
    arguments["configuration"]["comment"] = text
    refused(arguments, text)


@pytest.mark.parametrize("text", [
    "-I include", "-Isrc/include", "-I./include", "e-mail/post", "x-and/or-y",
    "https://example.org/home/someone", "https://example.org/a,b/c", "https://example.org/a//b/../c",
    "https://en.wikipedia.org/wiki/Air_(music)/x", "https://example.org/tmp/a%20/b",
    "https://example.org/?next=https://example.org/home", "https://example.org/#/home/feed",
    "git://example.org/tunes.git", "ssh://example.org/tunes", "bars 1..8..16", "50%/50%", "src/home/page.txt",
])
def test_these_stay_allowed(text):
    assert kinds(text) == set()


TOKEN_SHAPES = {
    "Atlassian": "ATA" + "TT3" + LETTERS[:40],
    "Databricks": "da" + "pi" + HEX[:32],
    "Discord": "https://disc" + "ord.com/api/webhooks/123456789012345678/" + LETTERS[:68],
    "Docker Hub": "dck" + "r_pat_" + LETTERS[:27],
    "Figma": "fi" + "gd_" + LETTERS[:40],
    "Grafana": "gl" + "sa_" + LETTERS[:41],
    "Groq": "gs" + "k_" + LETTERS[:52],
    "HashiCorp": "hv" + "s." + LETTERS[:24],
    "Linear": "lin" + "_api_" + LETTERS[:40],
    "Mailgun": "ke" + "y-" + HEX[:32],
    "Microsoft Azure": "Account" + "Key=" + LETTERS[:86] + "==",
    "New Relic": "NR" + "AK-" + "A1B2C3D4E5F6G7H8J9K0L1M2N3P",
    "Notion": "nt" + "n_" + LETTERS[:46],
    "PlanetScale": "psc" + "ale_tkn_" + LETTERS[:43],
    "Postman": "PM" + "AK-" + HEX[:24] + "-" + HEX[:34],
    "Replicate": "r" + "8_" + LETTERS[:37],
    "Sentry": "snt" + "rys_" + LETTERS[:64],
    "Shopify": "shp" + "at_" + HEX[:32],
    "Square": "sq0" + "atp-" + LETTERS[:22],
    "Supabase": "sb" + "p_" + HEX[:40],
    "Telegram": "123456789:" + "AA" + LETTERS[:33],
    "Twilio": "S" + "K" + HEX[:32],
}


def test_every_further_provider_has_a_made_up_case():
    assert set(TOKEN_SHAPES) <= set(TOKEN_FORMATS)


@pytest.mark.parametrize("provider", sorted(TOKEN_SHAPES))
def test_a_further_provider_token_is_found(tmp_path, provider):
    text = TOKEN_SHAPES[provider]
    assert "token" in kinds(text)
    arguments = release(tmp_path)
    arguments["configuration"]["comment"] = text
    with pytest.raises(CertificateRefused) as caught:
        write_certificate(arguments.pop("release_dir"), **arguments)
    assert text not in str(caught.value)
    assert not (tmp_path / "release" / "provenance.json").exists()


@pytest.mark.parametrize("unit", ["a", "a.", "-a", "-", "1", "/a", "../", "~a", "\\a", "://", "eyJ", "https://"])
def test_a_long_hostile_text_is_scanned_in_reasonable_time(unit):
    text = unit * (100_000 // len(unit))
    started = time.perf_counter()
    scan([text])
    assert time.perf_counter() - started < 5  # well under a second; a pattern that backtracks takes far longer


def test_an_age_secret_key_is_a_private_key():
    assert "private-key" in kinds("AGE-SECRET" + "-KEY-1" + "QPZRY9X8GF2TVDW0" * 3)
