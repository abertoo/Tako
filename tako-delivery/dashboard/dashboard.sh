#!/bin/sh
# Genera el dashboard de tokens. Pasa los argumentos tal cual: sh dashboard.sh --abrir
aqui=$(cd "$(dirname "$0")" && pwd) || exit 1
for py in python3 python; do
  if "$py" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
    exec "$py" -I "$aqui/tako_dashboard.py" "$@"
  fi
done
echo "dashboard: hace falta Python 3.10 o posterior en el PATH." >&2
exit 1
