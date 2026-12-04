from importlib.util import find_spec

import pytest
from PIL import Image

from hodos.semantic_data import IGNORE, SUPPORTED, UNSUPPORTED, semantic_mask
from hodos.semantic_refinement import confusion, surface_geometry


def test_source_mapping_preserves_narrow_sidewalk_and_ignores_unsupported_labels():
    source = Image.frombytes("L", (5, 2), bytes([7, 7, 8, 14, 255] * 2))
    mapped = semantic_mask(source, source.size)
    assert mapped.tobytes() == bytes([0, 0, 1, IGNORE, IGNORE] * 2)
    assert SUPPORTED[:2] == ("road", "sidewalk")
    assert {"crosswalk", "curb", "barrier"} <= set(UNSUPPORTED)
    with pytest.raises(ValueError, match="aligned"):
        semantic_mask(source, (2, 5))


@pytest.mark.skipif(find_spec("cv2") is None, reason="requires the training environment")
def test_void_safe_boundaries_and_narrow_surface_confusion():
    import numpy as np

    truth = np.full((20, 24), IGNORE, dtype="uint8")
    truth[:, 6:10] = 0
    truth[:, 10:13] = 1
    truth[:, 13:19] = 0
    estimated = truth.copy()
    estimated[3:6, 10:13] = 0
    estimated[truth == IGNORE] = 1
    matrix = confusion(truth, estimated, truth != IGNORE)
    assert matrix[1, 0] == 9
    assert matrix.sum() == 260
    metrics = surface_geometry(truth, truth, 1)
    assert metrics["small"] == [60, 60]
    assert metrics["narrow"] == [60, 60]
    hit_p, denom_p, hit_r, denom_r = metrics["boundary"]
    assert hit_p == denom_p == hit_r == denom_r == 40
    inverse = surface_geometry(truth, estimated, 1)
    assert inverse["interface"] == [9, 60]
    assert inverse["interior"] == [0, 0]
