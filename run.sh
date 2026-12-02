#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

if [[ ! -x .venv/bin/python ]]; then
    printf 'Crie o ambiente virtual e instale as dependências conforme o README.md.\n' >&2
    exit 1
fi

exec .venv/bin/python -m uvicorn app.main:app --reload "$@"
