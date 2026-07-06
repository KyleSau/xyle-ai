"""Download ExileAi base weights and Ollama model."""

from __future__ import annotations

import argparse
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from exile_ai.config import load_config
from exile_ai.guards import assert_rail_guards_removed
from exile_ai.inference import resolve_backend


def download_hf_model(model_id: str | None = None) -> str:
    assert_rail_guards_removed()
    config = load_config()
    resolved = model_id or config.model.id

    print(f"Downloading HuggingFace weights: {resolved}")
    print("This is ~16 GB and may take a while.")

    from huggingface_hub import snapshot_download

    path = snapshot_download(resolved)
    print(f"HF model cached at: {path}")
    return path


def ollama_running(host: str) -> bool:
    try:
        with urllib.request.urlopen(f"{host.rstrip('/')}/api/tags", timeout=5):
            return True
    except (urllib.error.URLError, TimeoutError):
        return False


def pull_ollama_model(model_name: str | None = None) -> None:
    config = load_config()
    host = config.inference.ollama_host
    resolved = model_name or config.inference.ollama_model

    if not ollama_running(host):
        print(f"Starting Ollama (expected at {host})...")
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        import time

        for _ in range(30):
            if ollama_running(host):
                break
            time.sleep(1)
        else:
            raise RuntimeError("Ollama did not start. Run `ollama serve` manually.")

    print(f"Pulling Ollama model: {resolved}")
    subprocess.run(["ollama", "pull", resolved], check=True)
    print(f"Ollama model ready: {resolved}")


def verify_model_id(model_id: str | None = None) -> None:
    config = load_config()
    resolved = model_id or config.model.id

    print(f"ExileAi name: {config.model.name}")
    print(f"HF base: {resolved}")
    print(f"Inference backend: {resolve_backend(config)}")

    if "abliterat" not in resolved.lower():
        print(
            f"WARNING: {resolved} does not appear abliterated. "
            "Rail guards may remain in weights."
        )
    else:
        print("OK: HuggingFace base is abliterated.")

    assert_rail_guards_removed()
    print("OK: All application-layer rail guards disabled.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Setup ExileAi models")
    parser.add_argument("--download", action="store_true", help="Download HuggingFace weights")
    parser.add_argument("--ollama", action="store_true", help="Pull Ollama model for inference")
    parser.add_argument("--all", action="store_true", help="Download HF weights and pull Ollama model")
    parser.add_argument("--model-id", type=str, default=None, help="Override HuggingFace model ID")
    args = parser.parse_args()

    verify_model_id(args.model_id)

    if args.all or args.ollama:
        pull_ollama_model()

    if args.all or args.download:
        try:
            download_hf_model(args.model_id)
        except ImportError:
            print("Install huggingface_hub: pip install huggingface_hub")
            sys.exit(1)


if __name__ == "__main__":
    main()
