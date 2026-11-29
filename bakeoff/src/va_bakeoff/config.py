from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class BakeoffSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VA_BAKEOFF_")

    ollama_url: str = "http://localhost:11434"
    llm_model: str
    # sent with every load request, so a large server-wide context default does not inflate VRAM
    llm_num_ctx: int = 4096
    vram_limit_mib: int = 11264
    # preferred TTS gates, reported by the bench
    ttfa_max_s: float = 0.5
    rtf_max: float = 0.5
    # live-viable: first audio is acceptable and generation keeps up with playback
    live_ttfa_max_s: float = 1.1
    live_rtf_below: float = 1.0
    stt_latency_max_s: float = 0.3
    out_dir: Path = Path("bakeoff/out")
