#!/usr/bin/env bash
# Envia o PromoBot para o servidor e (re)arranca tudo.
# Uso: ./deploy.sh ubuntu@IP_DO_SERVIDOR
set -euo pipefail
HOST="${1:?Indica o servidor, ex.: ./deploy.sh ubuntu@1.2.3.4}"
KEY="${SSH_KEY:-$HOME/.ssh/promobot_oracle}"
SSH="ssh -i $KEY -o StrictHostKeyChecking=accept-new"
rsync -az --delete -e "$SSH" \
  --exclude data --exclude .claude --exclude __pycache__ --exclude .pytest_cache \
  --exclude logo-propostas --exclude tests \
  ./ "$HOST":promobot/
$SSH "$HOST" 'cd promobot && mkdir -p data && sudo docker compose up -d --build && sudo docker compose ps'
