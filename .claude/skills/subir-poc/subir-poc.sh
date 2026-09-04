#!/bin/bash
# Sobe tudo que a PoC Morada precisa, na ordem certa.
#
# NADA DISSO SOBE SOZINHO depois de reiniciar o Mac:
#   - o Postgres foi criado a mao em ~/.delphi/pg-dev e nao esta no brew
#     services nem no launchd (`brew services list` mostra "none")
#   - o Ollama aqui e o binario CLI, sem Ollama.app para iniciar no login
#   - o Delphi e um processo de terminal
#
# Sem o Postgres o catalogo some, e TODA chamada de ferramenta devolve
# "catalog_unavailable" — busca, detalhes e fotos param juntas. O sintoma
# aparece como o modelo dizendo que nao encontrou imoveis, tres passos depois
# da causa.
#
# Idempotente: o que ja estiver de pe nao e tocado.

set -u

REPO="$HOME/Documents/WORK/FUTURELAB/delphi"
PGDATA="$HOME/.delphi/pg-dev"
PGCTL="/opt/homebrew/opt/postgresql@14/bin/pg_ctl"
PORTA_PG=5433
PORTA_APP=8000

ok()    { printf "  \033[32m✓\033[0m %s\n" "$1"; }
aviso() { printf "  \033[33m!\033[0m %s\n" "$1"; }
erro()  { printf "  \033[31m✗\033[0m %s\n" "$1"; }

echo
echo "── PoC Morada ─────────────────────────────────────────"

# ── 1. Postgres ────────────────────────────────────────────
if "$PGCTL" -D "$PGDATA" status >/dev/null 2>&1; then
  ok "Postgres já rodando (porta $PORTA_PG)"
else
  echo "  … subindo Postgres"
  "$PGCTL" -D "$PGDATA" -l "$PGDATA/pg.log" \
    -o "-p $PORTA_PG -k $PGDATA -c listen_addresses=127.0.0.1" \
    start >/dev/null 2>&1
  sleep 2
  if "$PGCTL" -D "$PGDATA" status >/dev/null 2>&1; then
    ok "Postgres de pé"
  else
    erro "Postgres NÃO subiu — veja $PGDATA/pg.log"
    erro "sem ele, nenhuma ferramenta de catálogo funciona"
    exit 1
  fi
fi

# ── 2. Ollama ──────────────────────────────────────────────
if curl -s -m 3 http://localhost:11434/api/tags >/dev/null 2>&1; then
  ok "Ollama já rodando"
else
  echo "  … subindo Ollama"
  nohup ollama serve >"$HOME/.delphi/ollama.log" 2>&1 &
  for _ in $(seq 1 20); do
    sleep 1
    curl -s -m 3 http://localhost:11434/api/tags >/dev/null 2>&1 && break
  done
  if curl -s -m 3 http://localhost:11434/api/tags >/dev/null 2>&1; then
    ok "Ollama de pé"
  else
    erro "Ollama NÃO subiu — veja ~/.delphi/ollama.log"
    exit 1
  fi
fi

# Os dois pesos precisam estar registrados. `ollama create` acontece no boot do
# Delphi, mas conferir aqui separa "modelo faltando" de "app com problema".
for modelo in morada-aug-2507 morada-sem-augmentation; do
  if ollama list 2>/dev/null | grep -q "^$modelo"; then
    ok "modelo $modelo presente"
  else
    aviso "modelo $modelo AUSENTE — o Delphi tenta registrar no boot"
  fi
done

# ── 3. Delphi ──────────────────────────────────────────────
if curl -s -m 3 "http://localhost:$PORTA_APP/api/relay/status" >/dev/null 2>&1; then
  ok "Delphi já rodando"
else
  echo "  … subindo Delphi (o primeiro boot registra os GGUF; leva ~1 min)"
  cd "$REPO" || { erro "repo não encontrado em $REPO"; exit 1; }
  DELPHI_PROFILE=morada nohup .venv/bin/delphi >/tmp/delphi_server.log 2>&1 &
  for _ in $(seq 1 60); do
    sleep 3
    curl -s -m 5 "http://localhost:$PORTA_APP/api/relay/status" >/dev/null 2>&1 && break
  done
fi

# ── 4. A checagem que importa ──────────────────────────────
#
# Em arquivo separado, e nao num heredoc: f-string com quote escapada dentro de
# aspas de shell e uma das formas mais faceis de escrever codigo que so quebra
# na hora de usar — foi o que aconteceu na primeira versao disto.
echo
cd "$REPO" 2>/dev/null && .venv/bin/python "$HOME/.delphi/checar-poc.py"

echo
echo "  Abra: http://localhost:$PORTA_APP"
echo "  Recarregue com ⌘⇧R na primeira vez (cache do bundle)."
echo
