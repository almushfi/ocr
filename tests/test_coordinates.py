import pytest

from sera_ocr.annotation.coordinates import CoordinateError, PageGeometry, canonical_to_display, display_to_canonical, validate_polygon


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("display", [(1000, 500), (333, 777)])
def test_coordinate_round_trip_is_zoom_resize_and_rotation_independent(rotation, display):
    geometry = PageGeometry(800, 600, rotation)
    shown = canonical_to_display(123.5, 456.25, geometry, *display)
    canonical = display_to_canonical(*shown, geometry, *display)
    assert canonical == pytest.approx((123.5, 456.25))


def test_polygon_validation_rejects_outside_and_degenerate_regions():
    geometry = PageGeometry(100, 50)
    assert validate_polygon([[0, 0], [10, 0], [10, 10], [0, 10]], geometry)[2] == [10.0, 10.0]
    with pytest.raises(CoordinateError, match="outside"):
        validate_polygon([[0, 0], [101, 0], [10, 10]], geometry)
    with pytest.raises(CoordinateError, match="area"):
        validate_polygon([[0, 0], [1, 0], [2, 0]], geometry)
