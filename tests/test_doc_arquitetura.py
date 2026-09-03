"""A arquitetura escrita nao pode divergir do codigo em silencio.

`docs/ARQUITETURA.md` descreve o FLUXO — quem chama quem, o que escreve o que. Ela
cita modulo, prefixo de rota e nome de funcao, e documento que cita codigo
apodrece **sem sintoma**: nada quebra, o texto so passa a mentir com a mesma
autoridade.

O risco e maior que num README porque este arquivo e endereçado a quem vai MEXER
na plataforma — e a quem vai pedir a um agente que mexa. Uma tabela errada aqui
manda alguem procurar o autor de uma escrita no arquivo errado.

Este teste amarra o documento nos pontos em que ele e ESPECIFICO. Onde ele
explica um porque, o teste nao tem o que verificar — e isso e proposital: prosa
sobre motivo nao apodrece do mesmo jeito que um caminho.
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DOC = RAIZ / "docs" / "ARQUITETURA.md"


def _doc() -> str:
    return DOC.read_text(encoding="utf-8")


def test_a_arquitetura_existe_e_aponta_para_a_ontologia():
    """Os dois documentos sao par: entidades la, fluxo aqui.

    Sem o ponteiro, quem chega pelo fluxo nao descobre onde estao as definicoes —
    e passa a inferir do codigo o que ja estava escrito.
    """
    assert DOC.is_file(), f"a arquitetura sumiu de {DOC.relative_to(RAIZ)}"
    t = _doc()
    assert "docs/ONTOLOGIA.md" in t
    assert "frontend/ARCHITECTURE.md" in t
    assert "rodar-delphi" in t, "falta apontar a camada de operacao"


def test_os_modulos_do_DIAGRAMA_de_analise_existem():
    """O diagrama do §5 nomeia os modulos. Um nome errado deixa o mapa mentindo.

    A primeira versao deste teste procurava cada nome no DOCUMENTO INTEIRO e era
    vaga: "decisao" aparece tambem na prosa ("`decisao` nao recalcula nada"),
    entao renomear a linha do diagrama passava verde. Agora ele le so o bloco do
    diagrama, e nos DOIS sentidos — todo nome citado existe, e todo modulo de
    `analysis/` esta citado.
    """
    t = _doc()
    inicio = t.index("verdicts + cases")
    bloco = t[inicio : t.index("```", inicio)]

    citados = set(re.findall(r"├─►\s+(\w+)|└─►\s+(\w+)", bloco))
    citados = {a or b for a, b in citados}
    assert citados, "o diagrama de analise sumiu do documento"

    pasta = RAIZ / "src" / "delphi" / "analysis"
    reais = {f.stem for f in pasta.glob("*.py") if f.stem != "__init__"}

    inventados = citados - reais
    assert inventados == set(), (
        f"o diagrama cita modulo que nao existe: {sorted(inventados)}"
    )
    faltando = reais - citados
    assert faltando == set(), (
        f"modulo de analysis/ que o diagrama nao cita: {sorted(faltando)}"
    )


def test_a_tupla_PIPELINE_do_doc_e_a_do_codigo():
    """Subcomando fora da tupla cai no servidor em silencio.

    O doc registra isso como debito e lista os nomes. Se a tupla crescer e o doc
    nao, quem le vai concluir que o subcomando novo sobe o servidor — e vai
    procurar um bug que nao existe.
    """
    fonte = (RAIZ / "src/delphi_app/__main__.py").read_text(encoding="utf-8")
    bruto = fonte[fonte.index("PIPELINE = (") : fonte.index(")", fonte.index("PIPELINE = ("))]
    do_codigo = set(re.findall(r'"(\w+)"', bruto))

    t = _doc()
    for nome in do_codigo:
        assert f"`{nome}`" in t, (
            f"`{nome}` entrou em PIPELINE e a arquitetura nao o lista"
        )


def test_a_tabela_de_ESCRITA_do_run_nomeia_o_autor_certo():
    """Cada arquivo do run tem UM autor, e a tabela do §4 os lista.

    E a tabela mais facil de apodrecer e a mais caras: ela diz onde procurar
    quando um arquivo do run sai errado. Apontar para o modulo errado custa a
    tarde de quem for investigar.
    """
    t = _doc()
    autores = {
        "data/samples.jsonl": "src/delphi/stages/generate.py",
        "data/verdicts.jsonl": "src/delphi/stages/judge.py",
        "data/annotations.jsonl": "src/delphi_app/annotation_api.py",
        "report.json": "src/delphi/stages/analyze.py",
    }
    for arquivo, autor in autores.items():
        assert arquivo in t, f"a tabela deixou de citar {arquivo}"
        metodo = {
            "data/samples.jsonl": "append_sample",
            "data/verdicts.jsonl": "append_verdict",
            "data/annotations.jsonl": "append_annotation",
            "report.json": "write_report",
        }[arquivo]
        fonte = (RAIZ / autor).read_text(encoding="utf-8")
        assert metodo in fonte, (
            f"a arquitetura diz que {autor} escreve {arquivo}, "
            f"e `{metodo}` nao aparece la"
        )


def test_o_doc_registra_os_DOIS_vocabularios_de_verdicts():
    """O defeito mais silencioso que esta sessao encontrou.

    `verdicts.jsonl` guarda veredito pareado E suficiencia pontual, com a MESMA
    chave. Quem le sem filtrar por `PAIR_PROTOCOLS` colapsa o kappa do juiz — e o
    relatorio passa a culpar o juiz por uma mistura de vocabulario.

    Um documento de arquitetura que descreve o arquivo sem dizer isso convida a
    reintroduzir o bug.
    """
    t = _doc()
    assert "PAIR_PROTOCOLS" in t
    base = (RAIZ / "src/delphi/protocols/base.py").read_text(encoding="utf-8")
    assert "PAIR_PROTOCOLS" in base, "a constante mudou de casa"


def test_o_doc_diz_que_o_nucleo_NAO_importa_a_aplicacao():
    """A fronteira que e testada, e a razao dela.

    Sem esta linha, alguem "resolve" um import circular movendo codigo de
    `delphi_app` para `delphi` e descobre pelo teste, sem entender por que.
    """
    t = _doc()
    assert "não importa `delphi_app`" in t or "nao importa `delphi_app`" in t
    assert "test_delphi_boundary" in t
    assert (RAIZ / "tests/test_delphi_boundary.py").is_file()
