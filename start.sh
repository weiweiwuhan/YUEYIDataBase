#!/bin/sh
cd "$(dirname "$0")" || exit 1
python3 manage.py ensure-deps || exit 1
exec python3 app.py
