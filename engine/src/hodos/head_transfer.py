"""Retain pretrained classifier features and copy explicitly mapped output rows."""

from copy import deepcopy
from importlib import import_module


def transfer_classifier(target, source, class_ids: list[int]) -> dict:
    torch = import_module("torch")
    target_head, source_head = target.model[-1], source.model[-1]
    if (
        len(class_ids) != target_head.nc
        or len(set(class_ids)) != len(class_ids)
        or any(not 0 <= index < source_head.nc for index in class_ids)
        or source_head.end2end
        or target_head.end2end
    ):
        raise ValueError("Incompatible YOLO11 classifier transfer")
    branches = deepcopy(source_head.cv3)
    rows = 0
    classifier_tensors = 0
    for branch in branches:
        original = branch[-1]
        if not isinstance(original, torch.nn.Conv2d) or original.out_channels != source_head.nc:
            raise ValueError("Unexpected YOLO11 classification layer")
        narrowed = torch.nn.Conv2d(
            original.in_channels,
            len(class_ids),
            original.kernel_size,
            stride=original.stride,
            padding=original.padding,
            dilation=original.dilation,
            groups=original.groups,
            bias=original.bias is not None,
            padding_mode=original.padding_mode,
            device=original.weight.device,
            dtype=original.weight.dtype,
        )
        with torch.no_grad():
            narrowed.weight.copy_(original.weight[class_ids])
            if original.bias is not None:
                narrowed.bias.copy_(original.bias[class_ids])
        branch[-1] = narrowed
        rows += len(class_ids)
        classifier_tensors += len(branch.state_dict())
    target_head.cv3 = branches
    return {"classifier_output_rows": rows, "classifier_state_tensors": classifier_tensors}


def preserving_trainer(expected_names: list[str], observations: dict, task: str = "detect"):
    vendor = import_module(f"ultralytics.models.yolo.{task}.train")
    base = vendor.SegmentationTrainer if task == "segment" else vendor.DetectionTrainer

    class HeadPreservingTrainer(base):
        def get_model(self, cfg=None, weights=None, verbose=True):
            model = super().get_model(cfg, weights, verbose)
            if weights is None:
                raise ValueError("Pretrained classifier preservation requires verified weights")
            by_name = {name.replace(" ", "_"): index for index, name in weights.names.items()}
            if missing := set(expected_names) - by_name.keys():
                raise ValueError(f"Unrepresented source classes: {sorted(missing)}")
            rows = [by_name[name] for name in expected_names]
            observations.update(transfer_classifier(model, weights, rows))
            observations["source_model_class_ids"] = rows
            return model

    return HeadPreservingTrainer
