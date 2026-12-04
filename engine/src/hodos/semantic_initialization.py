"""Convert the verified NVIDIA ImageNet encoder into a tensor-only Hodos artifact."""

from hashlib import sha256 as hash_bytes
from importlib import import_module
from pathlib import Path

from hodos.research import sha256, verify_hash, workspace, write_json
from hodos.semantic import make_model

REVISION = "80983a413c30d36a39c20203974ae7807835e2b4"
SOURCE = f"https://huggingface.co/nvidia/mit-b0/resolve/{REVISION}"
SOURCE_SHA256 = "4af8348c2a802bf76115d34797ff5ce1d9f110bb8593c22d9b66d8bd7fa227fc"
LICENSE = "https://github.com/NVlabs/SegFormer/blob/master/LICENSE"


def prepare(root: Path) -> str:
    torch = import_module("torch")
    safe = import_module("safetensors.torch")
    directory = root / "artifacts/initialization"
    publisher = directory / "nvidia-mit-b0-80983a4"
    source = publisher / "pytorch_model.bin"
    verify_hash(source, SOURCE_SHA256)
    if torch.serialization.get_unsafe_globals_in_checkpoint(source):
        raise ValueError("Publisher checkpoint contains unsupported serialized globals")
    license_path = publisher / "NVIDIA-LICENSE.txt"
    if "non-commercially" not in license_path.read_text(encoding="utf-8"):
        raise ValueError("Expected the NVIDIA SegFormer research license")
    state = torch.load(source, weights_only=True, map_location="cpu")
    prefix = "segformer.encoder."
    encoder = {
        k.removeprefix(prefix): v.contiguous() for k, v in state.items() if k.startswith(prefix)
    }
    expected = make_model().segformer.encoder
    expected.load_state_dict(encoder, strict=True)
    if not all(
        value.dtype == torch.float32 and torch.isfinite(value).all() for value in encoder.values()
    ):
        raise ValueError("Unexpected encoder dtype or nonfinite values")
    encoded = safe.save(dict(sorted(encoder.items())))
    digest = hash_bytes(encoded).hexdigest()
    output = directory / f"segformer-encoder-{digest}.safetensors"
    if not output.exists():
        with output.open("xb") as destination:
            destination.write(encoded)
    verify_hash(output, digest)
    write_json(
        output.with_suffix(".json"),
        {
            "source": f"{SOURCE}/pytorch_model.bin",
            "source_sha256": SOURCE_SHA256,
            "revision": REVISION,
            "license": LICENSE,
            "license_sha256": sha256(license_path),
            "encoder_sha256": digest,
            "training_origin": "ImageNet-1k",
            "tensor_count": len(encoder),
            "purpose": "Non-commercial local research",
            "conversion": "PyTorch weights_only, CPU",
        },
    )
    return digest


if __name__ == "__main__":
    print(prepare(workspace()))
