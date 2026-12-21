import io

import fitz
import pytest
from PIL import Image

from sera_ocr.application.uploads import UploadValidationError, validate_upload


def image_bytes(size=(20, 10), format="PNG") -> bytes:
    stream = io.BytesIO()
    Image.new("RGB", size, "white").save(stream, format=format)
    return stream.getvalue()


def test_validates_image_by_content(settings):
    result = validate_upload("fake.exe", image_bytes(), settings)
    assert result.media_type == "image/png"
    assert result.pages[0].width == 20


def test_renders_multi_page_pdf(settings):
    document = fitz.open()
    document.new_page(width=100, height=200)
    document.new_page(width=120, height=220)
    content = document.tobytes()
    document.close()
    result = validate_upload("pages.pdf", content, settings)
    assert result.media_type == "application/pdf"
    assert len(result.pages) == 2
    assert all(page.content.startswith(b"\x89PNG") for page in result.pages)


def test_rejects_oversized_or_corrupt_file(settings):
    with pytest.raises(UploadValidationError, match="size"):
        validate_upload("huge.png", b"x" * (settings.max_upload_bytes + 1), settings)
    with pytest.raises(UploadValidationError, match="corrupt"):
        validate_upload("bad.png", b"not an image", settings)


def test_rejects_filename_traversal_but_keeps_basename(settings):
    result = validate_upload("../../safe.png", image_bytes(), settings)
    assert result.filename == "safe.png"
