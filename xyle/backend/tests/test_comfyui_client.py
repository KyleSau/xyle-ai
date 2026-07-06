from __future__ import annotations

from app.providers.image.comfyui_client import build_txt2img_workflow


def test_build_txt2img_workflow_has_save_node():
    workflow = build_txt2img_workflow(
        prompt="a cat",
        negative_prompt="blurry",
        width=512,
        height=512,
        steps=12,
        seed=42,
        checkpoint="model.safetensors",
    )
    assert "9" in workflow
    assert workflow["9"]["class_type"] == "SaveImage"
    assert workflow["6"]["inputs"]["text"] == "a cat"
