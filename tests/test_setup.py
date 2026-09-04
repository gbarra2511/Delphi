"""O passo zero: colocar um modelo para rodar.

O que se afirma aqui e a CONVERGENCIA — as tres origens de modelo (ja no
Ollama, baixado do registry, arquivo local) terminam todas num caminho de
`.gguf` no disco. Sem isso, um modelo baixado entraria no estudo sem
impressao digital, e a checagem R9 nao teria como recusar uma comparacao
invalida.

Nenhum teste toca a rede nem o Ollama.
"""

import json

import pytest
import yaml

from delphi_app import setup_api
from delphi_app.setup import (
    Slot,
    compare_slots,
    diagnose_slots,
    inspect_gguf,
    models_root,
    resolve_gguf_path,
    save_models_yaml,
)


async def test_interromper_a_resposta_fecha_o_download_no_ollama(
    monkeypatch, tmp_path
):
    """Fechar o SSE nao pode deixar a transferencia rodando sem interface."""
    fechou = False

    async def pull_falso(_nome):
        nonlocal fechou
        try:
            yield {"status": "pulling", "completed": 1, "total": 10}
            yield {"status": "pulling", "completed": 2, "total": 10}
        finally:
            fechou = True

    monkeypatch.setattr(setup_api, "pull_model", pull_falso)
    router = setup_api.create_setup_router(tmp_path / "models.yaml", object())
    rota = next(r for r in router.routes if r.path == "/api/setup/pull")
    resposta = await rota.endpoint(setup_api.BaixarPedido(name="modelo:teste"))

    await anext(resposta.body_iterator)
    await resposta.body_iterator.aclose()

    assert fechou is True


def _gguf_falso(
    caminho,
    *,
    arquitetura=b"qwen3",
    quantizacao=15,
    chat_template: bytes | None = None,
) -> None:
    """Um GGUF minimo com os campos que o header reader procura.

    Escrito a mao em vez de baixado: o teste precisa de um arquivo com header
    valido e alguns bytes, nao de dois gigabytes.
    """
    import struct

    def string(s: bytes) -> bytes:
        return struct.pack("<Q", len(s)) + s

    kvs = b""
    n = 0

    kvs += string(b"general.architecture") + struct.pack("<I", 8) + string(arquitetura)
    n += 1
    kvs += string(b"general.file_type") + struct.pack("<I", 4) + struct.pack("<I", quantizacao)
    n += 1
    if chat_template is not None:
        kvs += string(b"tokenizer.chat_template") + struct.pack("<I", 8) + string(chat_template)
        n += 1

    cabecalho = b"GGUF" + struct.pack("<I", 3) + struct.pack("<Q", 0) + struct.pack("<Q", n)
    caminho.write_bytes(cabecalho + kvs)


# ── resolucao do blob ────────────────────────────────────────────────────


def _monta_ollama(
    raiz, nome: str, tag: str = "latest", host: str = "registry.ollama.ai/library"
) -> "object":
    """Reproduz o layout de `~/.ollama/models` para um modelo.

    `host` existe porque o Ollama indexa os manifestos pelo REGISTRY de origem:
    o que veio de `ollama.com` cai em `registry.ollama.ai/library`, e o que veio
    do Hugging Face cai em `hf.co/{dono}/{repo}`.
    """
    digest = "sha256:" + "ab" * 32
    blob = raiz / "blobs" / digest.replace(":", "-", 1)
    blob.parent.mkdir(parents=True, exist_ok=True)
    _gguf_falso(blob)

    manifesto = raiz / "manifests" / host / nome / tag
    manifesto.parent.mkdir(parents=True, exist_ok=True)
    manifesto.write_text(
        json.dumps(
            {
                "layers": [
                    {"mediaType": "application/vnd.ollama.image.params", "digest": "sha256:" + "cd" * 32},
                    {"mediaType": "application/vnd.ollama.image.model", "digest": digest},
                ]
            }
        ),
        encoding="utf-8",
    )
    return blob


def test_a_pulled_model_resolves_to_a_real_gguf(tmp_path):
    """E o teste que sustenta o download como caminho de primeira classe.

    `fingerprint_model` exige o arquivo para calcular sha256 e ler o header.
    Se um modelo baixado nao resolvesse, ele serviria para conversar e nao
    para o estudo — e a tela teria prometido algo que o pipeline recusa.
    """
    blob = _monta_ollama(tmp_path, "qwen3", "4b")
    assert resolve_gguf_path("qwen3:4b", tmp_path) == blob


def test_um_modelo_BAIXADO_DO_HUGGING_FACE_tambem_resolve(tmp_path):
    """`hf.co/{dono}/{repo}:{quant}` -> o blob, como qualquer outro.

    O Ollama indexa manifesto pelo REGISTRY de origem: o que vem de
    `ollama.com` fica em `manifests/registry.ollama.ai/library/...`, e o que vem
    do Hugging Face fica em `manifests/hf.co/{dono}/{repo}/{tag}`. A resolucao
    montava candidatos so sob `registry.ollama.ai`, entao nenhum modelo do hub
    era encontrado.

    E o defeito era caro e MUDO: o download terminava, os gigabytes estavam no
    disco, e o `gguf_path` voltava `None`. Consequencias em cadeia — o modelo
    aparecia como "sem .gguf resolvido" e nao podia entrar em estudo, e a tela
    de modelos recusava fechar o assento depois de baixar. Nenhum erro em lugar
    nenhum: so um caminho que nao existia sendo procurado.
    """
    blob = _monta_ollama(
        tmp_path, "bartowski/Qwen3-4B-GGUF", "Q4_K_M", host="hf.co"
    )
    assert resolve_gguf_path("hf.co/bartowski/Qwen3-4B-GGUF:Q4_K_M", tmp_path) == blob


def test_o_registry_do_nome_nao_precisa_ser_conhecido(tmp_path):
    """Qualquer host no nome e tratado como registry.

    Enumerar hosts conhecidos (`hf.co`, `registry.ollama.ai`) faria o proximo
    espelho de modelos falhar do mesmo jeito mudo. O host sai do NOME, que e de
    onde o Ollama tambem o tira.
    """
    blob = _monta_ollama(tmp_path, "alguem/modelo", "Q8_0", host="registro.exemplo")
    assert resolve_gguf_path("registro.exemplo/alguem/modelo:Q8_0", tmp_path) == blob


def test_a_model_without_a_tag_defaults_to_latest(tmp_path):
    blob = _monta_ollama(tmp_path, "morada-base")
    assert resolve_gguf_path("morada-base", tmp_path) == blob


def test_an_unknown_model_resolves_to_none_instead_of_raising(tmp_path):
    """Um registro estranho entre vinte bons nao pode derrubar a listagem."""
    assert resolve_gguf_path("nao-existe:latest", tmp_path) is None


def test_a_manifest_without_a_model_layer_resolves_to_none(tmp_path):
    manifesto = tmp_path / "manifests" / "registry.ollama.ai" / "library" / "torto" / "latest"
    manifesto.parent.mkdir(parents=True)
    manifesto.write_text(json.dumps({"layers": [{"mediaType": "outra-coisa"}]}), encoding="utf-8")
    assert resolve_gguf_path("torto", tmp_path) is None


def test_a_corrupt_manifest_resolves_to_none(tmp_path):
    manifesto = tmp_path / "manifests" / "registry.ollama.ai" / "library" / "quebrado" / "latest"
    manifesto.parent.mkdir(parents=True)
    manifesto.write_text("{ isto nao e json", encoding="utf-8")
    assert resolve_gguf_path("quebrado", tmp_path) is None


def test_the_models_root_honours_the_ollama_env_var(monkeypatch, tmp_path):
    monkeypatch.setenv("OLLAMA_MODELS", str(tmp_path / "outro-lugar"))
    assert models_root() == tmp_path / "outro-lugar"


# ── inspecao do arquivo ──────────────────────────────────────────────────


def test_inspecting_a_gguf_reports_architecture_and_quantization(tmp_path):
    """A tela mostra isto ANTES de aceitar o arquivo.

    Arquitetura e quantizacao divergentes entre os assentos invalidam a
    comparacao (R9), e descobrir na configuracao custa um clique — descobrir em
    `delphi generate` custa a bateria inteira.
    """
    caminho = tmp_path / "modelo.gguf"
    _gguf_falso(caminho)
    insp = inspect_gguf(str(caminho))
    assert insp.error is None
    assert insp.architecture == "qwen3"
    assert insp.quantization == "Q4_K_M"
    assert insp.size_bytes > 0


def test_a_missing_file_reports_the_path_instead_of_raising(tmp_path):
    insp = inspect_gguf(str(tmp_path / "nao-existe.gguf"))
    assert insp.exists is False
    assert "nao-existe.gguf" in insp.error


def test_a_file_that_is_not_a_gguf_says_so(tmp_path):
    """Erro comum: apontar para o `.safetensors` ou para um zip."""
    caminho = tmp_path / "impostor.gguf"
    caminho.write_bytes(b"PK\x03\x04 isto e um zip")
    insp = inspect_gguf(str(caminho))
    assert insp.exists is True
    assert insp.architecture is None
    assert "GGUF" in insp.error


def test_an_os_error_while_reading_a_gguf_becomes_a_diagnostic(monkeypatch, tmp_path):
    import delphi_app.setup as setup

    caminho = tmp_path / "modelo.gguf"
    _gguf_falso(caminho)
    monkeypatch.setattr(
        setup,
        "read_gguf_header",
        lambda _path: (_ for _ in ()).throw(PermissionError("permission denied")),
    )

    insp = inspect_gguf(str(caminho))
    assert insp.exists is True
    assert "permission denied" in insp.error


# ── comparacao entre assentos (R9) ───────────────────────────────────────


def test_two_identical_models_produce_no_warning(tmp_path):
    a, b = tmp_path / "a.gguf", tmp_path / "b.gguf"
    _gguf_falso(a)
    _gguf_falso(b)
    slots = [Slot("a", "A", "m-a", str(a)), Slot("b", "B", "m-b", str(b))]
    assert compare_slots(slots) == []


def test_different_architectures_are_flagged(tmp_path):
    """A diferenca pode ser comparada, mas nao atribuida apenas ao treino."""
    a, b = tmp_path / "a.gguf", tmp_path / "b.gguf"
    _gguf_falso(a, arquitetura=b"qwen3")
    _gguf_falso(b, arquitetura=b"llama")
    avisos = compare_slots([Slot("a", "A", "m-a", str(a)), Slot("b", "B", "m-b", str(b))])
    assert any("arquitetura divergente" in x for x in avisos)


def test_different_quantizations_are_flagged(tmp_path):
    """Quantizacao muda a saida por si so, sem treino nenhum no meio."""
    a, b = tmp_path / "a.gguf", tmp_path / "b.gguf"
    _gguf_falso(a, quantizacao=15)  # Q4_K_M
    _gguf_falso(b, quantizacao=7)  # Q8_0
    avisos = compare_slots([Slot("a", "A", "m-a", str(a)), Slot("b", "B", "m-b", str(b))])
    assert any("quantizacao divergente" in x for x in avisos)


def test_different_chat_templates_are_flagged_before_generate(tmp_path):
    a, b = tmp_path / "a.gguf", tmp_path / "b.gguf"
    _gguf_falso(a, chat_template=b"{{ messages }}")
    _gguf_falso(b, chat_template=b"<chat>{{ messages }}</chat>")

    avisos = compare_slots(
        [Slot("a", "A", "m-a", str(a)), Slot("b", "B", "m-b", str(b))]
    )

    assert any("chat template divergente" in x for x in avisos)


@pytest.mark.parametrize("conteudo", [None, b"isto nao e GGUF"])
def test_missing_or_invalid_gguf_blocks_the_preflight(tmp_path, conteudo):
    a, b = tmp_path / "a.gguf", tmp_path / "b.gguf"
    _gguf_falso(a)
    if conteudo is not None:
        b.write_bytes(conteudo)

    avisos = compare_slots(
        [Slot("a", "A", "m-a", str(a)), Slot("b", "B", "m-b", str(b))]
    )

    assert any("Could not fingerprint model 'b'" in x for x in avisos)
    assert any(str(b) in x for x in avisos)

    diagnostico = diagnose_slots(
        [Slot("a", "A", "m-a", str(a)), Slot("b", "B", "m-b", str(b))]
    )
    assert diagnostico.read_errors
    assert diagnostico.divergences == []


def test_a_single_slot_has_nothing_to_compare(tmp_path):
    a = tmp_path / "a.gguf"
    _gguf_falso(a)
    assert compare_slots([Slot("a", "A", "m-a", str(a))]) == []


# ── escrita do models.yaml ───────────────────────────────────────────────


def test_saving_writes_a_loadable_config(tmp_path):
    from delphi_app.config import load_config

    gguf = tmp_path / "m.gguf"
    _gguf_falso(gguf)
    destino = tmp_path / "models.yaml"

    save_models_yaml([Slot("a", "Base", "delphi-a", str(gguf))], destino)

    cfg = load_config(destino)
    assert [m.key for m in cfg.models] == ["a"]
    assert cfg.models[0].gguf_path == str(gguf)


def test_saving_preserves_generation_params(tmp_path):
    """Trocar de modelo nao pode zerar a temperatura junto.

    Quem ajustou os parametros de geracao e depois trocou um modelo nao pediu
    para perder o ajuste, e perder em silencio e o pior modo de falha: o run
    seguinte roda com outros parametros e o manifesto registra os novos.
    """
    gguf = tmp_path / "m.gguf"
    _gguf_falso(gguf)
    destino = tmp_path / "models.yaml"
    destino.write_text(
        yaml.safe_dump({"models": [], "params": {"temperature": 0.2, "num_ctx": 4096}}),
        encoding="utf-8",
    )

    save_models_yaml([Slot("a", "Base", "delphi-a", str(gguf))], destino)

    corpo = yaml.safe_load(destino.read_text(encoding="utf-8"))
    assert corpo["params"] == {"temperature": 0.2, "num_ctx": 4096}


def test_saving_over_a_corrupt_file_still_works(tmp_path):
    """YAML quebrado nao pode prender a pessoa fora da propria configuracao."""
    gguf = tmp_path / "m.gguf"
    _gguf_falso(gguf)
    destino = tmp_path / "models.yaml"
    destino.write_text("isto: [nao e: yaml valido", encoding="utf-8")

    save_models_yaml([Slot("a", "Base", "delphi-a", str(gguf))], destino)
    assert yaml.safe_load(destino.read_text(encoding="utf-8"))["models"][0]["key"] == "a"


def test_the_written_file_says_where_it_came_from(tmp_path):
    gguf = tmp_path / "m.gguf"
    _gguf_falso(gguf)
    destino = tmp_path / "models.yaml"
    save_models_yaml([Slot("a", "Base", "delphi-a", str(gguf))], destino)
    assert "Delphi Settings screen" in destino.read_text(encoding="utf-8")
