"""Project YOLO instance contours onto the decoded media coordinate frame."""

from importlib import import_module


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
