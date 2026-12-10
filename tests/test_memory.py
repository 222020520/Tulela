from tulela.core.memory import MemoryStore


def test_memory_store_persists_and_searches(tmp_path) -> None:
    database = tmp_path / "tulela.sqlite3"
    store = MemoryStore(database)
    created = store.remember("User prefers local-first AI", ["architecture", "local"])
    reopened = MemoryStore(database)

    assert created["content"] == "User prefers local-first AI"
    assert created["tags"] == ["architecture", "local"]
    assert reopened.search("local")[0]["id"] == created["id"]


def test_memory_store_rejects_empty_content(tmp_path) -> None:
    store = MemoryStore(tmp_path / "tulela.sqlite3")
    try:
        store.remember("   ")
    except ValueError as exc:
        assert "cannot be empty" in str(exc)
    else:
        raise AssertionError("Expected empty memory to be rejected")


def test_memory_store_limits_results(tmp_path) -> None:
    store = MemoryStore(tmp_path / "tulela.sqlite3")
    for index in range(3):
        store.remember(f"Memory {index}")
    assert len(store.list_memories(2)) == 2
