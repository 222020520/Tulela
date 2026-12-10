from pathlib import Path

import pytest

from tulela.config import Settings
from tulela.transport import (
    generate_tls_identity,
    is_loopback_address,
    remote_request_is_allowed,
    tls_server_options,
)


def test_loopback_bind_does_not_require_tls() -> None:
    assert tls_server_options(Settings(host="127.0.0.1")) == {}
    assert is_loopback_address("localhost")
    assert is_loopback_address("::1")


def test_remote_bind_requires_both_existing_tls_files(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="disabled without TLS"):
        tls_server_options(Settings(host="0.0.0.0"))

    cert = tmp_path / "host.crt"
    key = tmp_path / "host.key"
    cert.write_text("certificate", encoding="utf-8")
    key.write_text("private-key", encoding="utf-8")
    options = tls_server_options(
        Settings(host="0.0.0.0", tls_certfile=str(cert), tls_keyfile=str(key))
    )
    assert options == {"ssl_certfile": str(cert), "ssl_keyfile": str(key)}


def test_tls_files_must_be_configured_as_a_pair(tmp_path: Path) -> None:
    cert = tmp_path / "host.crt"
    cert.write_text("certificate", encoding="utf-8")
    with pytest.raises(RuntimeError, match="must be set together"):
        tls_server_options(Settings(host="127.0.0.1", tls_certfile=str(cert)))


def test_generate_tls_identity_and_fingerprint(tmp_path: Path) -> None:
    cert = tmp_path / "tls" / "host.crt"
    key = tmp_path / "tls" / "host.key"
    fingerprint = generate_tls_identity(cert, key, hostnames=["192.168.1.25"])
    assert cert.is_file()
    assert key.is_file()
    assert len(fingerprint.split(":")) == 32
    with pytest.raises(FileExistsError, match="already exists"):
        generate_tls_identity(cert, key)


def test_remote_allowlist_only_exposes_pairing_and_device_self_check() -> None:
    prefix = "/api/v1"
    assert remote_request_is_allowed("POST", f"{prefix}/devices/pairing-requests", prefix)
    assert remote_request_is_allowed(
        "POST",
        f"{prefix}/devices/pairing-requests/123e4567-e89b-12d3-a456-426614174000/redeem",
        prefix,
    )
    assert remote_request_is_allowed("GET", f"{prefix}/devices/me", prefix)
    assert not remote_request_is_allowed("GET", f"{prefix}/memory", prefix)
    assert not remote_request_is_allowed("POST", f"{prefix}/tools/execute", prefix)
    assert not remote_request_is_allowed("GET", f"{prefix}/devices", prefix)
