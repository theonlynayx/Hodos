from zipfile import ZipFile

import cv2
import numpy as np
import pytest
from pydantic import ValidationError

from hodos.detection_types import Detection, InstanceRaster
from hodos.instance_masks import decode_raster, mask_raster
from hodos.mask_quality import boundary_f1, cocoruns, compare_samples, rendered, topology
from hodos.segmentation_refinement import KITTI_CLASSES, kitti_samples


def test_raster_preserves_holes_tiny_components_and_unrelated_overlap():
    first = np.zeros((20, 20), dtype="uint8")
    first[2:11, 2:11] = 1
    first[5:8, 5:8] = 0
    first[16, 16] = 1
    second = np.zeros_like(first)
    second[6:11, 7:17] = 1
    rasters = [mask_raster(mask, 20, 20).model_dump() for mask in (first, second)]
    restored = [rendered(raw, (20, 20)) for raw in rasters]
    assert np.array_equal(restored[0], first)
    assert np.array_equal(restored[1], second)
    assert topology(restored[0]) == (2, 1)
    assert topology(restored[1]) == (1, 0)
    assert int((restored[0] & restored[1]).sum()) == int((first & second).sum()) > 0


def test_portrait_padding_is_cropped_and_rle_syntax_is_validated():
    grid = np.zeros((12, 12), dtype="uint8")
    grid[3, 4] = 1
    result = mask_raster(grid, 4, 12)
    assert (result.width, result.height) == (4, 12)
    assert decode_raster(result)[3, 0] == 1
    assert int(decode_raster(result).sum()) == 1
    with pytest.raises(ValidationError):
        InstanceRaster(width=2, height=2, counts=[3])
    with pytest.raises(ValidationError):
        InstanceRaster(width=2, height=2, counts=[1, 0, 3])


def test_boundary_tolerance_and_geometry_failure_after_box_match():
    target = np.zeros((32, 32), dtype="uint8")
    target[8:20, 8:20] = 1
    assert boundary_f1(np.roll(target, 2, axis=1), target) == 1
    shifted = boundary_f1(np.roll(target, 3, axis=1), target)
    assert shifted is not None and shifted < 1
    box = [8, 8, 20, 20]
    missed = np.zeros_like(target)
    missed[8, 8] = 1
    report = compare_samples(
        [("fixture", [(0, box, target, False)], [(0, 0.7, box, missed)])], ["person"]
    )
    person = report["classes"]["person"]
    assert person["instance_outcomes"]["geometry_misses"] == 1
    assert person["box_sizes"]["small"]["recall"] == 1
    assert person["sizes"]["small"]["recall"] == 0


def test_source_rle_deltas_and_legacy_detection_payload():
    assert cocoruns("0211") == [0, 2, 1, 3]
    payload = {
        "canonical_id": 9,
        "model_class_id": 6,
        "label": "person",
        "confidence": 0.75,
        "box": {"x1": 0, "y1": 0, "x2": 2, "y2": 2},
        "mask": [[[0, 0], [1, 0], [0, 1]]],
    }
    restored = Detection.model_validate(payload)
    assert restored.mask_raster is None
    assert "mask_raster" not in restored.model_dump()


def test_kitti_packed_labels_keep_same_class_group_and_instance_distinct(tmp_path):
    semantic = np.full((4, 4), 7, dtype="uint8")
    semantic[0, :2] = 24
    instances = semantic.astype("uint16") << 8
    instances[0, 1] += 1
    archive_path = tmp_path / "kitti.zip"
    with ZipFile(archive_path, "w") as archive:
        for layer, image in (("instance", instances), ("semantic", semantic)):
            success, encoded = cv2.imencode(".png", image)
            assert success
            archive.writestr(f"training/{layer}/sample.png", encoded.tobytes())
    with ZipFile(archive_path) as archive:
        [(_, labels, _)] = list(
            kitti_samples(
                archive,
                [{"id": "sample", "height": 4, "width": 4}],
                {"sample": []},
                list(KITTI_CLASSES.values()),
            )
        )
    assert [(category, box, ignore) for category, box, _, ignore in labels] == [
        (0, [0, 0, 1, 1], True),
        (0, [1, 0, 2, 1], False),
    ]
