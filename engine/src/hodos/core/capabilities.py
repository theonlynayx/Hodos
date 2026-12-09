"""Local system capabilities, including an optional real CUDA computation."""

import importlib
import logging
import os
import platform
from functools import cache
from threading import Lock
from typing import Literal

import psutil
from pydantic import BaseModel

LOGGER = logging.getLogger(__name__)
GPU_PROBE_LOCK = Lock()


class CudaDevice(BaseModel):
    name: str
    compute_capability: str
    total_memory_bytes: int
    free_memory_bytes: int
    tensor_result: float


class GpuCapability(BaseModel):
    status: Literal["verified", "torch_not_installed", "cuda_unavailable", "probe_failed"]
    torch_version: str | None = None
    cuda_runtime: str | None = None
    detail: str | None = None
    devices: list[CudaDevice] = []


class SystemCapabilities(BaseModel):
    os_name: str
    os_release: str
    architecture: str
    python_version: str
    logical_cpus: int | None
    cpu_name: str | None = None
    memory_total_bytes: int
    memory_available_bytes: int
    gpu: GpuCapability


@cache
def probe_gpu() -> GpuCapability:
    """Execute and synchronize a CUDA kernel before reporting a verified device."""
    try:
        torch = importlib.import_module("torch")
    except ModuleNotFoundError as exc:
        if exc.name == "torch":
            return GpuCapability(status="torch_not_installed")
        LOGGER.warning("torch_import_failed", extra={"error_type": type(exc).__name__})
        return GpuCapability(status="probe_failed", detail=type(exc).__name__)
    except Exception as exc:
        LOGGER.warning("torch_import_failed", extra={"error_type": type(exc).__name__})
        return GpuCapability(status="probe_failed", detail=type(exc).__name__)

    torch_version = str(torch.__version__)
    cuda_runtime = torch.version.cuda
    try:
        # init() exposes driver diagnostics that a false is_available() can hide.
        if not torch.cuda.is_available():
            if cuda_runtime:
                torch.cuda.init()
            return GpuCapability(
                status="cuda_unavailable", torch_version=torch_version, cuda_runtime=cuda_runtime
            )
        devices = []
        for index in range(torch.cuda.device_count()):
            device = torch.device("cuda", index)
            result = torch.arange(1, 5, dtype=torch.float32, device=device).square().sum()
            torch.cuda.synchronize(device)
            actual = float(result.item())
            if result.device.type != "cuda" or actual != 30.0:
                raise RuntimeError("CUDA tensor verification returned an unexpected result")
            props = torch.cuda.get_device_properties(device)
            free, total = torch.cuda.mem_get_info(device)
            devices.append(
                CudaDevice(
                    name=props.name,
                    compute_capability=f"{props.major}.{props.minor}",
                    total_memory_bytes=total,
                    free_memory_bytes=free,
                    tensor_result=actual,
                )
            )
        return GpuCapability(
            status="verified" if devices else "cuda_unavailable",
            torch_version=torch_version,
            cuda_runtime=cuda_runtime,
            devices=devices,
        )
    except Exception as exc:
        LOGGER.warning("cuda_probe_failed", extra={"error_type": type(exc).__name__})
        return GpuCapability(
            status="probe_failed",
            torch_version=torch_version,
            cuda_runtime=cuda_runtime,
            detail=type(exc).__name__,
        )


def collect_capabilities() -> SystemCapabilities:
    with GPU_PROBE_LOCK:
        gpu = probe_gpu()
    memory = psutil.virtual_memory()
    return SystemCapabilities(
        os_name=platform.system(),
        os_release=platform.release(),
        architecture=platform.machine(),
        python_version=platform.python_version(),
        logical_cpus=os.cpu_count(),
        cpu_name=platform.processor() or None,
        memory_total_bytes=memory.total,
        memory_available_bytes=memory.available,
        gpu=gpu,
    )
