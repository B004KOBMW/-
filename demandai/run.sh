#!/usr/bin/env bash
# Запуск DemandAI в Linux/macOS
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  . .venv/bin/activate
  pip install --upgrade pip
  if [ "$(uname)" = "Linux" ]; then pip install torch --index-url https://download.pytorch.org/whl/cpu; fi
  pip install -r requirements.txt
else
  . .venv/bin/activate
fi
echo "Откройте http://localhost:8000  (первый запуск: 1–3 мин на загрузку данных и обучение моделей)"
exec uvicorn app.main:app --host 127.0.0.1 --port 8000
