"""A busca de GGUF no Hugging Face — e por que ela e pequena."""

from delphi_app.hub import nome_do_pull, quantizacao_do_arquivo


def test_o_nome_do_pull_e_o_que_o_ollama_entende():
    """`hf.co/{repo}:{quant}` — o Ollama baixa do Hugging Face com isto.

    E o motivo de o Hugging Face nao precisar de cliente de download proprio:
    `POST /api/setup/pull` ja manda o nome cru para o Ollama, que resolve o
    repositorio, baixa, converte e registra. Uma string, nao uma integracao.
    """
    assert (
        nome_do_pull("bartowski/Qwen3-4B-GGUF", "Q4_K_M")
        == "hf.co/bartowski/Qwen3-4B-GGUF:Q4_K_M"
    )


def test_a_quantizacao_sai_do_NOME_DO_ARQUIVO():
    """`Qwen3-4B-Q4_K_M.gguf` -> `Q4_K_M`.

    O Hugging Face nao expoe a quantizacao como campo: ela esta no nome do
    arquivo, por convencao do llama.cpp. Ler o nome e o unico caminho, e por
    isso e uma funcao com teste em vez de um regex enterrado num laco.
    """
    assert quantizacao_do_arquivo("Qwen3-4B-Q4_K_M.gguf") == "Q4_K_M"
    assert quantizacao_do_arquivo("Meta-Llama-3.1-8B-Instruct-Q8_0.gguf") == "Q8_0"
    assert quantizacao_do_arquivo("modelo.IQ2_XXS.gguf") == "IQ2_XXS"
    assert quantizacao_do_arquivo("modelo.f16.gguf") == "f16"


def test_o_prefixo_UD_faz_parte_do_rotulo_e_nao_pode_ser_comido():
    """`modelo.UD-Q4_K_XL.gguf` -> `UD-Q4_K_XL`, com o prefixo.

    Nao ha procedencia "Unsloth" na plataforma — aquela organizacao nao tem
    registry, e o que ela publica esta dentro do proprio Hugging Face. Mas as
    quantizacoes dinamicas `UD-*` aparecem na busca como qualquer outro
    repositorio, e o rotulo do pull inclui o prefixo: `hf.co/{repo}:UD-Q4_K_XL`.

    Se o leitor devolvesse `Q4_K_XL`, a tela ofereceria uma tag que nao existe e
    o pull morreria com a mensagem crua do Ollama. E a ordenacao tem de enxergar
    os bits ATRAS do prefixo, senao a dinamica cai no fim da lista como
    desconhecida.
    """
    from delphi_app.hub import peso_da_quantizacao

    assert quantizacao_do_arquivo("modelo.UD-Q4_K_XL.gguf") == "UD-Q4_K_XL"
    assert quantizacao_do_arquivo("Qwen3-4B-UD-IQ2_M.gguf") == "UD-IQ2_M"
    assert peso_da_quantizacao("UD-Q4_K_XL") == peso_da_quantizacao("Q4_K_M")


def test_o_gguf_PARTIDO_em_varios_arquivos_ainda_conta():
    """`...-BF16-00001-of-00002.gguf` -> `BF16`.

    Encontrado contra o Hugging Face de verdade: num repositorio de 30B, os tres
    unicos arquivos que o leitor perdia eram as duas partes do BF16 e uma
    ternaria. Quantizacao grande e justamente a que nao cabe num arquivo, entao a
    regra "o nome termina em `.gguf`" apagava da lista exatamente as opcoes de
    maior qualidade.

    E o pull nao precisa da parte: `hf.co/{repo}:BF16` resolve o conjunto — o
    Ollama junta. Quem some e a OPCAO na tela, sem erro nenhum aparecer.
    """
    assert (
        quantizacao_do_arquivo("Qwen3-Coder-30B-BF16-00001-of-00002.gguf") == "BF16"
    )
    assert quantizacao_do_arquivo("modelo.Q8_0-00003-of-00003.gguf") == "Q8_0"


def test_as_duas_partes_do_mesmo_peso_sao_UMA_opcao():
    """Duas partes, uma linha na tela.

    Sem isto o BF16 apareceria duas vezes, e os dois botoes mandariam o mesmo
    `pull` — a pessoa leria como "ha duas variantes" e escolheria uma a esmo.
    """
    from delphi_app.hub import quantizacoes_dos_nomes

    achados = quantizacoes_dos_nomes(
        [
            "BF16/modelo-BF16-00001-of-00002.gguf",
            "BF16/modelo-BF16-00002-of-00002.gguf",
            "modelo-Q4_K_M.gguf",
        ]
    )
    assert [q.rotulo for q in achados] == ["Q4_K_M", "BF16"]


def test_a_ternaria_TQ_tambem_e_uma_quantizacao():
    """`TQ1_0` existe, e e a menor de todas.

    Ela nao estava na alternancia `(IQ|Q)\\d`, entao sumia da lista sem aviso.
    Uma quantizacao ausente nao parece defeito: parece um repositorio que nao
    publicou aquela opcao.
    """
    from delphi_app.hub import peso_da_quantizacao

    assert quantizacao_do_arquivo("modelo-UD-TQ1_0.gguf") == "UD-TQ1_0"
    assert peso_da_quantizacao("TQ1_0") < peso_da_quantizacao("IQ1_M")


def test_arquivo_sem_quantizacao_reconhecivel_e_None():
    """`None` e nao um palpite.

    Um repositorio traz `README.md`, `config.json` e as vezes um `.gguf` sem
    sufixo de quantizacao. Devolver um palpite faria a tela oferecer uma
    quantizacao que o pull nao encontra.
    """
    assert quantizacao_do_arquivo("README.md") is None
    assert quantizacao_do_arquivo("modelo-sem-sufixo.gguf") is None
    assert quantizacao_do_arquivo("") is None


def test_a_ordem_das_quantizacoes_vai_da_MENOR_para_a_maior():
    """Ordenar alfabeticamente poria `Q2` depois de `Q1` e antes de `Q4`.

    Parece certo e nao e: `IQ2_XXS` vem antes de `Q2_K`, e `Q4_K_M` antes de
    `Q4_K_S` por alfabeto, quando o que importa e o TAMANHO. Quem escolhe
    quantizacao esta escolhendo quanto de VRAM gastar, e a lista tem de ler
    nessa ordem.
    """
    from delphi_app.hub import peso_da_quantizacao

    ordenadas = sorted(
        ["Q8_0", "Q4_K_M", "IQ2_XXS", "Q6_K", "f16"], key=peso_da_quantizacao
    )
    assert ordenadas == ["IQ2_XXS", "Q4_K_M", "Q6_K", "Q8_0", "f16"]
