"""Project YOLO instance contours onto the decoded media coordinate frame."""

from importlib import import_module

from hodos.detection_types import InstanceRaster


def mask_raster(
    mask, width: int, height: int, padding: tuple[float, float] | None = None
) -> InstanceRaster:
    """Encode the unpadded prediction grid before contour extraction."""
    np = import_module("numpy")
    h, w = mask.shape
    gain = min(h / height, w / width)
    dx, dy = padding if padding is not None else ((w - width * gain) / 2, (h - height * gain) / 2)
    left, top = max(0, round(dx - 0.1)), max(0, round(dy - 0.1))
    right = max(left + 1, w - max(0, round(dx + 0.1)))
    bottom = max(top + 1, h - max(0, round(dy + 0.1)))
    cropped = np.asarray(mask[top:bottom, left:right], dtype=bool)
    flat = cropped.ravel()
    boundaries = np.flatnonzero(flat[1:] != flat[:-1]) + 1
    counts = np.diff(np.concatenate(([0], boundaries, [flat.size]))).tolist()
    if flat[0]:
        counts.insert(0, 0)
    return InstanceRaster(width=right - left, height=bottom - top, counts=counts)


def decode_raster(raster: InstanceRaster):
    np = import_module("numpy")
    return (
        np.repeat(np.arange(len(raster.counts)) % 2, raster.counts)
        .reshape(raster.height, raster.width)
        .astype("uint8")
    )


def mask_contours(mask, width: int, height: int) -> list[list[tuple[float, float]]]:
    cv = import_module("cv2")
    np = import_module("numpy")
    ops = import_module("ultralytics.utils.ops")
    contours, _ = cv.findContours(mask.astype("uint8"), cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
    output = []
    for contour in sorted(contours, key=cv.contourArea, reverse=True):
        if cv.contourArea(contour) < 1:
            continue
        ring = cv.approxPolyDP(contour, 0.6, True).reshape(-1, 2).astype(np.float32)
        restored = ops.scale_coords(mask.shape, ring, (height, width))
        if len({(float(x), float(y)) for x, y in restored}) >= 3:
            output.append([(round(float(x), 3), round(float(y), 3)) for x, y in restored])
    return output
