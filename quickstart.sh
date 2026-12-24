#!/bin/bash
# Smart Stock — one-command quickstart (offline demo).
# Installs backend deps, seeds the bundled demo dataset + scores (no network),
# builds the web UI, and prints the single-URL launch command.
set -e
cd "$(dirname "$0")"

echo "==================================================="
echo "🚀 Smart Stock — Quickstart (offline demo)"
echo "==================================================="

echo "[1/4] Installing backend dependencies..."
python3 -m pip install -r requirements.txt

echo "[2/4] Seeding offline demo data + scores (no network needed)..."
python3 scripts/seed_demo.py

NODE_NEEDED="Node.js 20.19+ or 22.12+"
echo "[3/4] Building the web UI (one-time, needs $NODE_NEEDED)..."
UI_PROBLEM=""
if ! command -v npm >/dev/null 2>&1 || ! command -v node >/dev/null 2>&1; then
    UI_PROBLEM="Node.js/npm not found"
elif ! node -e "const [a,b]=process.versions.node.split('.').map(Number); process.exit((a===20&&b>=19)||(a===22&&b>=12)||a>22?0:1)"; then
    UI_PROBLEM="Node.js $(node -v) is too old for the build tools"
elif ! ( cd frontend/v4 && npm ci && npm run build ); then
    UI_PROBLEM="the UI build failed, see the messages above"
fi

echo ""
if [ -n "$UI_PROBLEM" ]; then
    echo "[4/4] ❌ Not ready: the web UI was NOT built ($UI_PROBLEM)."
    echo "    The backend and the demo data are installed. Install $NODE_NEEDED, then run:"
    echo "    ./quickstart.sh"
    exit 1
fi
echo "[4/4] ✅ Ready. Launch the app (single URL):"
echo "    python3 backend/main.py      →  http://localhost:8000"
echo "  (or just run ./start.sh)"
echo ""
echo "Note: no AI model is bundled, so AI probability shows N/A. For REAL AI"
echo "      (opt-in, slower): python3 scripts/setup_real_ai.py  (syncs full market, then trains)."
echo "      Technical scores already work offline."
