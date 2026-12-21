import hashlib
import io
import math
from pathlib import Path

from PIL import Image, ImageDraw


def polygon_crop(image_path: Path, polygon: list[list[float]]) -> tuple[bytes, str]:
    with Image.open(image_path) as source:
        image = source.convert("RGB")
        left = max(0, math.floor(min(point[0] for point in polygon)))
        top = max(0, math.floor(min(point[1] for point in polygon)))
        right = min(image.width, math.ceil(max(point[0] for point in polygon)))
        bottom = min(image.height, math.ceil(max(point[1] for point in polygon)))
        if right <= left or bottom <= top:
            raise ValueError("polygon crop has no pixels")
        cropped = image.crop((left, top, right, bottom))
        mask = Image.new("L", cropped.size, 0)
        ImageDraw.Draw(mask).polygon([(point[0] - left, point[1] - top) for point in polygon], fill=255)
        background = Image.new("RGB", cropped.size, "white")
        background.paste(cropped, mask=mask)
        stream = io.BytesIO()
        background.save(stream, format="PNG", optimize=True)
    content = stream.getvalue()
    return content, hashlib.sha256(content).hexdigest()
