"""TLS identity generation and safe LAN transport configuration."""

import argparse
import ipaddress
import os
import re
import socket
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def is_loopback_address(host: str) -> bool:
    """Return whether a bind or client address is loopback-only."""
    if host.strip().lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip()).is_loopback
    except ValueError:
        return False



def remote_request_is_allowed(method: str, path: str, api_prefix: str) -> bool:
    """Restrict LAN clients to the pairing and device-self-check surface."""
    if method == "GET" and path == "/health":
        return True
    if method == "GET" and path == f"{api_prefix}/devices/me":
        return True
    if method == "POST" and path == f"{api_prefix}/devices/pairing-requests":
        return True
    if method == "POST" and re.fullmatch(
        rf"{re.escape(api_prefix)}/devices/pairing-requests/[0-9a-fA-F-]+/redeem",
        path,
    ):
        return True
    return False


def tls_server_options(settings: object) -> dict[str, str]:
    """Validate bind safety and return Uvicorn TLS options."""
    host = str(getattr(settings, "host"))
    certfile = str(getattr(settings, "tls_certfile", "") or "").strip()
    keyfile = str(getattr(settings, "tls_keyfile", "") or "").strip()

    if bool(certfile) != bool(keyfile):
        raise RuntimeError("TULELA_TLS_CERTFILE and TULELA_TLS_KEYFILE must be set together.")

    if not is_loopback_address(host) and not (certfile and keyfile):
        raise RuntimeError(
            "Network binding is disabled without TLS. Generate a host certificate, "
            "then configure TULELA_TLS_CERTFILE and TULELA_TLS_KEYFILE."
        )

    if not certfile:
        return {}

    certificate = Path(certfile).expanduser()
    private_key = Path(keyfile).expanduser()
    if not certificate.is_file() or not private_key.is_file():
        raise FileNotFoundError("Configured TULELA TLS certificate or private key was not found.")

    return {"ssl_certfile": str(certificate), "ssl_keyfile": str(private_key)}


def generate_tls_identity(
    certificate_path: str | Path,
    private_key_path: str | Path,
    *,
    hostnames: list[str] | None = None,
    overwrite: bool = False,
) -> str:
    """Create a self-signed ECDSA host certificate and return its SHA-256 fingerprint."""
    cert_path = Path(certificate_path).expanduser()
    key_path = Path(private_key_path).expanduser()
    if not overwrite and (cert_path.exists() or key_path.exists()):
        raise FileExistsError("A TLS identity already exists; use --force to replace it.")

    cert_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.parent.mkdir(parents=True, exist_ok=True)

    names = {"localhost", socket.gethostname()}
    names.update(name.strip() for name in (hostnames or []) if name.strip())
    san_entries: list[x509.GeneralName] = []
    for name in sorted(names):
        try:
            san_entries.append(x509.IPAddress(ipaddress.ip_address(name)))
        except ValueError:
            san_entries.append(x509.DNSName(name))

    private_key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TULELA Local Host")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=397))
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(private_key, hashes.SHA256())
    )

    key_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    cert_bytes = certificate.public_bytes(serialization.Encoding.PEM)
    key_path.write_bytes(key_bytes)
    cert_path.write_bytes(cert_bytes)
    if os.name != "nt":
        key_path.chmod(0o600)
    return certificate.fingerprint(hashes.SHA256()).hex(":")


def main() -> None:
    """Generate a TLS identity for a TULELA Windows host."""
    parser = argparse.ArgumentParser(description="Generate a self-signed TULELA host certificate.")
    parser.add_argument("--cert", default=".tulela/tls/host.crt")
    parser.add_argument("--key", default=".tulela/tls/host.key")
    parser.add_argument(
        "--host",
        action="append",
        default=[],
        help="DNS name or LAN IP address to include in the certificate (repeatable).",
    )
    parser.add_argument("--force", action="store_true", help="Replace an existing TLS identity.")
    args = parser.parse_args()
    fingerprint = generate_tls_identity(
        args.cert, args.key, hostnames=args.host, overwrite=args.force
    )
    print(f"Certificate: {Path(args.cert).resolve()}")
    print(f"Private key: {Path(args.key).resolve()}")
    print(f"SHA-256 fingerprint: {fingerprint}")
    print("Keep the private key on the Windows host. Share only the certificate fingerprint.")


if __name__ == "__main__":
    main()
