#!/bin/bash
# Starts the desk. Same as running these lines yourself in any terminal (Terminal, Antigravity, VS Code).
cd "$(dirname "$0")"
if [ ! -f .env ]; then cp .env.example .env; open -e .env; echo "Add your FRED key and your name + email to .env, save it, then start this again."; exit 0; fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then echo "Needs Python 3.11 or newer (python3 --version shows yours). Get it from python.org."; exit 1; fi
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install -q -r requirements.txt
.venv/bin/python -m pod_desk
