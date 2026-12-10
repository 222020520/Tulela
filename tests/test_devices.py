"""Tests for secure device pairing and revocation."""

import sqlite3

import pytest

from tulela.core.devices import DevicePairingError, DeviceStore


def test_pairing_requires_host_approval_and_issues_one_time_token(tmp_path) -> None:
    store = DeviceStore(tmp_path / "devices.sqlite3")
    code = store.create_pairing_code("host-user")
    claim = store.claim_pairing(
        code["code"], name="My Android", platform="android", client_device_id="android-install-01"
    )
    with pytest.raises(DevicePairingError, match="awaiting Windows approval"):
        store.redeem_pairing(claim["request_id"], claim["poll_secret"])

    approved = store.approve_pairing("host-user", claim["request_id"])
    assert approved["status"] == "approved"
    redeemed = store.redeem_pairing(claim["request_id"], claim["poll_secret"])
    assert redeemed["status"] == "active"
    assert store.authenticate_device(redeemed["device_token"])["id"] == redeemed["device_id"]
    with pytest.raises(DevicePairingError, match="no longer redeemable"):
        store.redeem_pairing(claim["request_id"], claim["poll_secret"])


def test_pairing_code_is_single_use_and_scoped_to_host(tmp_path) -> None:
    store = DeviceStore(tmp_path / "devices.sqlite3")
    code = store.create_pairing_code("owner-a")
    claim = store.claim_pairing(
        code["code"], name="Phone", platform="android", client_device_id="phone-1"
    )
    with pytest.raises(DevicePairingError, match="already used"):
        store.claim_pairing(
            code["code"], name="Second phone", platform="android", client_device_id="phone-2"
        )
    with pytest.raises(DevicePairingError, match="not found"):
        store.approve_pairing("owner-b", claim["request_id"])


def test_device_revocation_invalidates_token_and_hides_credentials(tmp_path) -> None:
    store = DeviceStore(tmp_path / "devices.sqlite3")
    code = store.create_pairing_code("host-user")
    claim = store.claim_pairing(
        code["code"], name="Phone", platform="android", client_device_id="phone-1"
    )
    store.approve_pairing("host-user", claim["request_id"])
    device = store.redeem_pairing(claim["request_id"], claim["poll_secret"])
    listed = store.list_devices("host-user")
    assert listed[0]["id"] == device["device_id"]
    assert "token_hash" not in listed[0]
    assert store.revoke_device("host-user", device["device_id"]) is True
    assert store.authenticate_device(device["device_token"]) is None
    assert store.revoke_device("host-user", device["device_id"]) is False


def test_device_store_persists_only_hashes_of_secrets(tmp_path) -> None:
    database = tmp_path / "devices.sqlite3"
    store = DeviceStore(database)
    code = store.create_pairing_code("host-user")
    claim = store.claim_pairing(
        code["code"], name="Phone", platform="android", client_device_id="phone-1"
    )
    with sqlite3.connect(database) as connection:
        stored_code = connection.execute(
            "SELECT code_hash FROM pairing_codes WHERE id = ?", (code["id"],)
        ).fetchone()[0]
        stored_poll_secret = connection.execute(
            "SELECT poll_secret_hash FROM pairing_requests WHERE id = ?",
            (claim["request_id"],),
        ).fetchone()[0]
    assert code["code"] not in stored_code
    assert claim["poll_secret"] not in stored_poll_secret


def test_device_pairing_validates_input_and_lifetime(tmp_path) -> None:
    store = DeviceStore(tmp_path / "devices.sqlite3")
    with pytest.raises(ValueError, match="60 to 900"):
        store.create_pairing_code("host-user", ttl_seconds=30)
    code = store.create_pairing_code("host-user")
    with pytest.raises(ValueError, match="Unsupported"):
        store.claim_pairing(
            code["code"], name="Phone", platform="unknown", client_device_id="phone-1"
        )
