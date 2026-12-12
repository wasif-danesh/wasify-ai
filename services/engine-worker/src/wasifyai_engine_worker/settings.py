import socket

from pydantic_settings import BaseSettings, SettingsConfigDict

PARTS = frozenset({"speech", "model3d", "builder", "analysis", "train"})


class WorkerSettings(BaseSettings):
    """Environment wiring only (rule 13). What the engine itself reads (`DESKTOP_DATA_DIR`,
    `DESKTOP_MODELS_DIR`, ...) is the API's settings, because the worker runs the same runtime."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    redis_url: str = "redis://localhost:6379/0"
    storage_endpoint: str = "http://localhost:8333"
    storage_bucket: str = "wasifyai"
    storage_region: str = "us-east-1"
    storage_access_key: str = ""
    storage_secret_key: str = ""

    worker_id: str = ""  # default: the machine's name and the process id
    job_timeout_s: int = 3600  # a song on a slow machine takes minutes
    heartbeat_s: int = 10
    log_level: str = "INFO"
    # what this worker runs, comma-separated from PARTS; empty is all of them (a Mac worker). The
    # web's CPU worker runs only "builder,analysis": Motion graphics and song beats (ADR-0113)
    worker_parts: str = ""

    @property
    def parts(self) -> frozenset[str]:
        chosen = {p.strip() for p in self.worker_parts.split(",") if p.strip()}
        unknown = chosen - PARTS
        if unknown:
            raise ValueError(
                f"WORKER_PARTS names what no worker runs: {', '.join(sorted(unknown))}"
            )
        return frozenset(chosen or PARTS)

    @property
    def name(self) -> str:
        import os

        return self.worker_id or f"{socket.gethostname()}-{os.getpid()}"
