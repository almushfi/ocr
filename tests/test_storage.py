from pathlib import Path

import pytest

from sera_ocr.storage.local import LocalStorage, StorageError


def test_storage_writes_atomically_and_rejects_overwrite(tmp_path: Path):
    storage = LocalStorage(tmp_path)
    key, digest = storage.write_bytes("documents/id/source.png", b"content")
    assert key == "documents/id/source.png"
    assert storage.read_bytes(key) == b"content"
    assert len(digest) == 64
    with pytest.raises(StorageError, match="exists"):
        storage.write_bytes(key, b"replacement")


@pytest.mark.parametrize("key", ["../secret", "/absolute", "documents/../../secret"])
def test_storage_rejects_path_traversal(tmp_path: Path, key: str):
    with pytest.raises(StorageError):
        LocalStorage(tmp_path).write_bytes(key, b"content")
