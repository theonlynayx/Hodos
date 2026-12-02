"""SegFormer B0 model and compact indexed semantic outputs."""

import base64
import io
from importlib import import_module

from PIL import Image

from hodos.semantic_data import IGNORE, NAMES, SUPPORTED

PALETTE = (
    (128, 64, 128),
    (244, 35, 232),
    (70, 70, 70),
    (102, 102, 156),
    (190, 153, 153),
    (153, 153, 153),
    (250, 170, 30),
    (220, 220, 0),
    (107, 142, 35),
    (152, 251, 152),
    (70, 130, 180),
    (220, 20, 60),
    (255, 0, 0),
    (0, 0, 142),
    (0, 0, 70),
    (0, 60, 100),
    (0, 80, 100),
    (0, 0, 230),
    (119, 11, 32),
)


def make_model():
    vendor = import_module("transformers")
    configuration = vendor.SegformerConfig(
        num_labels=len(SUPPORTED),
        semantic_loss_ignore_index=IGNORE,
        id2label=dict(enumerate(SUPPORTED)),
        label2id={name: index for index, name in enumerate(SUPPORTED)},
    )
    return vendor.SegformerForSemanticSegmentation(configuration)


def image_tensor(torch, image: Image.Image, size: tuple[int, int]):
    np = import_module("numpy")
    pixels = np.array(image.convert("RGB").resize(size, Image.Resampling.BILINEAR))
    rgb = torch.from_numpy(pixels).permute(2, 0, 1).float() / 255
    mean = torch.tensor([0.485, 0.456, 0.406])[:, None, None]
    std = torch.tensor([0.229, 0.224, 0.225])[:, None, None]
    return (rgb - mean) / std


def encode_semantic(values, grid: tuple[int, int], selected: set[int]) -> dict:
    np = import_module("numpy")
    visible = {index for index, name in enumerate(SUPPORTED) if NAMES.index(name) in selected}
    values = np.array(values, dtype=np.uint8, copy=True)
    if selected:
        values[~np.isin(values, list(visible))] = IGNORE
    palette = [color for rgb in PALETTE for color in rgb]
    image = Image.frombytes("P", grid, values.tobytes())
    image.putpalette(palette + [0] * (768 - len(palette)))
    output = io.BytesIO()
    image.save(output, format="PNG", transparency=IGNORE, optimize=True)
    present = set(int(value) for value in np.unique(values))
    return {
        "encoding": "indexed-png-base64",
        "width": grid[0],
        "height": grid[1],
        "data": base64.b64encode(output.getvalue()).decode("ascii"),
        "observed_canonical_ids": [
            NAMES.index(SUPPORTED[i]) for i in sorted(present) if i != IGNORE
        ],
    }


def semantic_predictor(weights, device: str, selected: list[int]):
    torch = import_module("torch")
    torch.set_num_threads(min(torch.get_num_threads(), 4))
    model = make_model()
    checkpoint = torch.load(weights, map_location="cpu", weights_only=True)
    if checkpoint["architecture"] != "segformer-b0" or checkpoint["classes"] != list(SUPPORTED):
        raise ValueError("Semantic checkpoint has incompatible classes or architecture")
    model.load_state_dict(checkpoint["model"], strict=True)
    model.to(device).eval()
    shape = tuple(checkpoint["input_size"])
    visible = set(selected)
    np = import_module("numpy")

    def predict(image):
        if not isinstance(image, Image.Image):
            image = Image.fromarray(np.ascontiguousarray(image[..., ::-1]))
        with torch.inference_mode():
            scores = model(pixel_values=image_tensor(torch, image, shape)[None].to(device)).logits
            raw = scores.argmax(1)[0].to("cpu", dtype=torch.uint8).numpy()
        return encode_semantic(raw, (raw.shape[1], raw.shape[0]), visible)

    information = {
        "torch": str(torch.__version__),
        "transformers": import_module("transformers").__version__,
        "device": "cuda" if device.startswith("cuda") else "cpu",
    }
    if device.startswith("cuda"):
        information.update({"cuda": str(torch.version.cuda), "gpu": torch.cuda.get_device_name(0)})
    return predict, information
