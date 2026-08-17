import httpx

from morada_arena.runtime.ollama import OllamaRuntime


def _runtime(handler) -> OllamaRuntime:
    transport = httpx.MockTransport(handler)
    return OllamaRuntime(client=httpx.AsyncClient(transport=transport, base_url="http://x"))


async def test_detects_gpu_when_model_fully_offloaded():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"models": [{"name": "m-a", "size": 2_500_000_000, "size_vram": 2_500_000_000}]},
        )

    report = await _runtime(handler).detect_acceleration()
    assert report.using_gpu is True
    assert report.warning is None


async def test_detects_cpu_fallback_when_nothing_in_vram():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"models": [{"name": "m-a", "size": 2_500_000_000, "size_vram": 0}]},
        )

    report = await _runtime(handler).detect_acceleration()
    assert report.using_gpu is False
    assert "CPU" in report.warning
    assert "metrica" in report.warning.lower()


async def test_detects_partial_offload_as_degraded():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"models": [{"name": "m-a", "size": 2_500_000_000, "size_vram": 500_000_000}]},
        )

    report = await _runtime(handler).detect_acceleration()
    assert report.using_gpu is False
    assert "parcial" in report.warning.lower()


async def test_no_loaded_model_is_not_a_warning():
    """Nenhum modelo carregado ainda nao significa fallback."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": []})

    report = await _runtime(handler).detect_acceleration()
    assert report.warning is None


async def test_unreachable_ollama_reports_unknown():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    report = await _runtime(handler).detect_acceleration()
    assert report.using_gpu is None
    assert report.warning is not None
