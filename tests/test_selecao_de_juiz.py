import pytest

from delphi.run.schema import ModelFingerprint, RunManifest
from delphi.selecao_de_juiz import MINIMO_DE_CALIBRACAO, Divisao, dividir, para_o_manifesto


def test_nenhum_par_esta_nos_DOIS_conjuntos():
    """Escolher o juiz e reportar o kappa no mesmo dado enviesa para cima.

    Escolher entre cinco candidatos o que mais concorda com voce em 20 pares da
    ao vencedor o melhor kappa DAQUELA amostra, e parte disso e sorte — o mesmo
    problema de olhar cinco hipoteses e reportar a melhor. Com 20 pares o efeito
    nao e pequeno.

    A correcao e a que a plataforma ja usa em todo lugar: o conjunto que ESCOLHE
    nao pode ser o que REPORTA.
    """
    fila = [f"p{i}" for i in range(60)]
    d = dividir(fila, n_selecao=20)

    assert len(d.selecao) == 20
    assert len(d.calibracao) == 40
    assert set(d.selecao).isdisjoint(set(d.calibracao))
    assert set(d.selecao) | set(d.calibracao) == set(fila)


def test_a_divisao_e_por_INDICE_e_portanto_reproduzivel():
    """A fila ja e deterministica; a divisao herda isso.

    Dividir por sorteio exigiria guardar a semente do sorteio, e um run que nao
    consegue reconstruir qual par estava em qual conjunto nao e auditavel.
    """
    fila = [f"p{i}" for i in range(30)]
    assert dividir(fila, n_selecao=10) == dividir(fila, n_selecao=10)
    assert dividir(fila, n_selecao=10).selecao == fila[:10]


def test_fila_curta_recusa_em_vez_de_dividir_mal():
    """Sem pares para os dois conjuntos, a resposta e nao.

    Dividir 12 pares em 10 de selecao e 2 de calibracao produziria um kappa
    reportado sobre dois pares — um numero com barra de erro maior que o
    intervalo inteiro, e com aparencia de medida.
    """
    with pytest.raises(ValueError, match="curta"):
        dividir([f"p{i}" for i in range(12)], n_selecao=10)


def test_a_recusa_diz_QUANTO_falta():
    """"Fila curta" sem numero manda a pessoa adivinhar.

    Ela acabou de rotular a mao; a mensagem tem de dizer quantos pares faltam
    para o proximo passo existir.
    """
    with pytest.raises(ValueError) as exc:
        dividir([f"p{i}" for i in range(12)], n_selecao=10)
    assert "12" in str(exc.value)
    assert str(MINIMO_DE_CALIBRACAO) in str(exc.value)


def test_selecao_vazia_e_recusada_e_nao_tratada_como_sem_selecao():
    """`n_selecao=0` nao e "pule a selecao": e chamada errada.

    Devolver a fila inteira como calibracao pareceria funcionar e produziria um
    juiz escolhido por nada. Quem nao quer selecionar nao chama `dividir`.
    """
    with pytest.raises(ValueError, match="selecao"):
        dividir([f"p{i}" for i in range(60)], n_selecao=0)


def test_o_MANIFESTO_grava_qual_par_foi_de_qual_conjunto():
    """Um run que diz "kappa = 0,71" sem dizer se aqueles pares escolheram o
    juiz nao permite a proxima pessoa julgar o numero.

    E a mesma disciplina do pre-registro: o que foi decidido antes fica escrito.
    """
    fila = [f"p{i}" for i in range(60)]
    d = dividir(fila, n_selecao=20)

    m = _manifesto()
    m.judge_selection = para_o_manifesto(d)

    volta = RunManifest.from_dict(m.to_dict())
    assert volta.judge_selection["n_selection"] == 20
    assert volta.judge_selection["selection"] == fila[:20]
    assert volta.judge_selection["calibration"] == fila[20:]


def test_as_chaves_do_manifesto_sao_em_INGLES_como_o_resto_dele():
    """O manifesto e uniformemente ingles, e este campo nao abre excecao.

    Os nomes internos do modulo sao em portugues como o resto do `delphi/`, mas
    misturar dois idiomas dentro de um JSON de proveniencia sobra como ruido para
    sempre — `run_id` e `battery_sha256` ao lado de `selecao` nao se explica para
    quem audita.
    """
    d = para_o_manifesto(dividir([f"p{i}" for i in range(60)], n_selecao=20))
    assert set(d) == {"n_selection", "selection", "calibration"}


def test_manifesto_ANTIGO_sem_a_divisao_continua_valido():
    """Rodadas gravadas antes desta divisao nao viram invalidas.

    O campo entra como opcional porque o contrario reprovaria todo run no disco
    de quem ja usava a plataforma — e um manifesto que nao carrega e pior que um
    manifesto sem um campo novo.
    """
    d = _manifesto().to_dict()
    d.pop("judge_selection", None)
    volta = RunManifest.from_dict(d)
    assert volta.judge_selection == {}
    volta.validate()


def _manifesto() -> RunManifest:
    return RunManifest(
        run_id="r",
        created_at="2026-08-29T00:00:00Z",
        quick=False,
        # `models=[]` seria recusado por `validate`, e com razao: um manifesto
        # sem modelo passaria num teste de presenca de chave e nao serviria.
        models=[
            ModelFingerprint(
                key="a",
                label="Modelo A",
                ollama_name="a:latest",
                gguf_path="/tmp/a.gguf",
                sha256="0" * 64,
            )
        ],
        generation={"n": 1},
        battery_sha256="x",
        profile_sha256="y",
        contamination={"checked": True},
        git_sha="0" * 40,
        git_dirty=False,
        platform={"os": "darwin"},
        acceleration={"gpu": False},
    )
