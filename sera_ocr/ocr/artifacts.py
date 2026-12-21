import hashlib
from pathlib import Path


REQUIRED_FILES = ("inference.json", "inference.pdiparams", "inference.yml")


class ModelArtifactError(ValueError):
    pass


def validate_model_directory(path: Path) -> str:
    resolved = path.expanduser().resolve()
    if not resolved.is_dir():
        raise ModelArtifactError(f"model directory does not exist: {resolved}")
    digest = hashlib.sha256()
    for name in REQUIRED_FILES:
        artifact = resolved / name
        if not artifact.is_file() or artifact.stat().st_size == 0:
            raise ModelArtifactError(f"required model artifact is missing or empty: {name}")
        digest.update(name.encode("utf-8"))
        with artifact.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
    return digest.hexdigest()
