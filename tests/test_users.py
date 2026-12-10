"""Tests for local user storage and password verification."""

import sqlite3

import pytest

from tulela.core.users import UserAlreadyExistsError, UserStore


def test_user_password_is_hashed_and_credentials_authenticate(tmp_path) -> None:
    database = tmp_path / "users.sqlite3"
    store = UserStore(database)
    password = "a-long-test-password-42"
    created = store.create_user("Tulela.Admin", password)

    assert created["username"] == "tulela.admin"
    assert "password" not in created
    assert store.authenticate("TULELA.ADMIN", password)["id"] == created["id"]
    assert store.authenticate("tulela.admin", "incorrect-password") is None

    with sqlite3.connect(database) as connection:
        stored_hash = connection.execute(
            "SELECT password_hash FROM users WHERE username = ?",
            ("tulela.admin",),
        ).fetchone()[0]

    assert password not in stored_hash
    assert stored_hash.startswith("scrypt$")


def test_user_store_rejects_duplicate_normalized_username(tmp_path) -> None:
    store = UserStore(tmp_path / "users.sqlite3")
    store.create_user("Operator", "first-password-long-enough")

    with pytest.raises(UserAlreadyExistsError, match="already registered"):
        store.create_user(" operator ", "another-password-long-enough")


@pytest.mark.parametrize(
    "username",
    ["ab", "has spaces", "invalid/name", ""],
)
def test_user_store_rejects_invalid_usernames(tmp_path, username) -> None:
    store = UserStore(tmp_path / "users.sqlite3")

    with pytest.raises(ValueError, match="Username"):
        store.create_user(username, "a-valid-password-long-enough")


@pytest.mark.parametrize("password", ["short", "", "x" * 257])
def test_user_store_rejects_weak_or_oversized_passwords(tmp_path, password) -> None:
    store = UserStore(tmp_path / "users.sqlite3")

    with pytest.raises(ValueError, match="Password"):
        store.create_user("operator", password)


def test_user_records_persist_without_exposing_hashes(tmp_path) -> None:
    database = tmp_path / "users.sqlite3"
    first = UserStore(database)
    created = first.create_user("operator", "a-long-password-for-tests")

    reopened = UserStore(database)
    assert reopened.get_user("operator") == created
    assert "password_hash" not in reopened.get_user("operator")
