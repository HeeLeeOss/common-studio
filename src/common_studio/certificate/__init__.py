"""The clearance certificate, ``provenance.json``: what a release was made from and what checked it.

``write_certificate`` builds it, scans it for credentials and machine-specific paths, checks it against ``SCHEMA`` and
only then writes it. See ``writer``, ``schema`` and ``scanner``.
"""

from .scanner import Found, scan
from .schema import CERTIFICATE_SCHEMA_ID, SCHEMA, validate_certificate
from .writer import CERTIFICATE_NAME, CertificateRefused, write_certificate

__all__ = [
    "CERTIFICATE_NAME", "CERTIFICATE_SCHEMA_ID", "CertificateRefused", "Found", "SCHEMA", "scan",
    "validate_certificate", "write_certificate",
]
