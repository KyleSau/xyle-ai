from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="XYLE_", extra="ignore")

    host: str = "127.0.0.1"
    port: int = 8000
    debug: bool = True
    data_dir: Path = Path("./data")

    database_url: str = "sqlite:///./data/xyle.db"
    provider: str = "exile-ai"
    model: str = "goekdenizguelmez/JOSIEFIED-Qwen3:8b-q4_k_m"
    ollama_base_url: str = "http://127.0.0.1:11434"
    openai_base_url: str = ""
    openai_api_key: str = ""

    embedding_model: str = "all-MiniLM-L6-v2"
    lancedb_path: str = "lancedb"

    max_context_tokens: int = 8192
    max_output_tokens: int = 4096
    exact_turn_count: int = 3
    default_reasoning_effort: str = "normal"
    default_tool_mode: str = "ask_before_tools"

    # Response-quality pipeline (private planning / critique / revision / quality gate).
    response_pipeline_enabled: bool = True
    # Eval harness limits.
    eval_max_latency_ms: int = 30000
    eval_min_avg_improvement: float = 1.0
    eval_min_pass_rate: float = 0.8
    postgres_url: str = ""
    sandbox_timeout: int = 10

    task_max_per_graph: int = 10
    task_max_retries_per_task: int = 2
    task_max_tool_calls_per_task: int = 8
    task_max_total_tool_calls: int = 30

    code_agent_max_retries: int = 3
    code_agent_command_timeout: int = 600
    # When False (default), a normal chat asking for code is answered
    # conversationally (code shown in the reply) like ChatGPT. The build-verified
    # code agent — which EDITS files in workspace_root and runs verification — is
    # only used when explicitly requested (agent mode), so casual "write me code"
    # prompts never modify this repo.
    code_agent_auto_route: bool = False

    # C++ compile-verify loop: when a chat asks for C++, generate the code, actually
    # compile it (g++ and/or MSVC), and feed real compiler errors back to the model
    # until it builds. Guarantees the delivered C++ compiles instead of hoping.
    cpp_verify_enabled: bool = True
    cpp_std: str = "c++20"
    # Which compiler(s) to verify with: auto | gpp | msvc | both.
    # "auto" uses whichever is found (prefers g++); "both" requires every found compiler to pass.
    cpp_prefer_compiler: str = "both"
    cpp_max_fix_attempts: int = 3
    cpp_compile_timeout: int = 60
    # Never execute generated binaries by default (arbitrary code execution risk).
    cpp_run_after_build: bool = False

    workspace_root: str = ""
    models_config_path: str = ""
    comfyui_base_url: str = ""
    comfyui_checkpoint: str = ""
    huggingface_base_url: str = ""
    replicate_base_url: str = ""
    hunyuan3d_base_url: str = ""
    hunyuan3d_api_key: str = ""
    hunyuan3d_generate_path: str = "/api/text-to-3d"
    local_3d_script_path: str = ""
    default_3d_provider: str = "hunyuan3d"
    model3d_timeout: int = 300
    allow_mock_image: bool = False
    allow_mock_3d: bool = False

    stt_provider: str = "faster-whisper"
    stt_model_size: str = "base.en"
    stt_device: str = "auto"
    stt_compute_type: str = "auto"
    tts_provider: str = "kokoro-onnx"
    tts_voice: str = "af_heart"
    tts_max_chars: int = 8000
    tts_speed: float = 1.0
    tts_lang: str = "en-us"
    # ONNX model/voice files (default to cached copies under data_dir/models/kokoro).
    tts_onnx_model_path: str = ""
    tts_onnx_voices_path: str = ""
    # Preload STT/TTS models in the background on startup so the first
    # transcription / read-aloud isn't slow (models are otherwise lazy-loaded).
    speech_warmup_on_startup: bool = False

    search_provider: str = "mock"
    searxng_url: str = "http://127.0.0.1:8080"
    brave_search_api_key: str = ""
    research_fetch_timeout: int = 20
    research_max_page_chars: int = 120_000

    web_search_enabled: bool = True
    web_search_provider: str = "mock"
    web_fetch_timeout_seconds: int = 15
    web_max_results: int = 8
    web_max_pages_to_read: int = 4
    # Mock search is for tests/dev only. It must never surface as real sources.
    allow_mock_search: bool = False
    # Deployment environment ("development" enables dev-only diagnostics/mock).
    app_env: str = "production"

    # Sports schedule provider abstraction (base | web_fallback | <future api>).
    sports_provider: str = "web_fallback"

    # Automatic retrieval router + web cache.
    retrieval_router_enabled: bool = True
    search_cache_ttl_seconds: int = 6 * 3600  # provider search results
    # Web source snapshot TTLs by freshness class (seconds).
    web_ttl_breaking_seconds: int = 3 * 3600  # 3h (range 1-6h)
    web_ttl_current_seconds: int = 3 * 24 * 3600  # 3d (range 1-14d)
    web_ttl_docs_seconds: int = 14 * 24 * 3600  # 14d (range 1-30d)
    web_ttl_evergreen_seconds: int = 90 * 24 * 3600  # 90d (range 30-180d)
    web_rag_min_chars: int = 200  # below this a page is "snippet only"

    agent_enabled: bool = True
    agent_default_max_steps: int = 12
    agent_workspace_dir: str = ""
    agent_browser_enabled: bool = True

    cron_secret: str = ""
    news_api_key: str = ""
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "xyle-news-bot/1.0"
    youtube_api_key: str = ""
    news_config_dir: str = ""
    news_timezone: str = "America/Los_Angeles"
    video_max_comments_mvp: int = 500

    @property
    def news_config_path(self) -> Path:
        if self.news_config_dir:
            return Path(self.news_config_dir).resolve()
        return Path(__file__).resolve().parents[1] / "config"

    @property
    def workspace_root_path(self) -> Path:
        if self.workspace_root:
            return Path(self.workspace_root).resolve()
        return Path(__file__).resolve().parents[3]

    @property
    def uploads_dir(self) -> Path:
        path = self.data_dir / "uploads"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def lance_dir(self) -> Path:
        path = self.data_dir / self.lancedb_path
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def artifacts_dir(self) -> Path:
        path = self.data_dir / "artifacts"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def agent_workspace_path(self) -> Path:
        path = Path(self.agent_workspace_dir) if self.agent_workspace_dir else self.data_dir / "agent_workspace"
        path.mkdir(parents=True, exist_ok=True)
        return path.resolve()

    @property
    def codebase_index_dir(self) -> Path:
        path = self.data_dir / "codebase_index"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def kokoro_models_dir(self) -> Path:
        path = self.data_dir / "models" / "kokoro"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def kokoro_model_path(self) -> Path:
        if self.tts_onnx_model_path:
            return Path(self.tts_onnx_model_path)
        return self.kokoro_models_dir / "kokoro-v1.0.onnx"

    @property
    def kokoro_voices_path(self) -> Path:
        if self.tts_onnx_voices_path:
            return Path(self.tts_onnx_voices_path)
        return self.kokoro_models_dir / "voices-v1.0.bin"


settings = Settings()
