import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

import fitz
from PIL import Image, UnidentifiedImageError

from sera_ocr.config import Settings


class UploadValidationError(ValueError):
    pass


@dataclass(frozen=True)
class PageData:
    number: int
    width: int
    height: int
    extension: str
    content: bytes
    sha256: str


@dataclass(frozen=True)
class ValidatedUpload:
    filename: str
    media_type: str
    extension: str
    content: bytes
    sha256: str
    pages: tuple[PageData, ...]


def _safe_filename(filename: str | None) -> str:
    if not filename:
        raise UploadValidationError("filename is required")
    name = Path(filename.replace("\\", "/")).name.strip()
    if not name or name in {".", ".."} or len(name) > 255:
        raise UploadValidationError("invalid filename")
    return name


def validate_upload(filename: str | None, content: bytes, settings: Settings) -> ValidatedUpload:
    safe_name = _safe_filename(filename)
    if not content:
        raise UploadValidationError("empty file")
    if len(content) > settings.max_upload_bytes:
        raise UploadValidationError("file exceeds configured size limit")

    if content.startswith(b"%PDF-"):
        return _validate_pdf(safe_name, content, settings)
    return _validate_image(safe_name, content, settings)


def _validate_image(filename: str, content: bytes, settings: Settings) -> ValidatedUpload:
    try:
        with Image.open(io.BytesIO(content)) as image:
            image.verify()
        with Image.open(io.BytesIO(content)) as image:
            width, height = image.size
            image_format = (image.format or "").upper()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise UploadValidationError("unsupported or corrupt image") from exc
    if width * height > settings.max_image_pixels:
        raise UploadValidationError("image exceeds configured pixel limit")
    formats = {"JPEG": ("image/jpeg", "jpg"), "PNG": ("image/png", "png"), "TIFF": ("image/tiff", "tiff")}
    if image_format not in formats:
        raise UploadValidationError("supported image formats are JPEG, PNG, and TIFF")
    media_type, extension = formats[image_format]
    digest = hashlib.sha256(content).hexdigest()
    page = PageData(1, width, height, extension, content, digest)
    return ValidatedUpload(filename, media_type, extension, content, digest, (page,))


def _validate_pdf(filename: str, content: bytes, settings: Settings) -> ValidatedUpload:
    try:
        document = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise UploadValidationError("corrupt PDF") from exc
    try:
        if document.needs_pass:
            raise UploadValidationError("password-protected PDFs are not supported")
        if document.page_count < 1 or document.page_count > settings.max_pdf_pages:
            raise UploadValidationError("PDF page count exceeds configured limit")
        scale = settings.pdf_render_dpi / 72
        pages: list[PageData] = []
        for index, page in enumerate(document):
            pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            if pixmap.width * pixmap.height > settings.max_image_pixels:
                raise UploadValidationError("rendered PDF page exceeds configured pixel limit")
            rendered = pixmap.tobytes("png")
            pages.append(
                PageData(index + 1, pixmap.width, pixmap.height, "png", rendered, hashlib.sha256(rendered).hexdigest())
            )
    finally:
        document.close()
    return ValidatedUpload(filename, "application/pdf", "pdf", content, hashlib.sha256(content).hexdigest(), tuple(pages))
