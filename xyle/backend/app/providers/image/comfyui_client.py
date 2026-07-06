from __future__ import annotations

import asyncio
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

import httpx


def build_txt2img_workflow(
    *,
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    steps: int,
    seed: int,
    checkpoint: str,
) -> dict[str, Any]:
    """Minimal ComfyUI txt2img workflow (CheckpointLoaderSimple → KSampler → SaveImage)."""
    return {
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "seed": seed,
                "steps": steps,
                "cfg": 7.0,
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": 1.0,
                "model": ["4", 0],
                "positive": ["6", 0],
                "negative": ["7", 0],
                "latent_image": ["5", 0],
            },
        },
        "4": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": checkpoint},
        },
        "5": {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "6": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": prompt, "clip": ["4", 1]},
        },
        "7": {
            "class_type": "CLIPTextEncode",
            "inputs": {"text": negative_prompt, "clip": ["4", 1]},
        },
        "8": {
            "class_type": "VAEDecode",
            "inputs": {"samples": ["3", 0], "vae": ["4", 2]},
        },
        "9": {
            "class_type": "SaveImage",
            "inputs": {"filename_prefix": "xyle", "images": ["8", 0]},
        },
    }


async def fetch_default_checkpoint(base_url: str, preferred: str = "") -> str:
    if preferred:
        return preferred
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(f"{base_url.rstrip('/')}/object_info/CheckpointLoaderSimple")
        resp.raise_for_status()
        payload = resp.json()
        checkpoints = payload.get("CheckpointLoaderSimple", {}).get("input", {}).get("required", {}).get("ckpt_name", [[]])[0]
        if not checkpoints:
            raise RuntimeError("ComfyUI has no checkpoints installed")
        return str(checkpoints[0])


async def generate_comfyui_image(
    *,
    base_url: str,
    prompt: str,
    negative_prompt: str = "",
    width: int = 1024,
    height: int = 1024,
    steps: int = 20,
    seed: int | None = None,
    checkpoint: str = "",
    timeout_seconds: float = 300.0,
) -> dict[str, Any]:
    base = base_url.rstrip("/")
    resolved_seed = seed if seed is not None else uuid.uuid4().int % (2**31)
    client_id = str(uuid.uuid4())

    async with httpx.AsyncClient(timeout=30.0) as client:
        ckpt = await fetch_default_checkpoint(base, checkpoint)
        workflow = build_txt2img_workflow(
            prompt=prompt,
            negative_prompt=negative_prompt or "blurry, low quality, distorted",
            width=width,
            height=height,
            steps=steps,
            seed=resolved_seed,
            checkpoint=ckpt,
        )
        queued = await client.post(f"{base}/prompt", json={"prompt": workflow, "client_id": client_id})
        queued.raise_for_status()
        prompt_id = queued.json()["prompt_id"]

        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            history_resp = await client.get(f"{base}/history/{prompt_id}")
            history_resp.raise_for_status()
            history = history_resp.json()
            if prompt_id not in history:
                await asyncio.sleep(1.0)
                continue

            entry = history[prompt_id]
            if entry.get("status", {}).get("status_str") == "error":
                messages = entry.get("status", {}).get("messages") or []
                return {"ok": False, "error": f"ComfyUI generation failed: {messages}"}

            outputs = entry.get("outputs") or {}
            for node_output in outputs.values():
                images = node_output.get("images") or []
                if not images:
                    continue
                image_meta = images[0]
                view = await client.get(
                    f"{base}/view",
                    params={
                        "filename": image_meta["filename"],
                        "subfolder": image_meta.get("subfolder", ""),
                        "type": image_meta.get("type", "output"),
                    },
                )
                view.raise_for_status()
                suffix = Path(image_meta["filename"]).suffix or ".png"
                out_path = Path(tempfile.gettempdir()) / f"xyle_comfy_{uuid.uuid4().hex}{suffix}"
                out_path.write_bytes(view.content)
                return {
                    "ok": True,
                    "path": str(out_path),
                    "provider": "comfyui",
                    "metadata": {
                        "width": width,
                        "height": height,
                        "steps": steps,
                        "seed": resolved_seed,
                        "checkpoint": ckpt,
                        "prompt": prompt,
                        "negative_prompt": negative_prompt,
                    },
                }

            await asyncio.sleep(1.0)

    return {"ok": False, "error": "ComfyUI generation timed out waiting for output image"}
