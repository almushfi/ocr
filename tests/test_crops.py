from pathlib import Path

from PIL import Image

from sera_ocr.annotation.crops import polygon_crop


def test_polygon_crop_uses_canonical_bounds_and_is_reproducible(tmp_path: Path):
    source = tmp_path / "page.png"
    Image.new("RGB", (100, 80), "black").save(source)
    content, digest = polygon_crop(source, [[10, 20], [40, 20], [40, 50], [10, 50]])
    output = tmp_path / "crop.png"
    output.write_bytes(content)
    with Image.open(output) as image:
        assert image.size == (30, 30)
    assert len(digest) == 64
    assert polygon_crop(source, [[10, 20], [40, 20], [40, 50], [10, 50]])[1] == digest
