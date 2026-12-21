from dataclasses import dataclass


class CoordinateError(ValueError):
    pass


@dataclass(frozen=True)
class PageGeometry:
    width: float
    height: float
    rotation: int = 0

    def validate(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise CoordinateError("page dimensions must be positive")
        if self.rotation not in {0, 90, 180, 270}:
            raise CoordinateError("rotation must be 0, 90, 180, or 270")


def validate_polygon(polygon: list[list[float]], geometry: PageGeometry) -> list[list[float]]:
    geometry.validate()
    if len(polygon) < 3:
        raise CoordinateError("polygon must contain at least three points")
    normalized: list[list[float]] = []
    for point in polygon:
        if len(point) != 2 or not all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in point):
            raise CoordinateError("polygon points must contain two finite numbers")
        x, y = float(point[0]), float(point[1])
        if not (0 <= x <= geometry.width and 0 <= y <= geometry.height):
            raise CoordinateError("polygon lies outside canonical page bounds")
        normalized.append([x, y])
    area = abs(sum(normalized[i][0] * normalized[(i + 1) % len(normalized)][1] - normalized[(i + 1) % len(normalized)][0] * normalized[i][1] for i in range(len(normalized))) / 2)
    if area < 1:
        raise CoordinateError("polygon area is too small")
    return normalized


def canonical_to_display(x: float, y: float, geometry: PageGeometry, display_width: float, display_height: float) -> tuple[float, float]:
    geometry.validate()
    if display_width <= 0 or display_height <= 0:
        raise CoordinateError("display dimensions must be positive")
    if geometry.rotation == 0:
        rx, ry, rw, rh = x, y, geometry.width, geometry.height
    elif geometry.rotation == 90:
        rx, ry, rw, rh = geometry.height - y, x, geometry.height, geometry.width
    elif geometry.rotation == 180:
        rx, ry, rw, rh = geometry.width - x, geometry.height - y, geometry.width, geometry.height
    else:
        rx, ry, rw, rh = y, geometry.width - x, geometry.height, geometry.width
    return rx * display_width / rw, ry * display_height / rh


def display_to_canonical(x: float, y: float, geometry: PageGeometry, display_width: float, display_height: float) -> tuple[float, float]:
    geometry.validate()
    if display_width <= 0 or display_height <= 0:
        raise CoordinateError("display dimensions must be positive")
    rw, rh = (geometry.width, geometry.height) if geometry.rotation in {0, 180} else (geometry.height, geometry.width)
    rx, ry = x * rw / display_width, y * rh / display_height
    if geometry.rotation == 0:
        return rx, ry
    if geometry.rotation == 90:
        return ry, geometry.height - rx
    if geometry.rotation == 180:
        return geometry.width - rx, geometry.height - ry
    return geometry.width - ry, rx
