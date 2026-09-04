from pathlib import Path


ROOT = Path(__file__).parents[1] / "frontend" / "src"


def _source(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_juri_nao_chama_inconsistencia_de_empate_e_exibe_rotulos_completos():
    source = _source("features/arena/components/SalaDoJuri.tsx")

    assert 'v.winner === "empate"' in source
    assert "t.juri.semVeredito" in source
    assert 'texto={`A — ${rotuloA}`}' in source
    assert 'texto={`B — ${rotuloB}`}' in source
    assert "{assento.label}" in source


def test_ultimo_par_da_anotacao_tem_acao_de_conclusao():
    source = _source("features/annotate/components/Annotate.tsx")

    assert "a.completed + 1 >= a.total" in source
    assert "t.label.concluir" in source


def test_controles_que_crescem_nao_criam_scroll_horizontal_ou_overlay_infinito():
    arena = _source("features/arena/ArenaPage.tsx")
    routing = _source("features/relay/RelayPage.tsx")

    assert "max-h-[min(70vh,32rem)]" in arena
    assert "overflow-y-auto" in arena
    assert 'className="ml-auto flex flex-wrap items-center justify-end gap-3"' in routing
