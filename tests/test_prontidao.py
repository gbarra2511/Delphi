"""A checagem de prontidao: tudo que impede, dito de uma vez, antes de gastar.

O teste que carrega mais decisao e `test_dois_modelos_com_o_mesmo_digest...`: e o
unico modo de falha que nao produz sintoma nenhum. O estudo roda, gasta GPU e
API, e devolve um numero bem formatado que nao mede o que a pessoa queria.

O segundo e `test_falta_de_credencial_NAO_impede_generate`. Tratar todo problema
como "bloqueado" mandaria a pessoa resolver chave de API antes de comecar a
gerar — que leva horas e nao usa chave nenhuma.
"""

from __future__ import annotations

from dataclasses import dataclass

from delphi_app.prontidao import (
    AVISA,
    DECIDA,
    IMPEDE,
    avaliar,
    credenciais_configuradas,
    orcar,
)


@dataclass
class FakeJurado:
    key: str
    backend: str


@dataclass
class FakeModelo:
    key: str
    ollama_name: str
    gguf_path: str = ""


@dataclass
class FakePerfil:
    model_keys: tuple = ("a", "b")
    jurors: tuple = ()
    n_samples: int = 3
    swap: bool = True
    gold_fraction: float = 0.25
    design: str = "comparison"


TRES_JURADOS = (
    FakeJurado("j1", "anthropic"),
    FakeJurado("j2", "openai"),
    FakeJurado("j3", "gemini"),
)

TUDO_CONFIGURADO = {"anthropic": True, "openai": True, "gemini": True}


def _avaliar(**kw):
    """O caminho feliz, com o que o teste quiser sobrescrever."""
    base = dict(
        perfil=FakePerfil(jurors=TRES_JURADOS),
        casos=117,
        modelos=[FakeModelo("a", "m-a", "/w/a.gguf"), FakeModelo("b", "m-b", "/w/b.gguf")],
        modelos_no_ollama={"m-a": "digest-a", "m-b": "digest-b"},
        credenciais=TUDO_CONFIGURADO,
        tem_training_ids=True,
        tem_preregistro=True,
    )
    base.update(kw)
    return avaliar(**base)


def _codigos(p) -> set[str]:
    return {c.codigo for c in p.checagens}


# ── o orcamento ─────────────────────────────────────────────────────────────


def test_o_swap_DOBRA_as_chamadas_do_juiz():
    """A linha que surpreende, e que erra a conta por um fator 2.

    Cada par vai ao juri nas DUAS ordens, para medir vies de posicao. Um juri de
    3 com swap sao 6 chamadas por unidade, nao 3 — e quem orca sem isso descobre
    na fatura.
    """
    com = orcar(casos=100, n_samples=3, modelos=2, jurados=3, swap=True, gold_fraction=0.25)
    sem = orcar(casos=100, n_samples=3, modelos=2, jurados=3, swap=False, gold_fraction=0.25)

    assert com.chamadas_de_juiz == 100 * 3 * 3 * 2 == 1800
    assert sem.chamadas_de_juiz == 900
    assert com.chamadas_de_juiz == 2 * sem.chamadas_de_juiz


def test_a_bateria_da_morada_em_numeros():
    """Os numeros reais da PoC, para o orcamento nao ser abstrato."""
    o = orcar(casos=117, n_samples=3, modelos=2, jurados=3, swap=True, gold_fraction=0.25)
    assert o.geracoes == 702
    assert o.chamadas_de_juiz == 2106
    assert o.pares_para_anotar == 29


def test_o_trabalho_HUMANO_e_orcado_junto():
    """A anotacao some das contas quando so se olha GPU e API — e e trabalho seu."""
    o = orcar(casos=40, n_samples=2, modelos=2, jurados=1, swap=True, gold_fraction=0.5)
    assert o.pares_para_anotar == 20


def test_geracao_e_juiz_nao_viram_um_total_unico():
    """Somar os dois esconderia a diferenca que importa.

    GPU e tempo, e tempo se recupera. Chamada paga nao. Um numero so faria as
    duas parecerem a mesma coisa.
    """
    o = orcar(casos=10, n_samples=1, modelos=2, jurados=2, swap=False, gold_fraction=0.1)
    assert (o.geracoes, o.chamadas_de_juiz) == (20, 20)
    assert not hasattr(o, "total")


# ── modelos identicos: o aviso sem sintoma ──────────────────────────────────


def test_dois_modelos_com_o_mesmo_digest_avisam_antes_de_gastar():
    """O modo de falha que nenhuma outra checagem pega.

    Nada quebra: o estudo roda inteiro, gasta horas de GPU e milhares de chamadas
    pagas, e devolve um numero perfeitamente formatado. So que ele mede ruido do
    juiz, e nao diferenca entre modelos.

    Foi o caso real da bateria da Morada: `morada-base` e `morada-aug`
    registrados com nomes diferentes e o mesmo `d6663faacaed`.
    """
    p = _avaliar(modelos_no_ollama={"m-a": "MESMO", "m-b": "MESMO"})

    assert "modelos-identicos" in _codigos(p)
    aviso = next(c for c in p.checagens if c.codigo == "modelos-identicos")
    assert aviso.gravidade == IMPEDE
    assert "'a' and 'b'" in aviso.titulo


def test_modelos_identicos_NAO_impedem_o_estudo():
    """Comparar um modelo com ele mesmo e um controle de identidade legitimo.

    Mesmo peso + mesma seed + execucao sequencial deve dar respostas iguais,
    empates e nenhum vencedor sistematico. Preferencia por um lado seria falha
    do instrumento. Barrar seria proibir o teste de credibilidade mais barato.
    """
    p = _avaliar(modelos_no_ollama={"m-a": "MESMO", "m-b": "MESMO"})
    assert not p.pode_rodar("generate")
    aviso = next(c for c in p.checagens if c.codigo == "modelos-identicos")
    assert aviso.gravidade == IMPEDE
    assert "identity control" in aviso.acao
    assert "ties" in aviso.acao


def test_o_mesmo_gguf_e_pego_com_o_ollama_FORA_do_ar():
    """O atalho que vale quando a pessoa ainda esta montando o estudo.

    E exatamente quando o Ollama costuma estar parado — e quando o aviso ainda
    da tempo de mudar o `models.yaml` antes de qualquer gasto.
    """
    p = _avaliar(
        modelos_no_ollama=None,
        modelos=[
            FakeModelo("a", "m-a", "/w/igual.gguf"),
            FakeModelo("b", "m-b", "/w/igual.gguf"),
        ],
    )
    aviso = next(c for c in p.checagens if c.codigo == "modelos-identicos")
    assert "GGUF" in aviso.titulo


def test_o_digest_ganha_do_caminho():
    """Caminhos diferentes apontando para o mesmo peso ainda sao o mesmo peso.

    Copiar o arquivo e registrar com outro nome nao cria um segundo modelo, e o
    digest e a unica evidencia que enxerga isso.
    """
    p = _avaliar(
        modelos_no_ollama={"m-a": "MESMO", "m-b": "MESMO"},
        modelos=[FakeModelo("a", "m-a", "/w/1.gguf"), FakeModelo("b", "m-b", "/w/2.gguf")],
    )
    aviso = next(c for c in p.checagens if c.codigo == "modelos-identicos")
    assert "digest" in aviso.titulo


def test_modelos_de_verdade_diferentes_nao_avisam_nada():
    assert "modelos-identicos" not in _codigos(_avaliar())


def test_arquiteturas_diferentes_avisam_sem_bloquear_comparacao_descritiva():
    p = _avaliar(
        incompatibilidades_modelos=["Different architectures: a is qwen3, b is phi3."]
    )
    aviso = next(c for c in p.checagens if c.codigo == "modelos-incompativeis")
    assert aviso.gravidade == AVISA
    assert aviso.etapa is None
    assert p.pode_rodar("generate")


def test_falha_ao_ler_gguf_continua_bloqueando_generate():
    p = _avaliar(
        falhas_modelos=[
            "Could not fingerprint model 'a' at '/w/a.gguf': invalid GGUF"
        ]
    )
    bloqueio = next(c for c in p.checagens if c.codigo == "modelos-ilegiveis")
    assert bloqueio.gravidade == IMPEDE
    assert bloqueio.etapa == "generate"
    assert not p.pode_rodar("generate")


def test_controle_de_identidade_declarado_confirma_o_mesmo_digest():
    perfil = FakePerfil(jurors=TRES_JURADOS, design="identity_control")
    p = _avaliar(
        perfil=perfil,
        modelos_no_ollama={"m-a": "MESMO", "m-b": "MESMO"},
    )

    assert "modelos-identicos" not in _codigos(p)
    controle = next(
        c for c in p.checagens if c.codigo == "controle-identidade-confirmado"
    )
    assert controle.gravidade == "ok"
    assert controle.acao is None
    assert p.pode_rodar("generate")


def test_controle_de_identidade_recusa_pesos_diferentes():
    perfil = FakePerfil(jurors=TRES_JURADOS, design="identity_control")
    p = _avaliar(perfil=perfil)

    controle = next(
        c for c in p.checagens if c.codigo == "controle-identidade-invalido"
    )
    assert controle.gravidade == IMPEDE
    assert controle.etapa == "generate"
    assert not p.pode_rodar("generate")


def test_doctor_reconhece_os_dois_slots_do_foundry(monkeypatch):
    from delphi_app import credenciais

    monkeypatch.setattr(credenciais, "situacao", lambda: [])
    monkeypatch.setattr(
        credenciais,
        "situacao_do_compat",
        lambda: type("Status", (), {"configured": True})(),
    )
    monkeypatch.setattr(
        credenciais,
        "situacao_do_foundry",
        lambda: type("Status", (), {"configured": True})(),
    )

    configuradas = credenciais_configuradas()
    assert configuradas["foundry-openai"] is True
    assert configuradas["foundry-claude"] is True


# ── Ollama ──────────────────────────────────────────────────────────────────


def test_ollama_parado_impede_generate_e_diz_o_comando():
    p = _avaliar(modelos_no_ollama=None, modelos=[FakeModelo("a", "m-a")])
    c = next(c for c in p.checagens if c.codigo == "ollama-parado")
    assert c.gravidade == IMPEDE
    assert c.acao == "ollama serve"
    assert not p.pode_rodar("generate")


def test_ollama_PARADO_nao_reclama_de_modelo_ausente():
    """Uma causa, uma checagem.

    Com o Ollama fora, todo modelo esta ausente — e cinco linhas identicas
    esconderiam a unica que importa.
    """
    p = _avaliar(modelos_no_ollama=None)
    assert "modelo-nao-registrado" not in _codigos(p)


def test_a_tag_latest_implicita_do_ollama_e_tolerada():
    """`ollama list` imprime `morada-base:latest`; o models.yaml traz `morada-base`.

    O Ollama trata os dois como o mesmo modelo. Comparar a string crua dizia
    "nao esta instalado" sobre um modelo que estava ali — e o defeito passou
    pelos testes porque as fixtures usavam nomes sem tag dos DOIS lados.

    Encontrado rodando `delphi doctor` na bateria da Morada, minutos depois de
    escrever a checagem.
    """
    p = _avaliar(
        modelos=[FakeModelo("a", "morada-base"), FakeModelo("b", "morada-aug")],
        modelos_no_ollama={"morada-base:latest": "MESMO", "morada-aug:latest": "MESMO"},
    )
    assert "modelo-nao-registrado" not in _codigos(p)
    # E com os nomes casando, o digest volta a ser a evidencia — que e a forte.
    aviso = next(c for c in p.checagens if c.codigo == "modelos-identicos")
    assert "digest" in aviso.titulo


def test_uma_tag_EXPLICITA_diferente_nao_e_o_mesmo_modelo():
    """`qwen:7b` nao vira `qwen:7b:latest`, e nao casa com `qwen:14b`.

    A tolerancia vale so para a tag AUSENTE. Estende-la a qualquer tag faria
    dois modelos de tamanhos diferentes parecerem instalados um pelo outro.
    """
    p = _avaliar(
        modelos=[FakeModelo("a", "qwen:7b"), FakeModelo("b", "qwen:14b")],
        modelos_no_ollama={"qwen:7b": "d1"},
    )
    c = next(c for c in p.checagens if c.codigo == "modelo-nao-registrado")
    assert "qwen:14b" in c.titulo and "qwen:7b" not in c.titulo


def test_ollama_no_ar_SEM_o_modelo_pede_outra_coisa():
    """`{}` e `None` sao situacoes diferentes, e a acao e outra.

    Vazio quer dizer que o Ollama respondeu e nao tem aquele modelo; `None` quer
    dizer que ele nao respondeu. Confundir os dois manda a pessoa rodar
    `ollama serve` num servidor que ja esta de pe.
    """
    p = _avaliar(modelos_no_ollama={})
    assert "ollama-parado" not in _codigos(p)
    c = next(c for c in p.checagens if c.codigo == "modelo-nao-registrado")
    assert "m-a" in c.titulo and "m-b" in c.titulo


# ── jurados ─────────────────────────────────────────────────────────────────


def test_falta_de_credencial_NAO_impede_generate():
    """A distincao que economiza o dia de quem esta comecando.

    Gerar leva horas e nao usa chave nenhuma. Tratar isto como "bloqueado" faria
    a pessoa parar para resolver credencial antes de disparar o que ela ja podia
    ter deixado rodando.
    """
    p = _avaliar(credenciais={})
    assert p.pode_rodar("generate")
    assert not p.pode_rodar("judge")


def test_a_contagem_de_jurados_sem_chave_e_explicita():
    p = _avaliar(credenciais={"anthropic": True})
    c = next(c for c in p.checagens if c.codigo == "jurado-sem-credencial")
    assert "2 of 3" in c.titulo
    assert "gemini" in c.titulo and "openai" in c.titulo
    assert "anthropic" not in c.titulo


def test_um_backend_repetido_no_juri_conta_uma_vez():
    """Tres assentos da mesma familia sao UMA credencial faltando, nao tres."""
    perfil = FakePerfil(
        jurors=(FakeJurado("j1", "openai"), FakeJurado("j2", "openai")),
    )
    c = next(
        c
        for c in _avaliar(perfil=perfil, credenciais={}).checagens
        if c.codigo == "jurado-sem-credencial"
    )
    assert "1 of 1" in c.titulo


# ── os dois portoes ─────────────────────────────────────────────────────────


def test_os_dois_portoes_aparecem_JUNTOS():
    """O ponto do modulo inteiro.

    Antes: voce roda, leva a recusa da contaminacao, resolve, roda de novo, leva
    a recusa do pre-registro. Duas idas ao terminal para aprender duas regras
    que a plataforma ja sabia desde o comeco.
    """
    p = _avaliar(tem_training_ids=False, tem_preregistro=False)
    assert {"contaminacao-nao-checada", "preregistro-ausente"} <= _codigos(p)


def test_um_portao_e_DECISAO_e_nao_impedimento():
    """A correcao que a primeira saida real do `doctor` exigiu.

    Com os dois portoes pendentes e o ambiente inteiro de pe, o resumo dizia
    "da para rodar agora: nada". Falso e desanimador: `--allow-uncontaminated`
    esta a um argumento de distancia e nao ha NADA quebrado.

    Ollama fora do ar e ambiente quebrado — la nao ha o que escolher. Aqui ha, e
    a escolha ja esta na mao de quem le. Apresentar decisao como impedimento faz
    a pessoa procurar o que consertar quando nao ha defeito nenhum, que e
    exatamente a confusao que este modulo existe para acabar.
    """
    p = _avaliar(tem_training_ids=False, tem_preregistro=False)

    assert p.impedimentos == []
    assert p.pode_rodar("generate")
    assert p.pode_rodar("analyze")
    assert [c.codigo for c in p.decisoes_de("generate")] == ["contaminacao-nao-checada"]
    assert [c.codigo for c in p.decisoes_de("analyze")] == ["preregistro-ausente"]


def test_cada_portao_pertence_a_SUA_etapa():
    """Pre-registro nao tem nada a ver com gerar nem com julgar."""
    p = _avaliar(tem_preregistro=False)
    assert p.decisoes_de("generate") == []
    assert p.decisoes_de("judge") == []
    assert p.decisoes_de("analyze")


def test_cada_portao_oferece_as_DUAS_saidas():
    """A publicavel e a exploratoria. Mostrar so a que destrava esconde o custo.

    Quem so ve `--allow-uncontaminated` nao descobre que existe um caminho que
    produz run publicavel — e descobre tarde, quando o run ja esta marcado.
    """
    p = _avaliar(tem_training_ids=False, tem_preregistro=False)
    contaminacao = next(c for c in p.checagens if c.codigo == "contaminacao-nao-checada")
    preregistro = next(c for c in p.checagens if c.codigo == "preregistro-ausente")

    assert "--training-ids" in contaminacao.acao
    assert "--allow-uncontaminated" in contaminacao.acao
    assert "--preregistration" in preregistro.acao
    assert "--exploratory" in preregistro.acao


# ── a forma da saida ────────────────────────────────────────────────────────


def test_o_caminho_feliz_nao_inventa_problema():
    """Alarme sobre nada ensina a ignorar alarme."""
    p = _avaliar()
    assert p.checagens == []
    assert all(p.pode_rodar(e) for e in ("generate", "judge", "analyze"))


def test_a_ordem_e_impedimentos_depois_escolha():
    """A ordem e a leitura: a primeira linha tem de ser a que impede de andar.

    Impedimentos primeiro porque nao ha escolha a fazer enquanto o ambiente nao
    sobe; a decisao exploratoria vem depois.
    """
    p = _avaliar(
        modelos_no_ollama=None,
        modelos=[FakeModelo("a", "m-a", "/w/igual.gguf"), FakeModelo("b", "m-b", "/w/igual.gguf")],
        tem_training_ids=False,
    )
    assert [c.gravidade for c in p.checagens] == [IMPEDE, IMPEDE, DECIDA]


def test_toda_checagem_diz_o_que_fazer():
    """Problema sem acao e reclamacao, nao diagnostico."""
    p = _avaliar(
        modelos_no_ollama=None,
        credenciais={},
        tem_training_ids=False,
        tem_preregistro=False,
    )
    assert p.checagens
    assert all(c.acao for c in p.checagens)


def test_o_orcamento_sai_mesmo_com_tudo_travado():
    """Saber o tamanho do estudo NAO depende de ele poder rodar agora.

    E justamente quando ainda esta tudo por configurar que a pessoa decide se
    vale a pena — e negar o numero ate tudo estar pronto inverteria a ordem.
    """
    p = _avaliar(modelos_no_ollama=None, credenciais={}, tem_training_ids=False)
    assert p.orcamento is not None
    assert p.orcamento.chamadas_de_juiz == 2106
