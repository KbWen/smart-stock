# Smart Stock - one-command quickstart (offline demo).
# Installs backend deps, seeds the bundled demo dataset + scores (no network),
# builds the web UI, and prints the single-URL launch command.
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

# "Stop" does not cover programs: a failed pip or npm only sets $LASTEXITCODE.
function Assert-Success($What) {
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "[ERROR] $What failed (exit code $LASTEXITCODE), see the messages above."
        exit 1
    }
}

Write-Host "==================================================="
Write-Host "Smart Stock - Quickstart (offline demo)"
Write-Host "==================================================="

Write-Host "[1/4] Installing backend dependencies..."
python -m pip install -r requirements.txt
Assert-Success "Installing the backend dependencies"

Write-Host "[2/4] Seeding offline demo data + scores (no network needed)..."
python scripts/seed_demo.py
Assert-Success "Seeding the demo data"

$NodeNeeded = "Node.js 20.19+ or 22.12+"
Write-Host "[3/4] Building the web UI (one-time, needs $NodeNeeded)..."
$UiProblem = ""
if (-not (Get-Command npm -ErrorAction SilentlyContinue) -or -not (Get-Command node -ErrorAction SilentlyContinue)) {
    $UiProblem = "Node.js/npm not found"
} else {
    node -e "const [a,b]=process.versions.node.split('.').map(Number); process.exit((a===20&&b>=19)||(a===22&&b>=12)||a>22?0:1)"
    if ($LASTEXITCODE -ne 0) {
        $UiProblem = "Node.js $(node -v) is too old for the build tools"
    } else {
        Push-Location frontend/v4
        try {
            npm ci
            if ($LASTEXITCODE -eq 0) { npm run build }
            if ($LASTEXITCODE -ne 0) { $UiProblem = "the UI build failed, see the messages above" }
        } finally {
            Pop-Location
        }
    }
}

Write-Host ""
if ($UiProblem) {
    Write-Host "[4/4] Not ready: the web UI was NOT built ($UiProblem)."
    Write-Host "    The backend and the demo data are installed. Install $NodeNeeded, then run:"
    Write-Host "    .\quickstart.ps1"
    exit 1
}
Write-Host "[4/4] Ready. Launch the app (single URL):"
Write-Host "    python backend/main.py      ->  http://localhost:8000"
Write-Host "  (or just run .\start.ps1)"
Write-Host ""
Write-Host "Note: no AI model is bundled, so AI probability shows N/A. For REAL AI"
Write-Host "      (opt-in, slower): python scripts/setup_real_ai.py  (syncs full market, then trains)."
Write-Host "      Technical scores already work offline."
