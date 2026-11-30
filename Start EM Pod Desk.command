#!/bin/bash
# Double-click to start the desk. First run installs the Python packages it needs.
cd "$(dirname "$0")"
if [ ! -f .env ]; then cp .env.example .env; open -e .env; echo "Add your FRED key and your name + email to .env, save it, then double-click this file again."; exit 0; fi
python3 -m pip install -q -r requirements.txt
python3 -m pod_desk
