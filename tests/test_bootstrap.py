from pathlib import Path

from morada_arena.bootstrap import check_environment, install_hint
from morada_arena.config import AppConfig, GenerationParams, ModelSpec
from morada_arena.runtime.ollama import OllamaUnavailable


class StubRuntime:
    def __init__(self, registered=None, fail=False):
        self._registered = registered or []
        self._fail = fail
        self.ensured = []

    async def health_check(self):
        if self._fail:
            raise OllamaUnavailable("Ollama offline. Rode: ollama serve")
        return self._registered

    async def ensure_model(self, spec, params):
        self.ensured.append(spec.key)


def _config(tmp_path: Path, n=2) -> AppConfig:
    models = []
    for key in ["a", "b"][:n]:
        gguf = tmp_path / f"{key}.gguf"
        gguf.write_bytes(b"GGUF")
        models.append(
            ModelSpec(key=key, label=key.upper(), ollama_name=f"m-{key}", gguf_path=str(gguf))
        )
    return AppConfig(models=models, params=GenerationParams())


def test_install_hint_mentions_ollama_download():
    assert "ollama.com" in install_hint()


async def test_check_environment_all_good(tmp_path: Path):
    cfg = _config(tmp_path)
    rt = StubRuntime(registered=[])
    report = await check_environment(cfg, rt)

    assert report.ollama_available is True
    assert report.missing_ggufs == []
    assert report.ready is True
    assert set(rt.ensured) == {"a", "b"}


async def test_check_environment_reports_missing_gguf(tmp_path: Path):
    cfg = _config(tmp_path)
    Path(cfg.models[1].gguf_path).unlink()

    report = await check_environment(cfg, StubRuntime())

    assert report.missing_ggufs == [cfg.models[1].gguf_path]
    assert report.ready is False
    assert "nao encontrado" in report.summary().lower()


async def test_check_environment_reports_ollama_offline(tmp_path: Path):
    report = await check_environment(_config(tmp_path), StubRuntime(fail=True))

    assert report.ollama_available is False
    assert report.ready is False
    assert "ollama serve" in report.summary()


async def test_missing_gguf_skips_registration(tmp_path: Path):
    cfg = _config(tmp_path)
    Path(cfg.models[0].gguf_path).unlink()
    rt = StubRuntime()

    await check_environment(cfg, rt)

    assert rt.ensured == ["b"]


async def test_single_model_config_is_ready(tmp_path: Path):
    """A plataforma funciona com um modelo so, ate o modelo B chegar."""
    report = await check_environment(_config(tmp_path, n=1), StubRuntime())
    assert report.ready is True
    assert report.model_count == 1
