import hashlib
import os
import tempfile
from pathlib import Path, PurePosixPath


class StorageError(ValueError):
    pass


class LocalStorage:
    def __init__(self, root: Path, *, fsync: bool = True):
        self.root = root.resolve()
        self.fsync = fsync
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        if not isinstance(key, str) or not key or "\\" in key or ":" in key or any(ord(char) < 32 for char in key):
            raise StorageError("invalid storage key")
        normalized = PurePosixPath(key)
        if normalized.is_absolute() or ".." in normalized.parts or not normalized.parts or any(part in {"", "."} for part in normalized.parts):
            raise StorageError("invalid storage key")
        path = self.root.joinpath(*normalized.parts).resolve()
        if not path.is_relative_to(self.root):
            raise StorageError("storage key escapes configured root")
        return path

    def write_bytes(self, key: str, data: bytes, *, overwrite: bool = False) -> tuple[str, str]:
        destination = self._resolve(key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists() and not overwrite:
            raise StorageError("object already exists")
        handle, temporary = tempfile.mkstemp(prefix=".upload-", dir=destination.parent)
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(data)
                stream.flush()
                if self.fsync:
                    os.fsync(stream.fileno())
            os.replace(temporary, destination)
        except Exception:
            Path(temporary).unlink(missing_ok=True)
            raise
        return key, hashlib.sha256(data).hexdigest()

    def read_bytes(self, key: str) -> bytes:
        return self._resolve(key).read_bytes()

    def path_for(self, key: str) -> Path:
        path = self._resolve(key)
        if not path.is_file():
            raise FileNotFoundError(key)
        return path
