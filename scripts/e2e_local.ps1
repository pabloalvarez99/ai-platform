<#
.SYNOPSIS
    Documents and runs the opt-in end-to-end check against locally running P1-P4 services.

.DESCRIPTION
    This script is never called from CI. It assumes a human has already started the four
    upstream services and the gateway, each from its own repository, in its own terminal.
    Nothing here clones, vendors, or deploys those services.

    Terminal 1 - P1 production-rag        (expected on http://127.0.0.1:8000)
        cd ..\production-rag
        docker compose up -d --build   # P1 needs its own Qdrant; see its README

    Terminal 2 - P2 agentic-rag-research  (expected on http://127.0.0.1:8010)
        cd ..\agentic-rag-research
        .\.venv\Scripts\python -m uvicorn agentic_rag.main:app --port 8010

    Terminal 3 - P3 multi-agent-orchestration (expected on http://127.0.0.1:8030)
        cd ..\multi-agent-orchestration
        .\.venv\Scripts\python -m uvicorn mao.main:app --port 8030

    Terminal 4 - P4 repomind              (expected on http://127.0.0.1:8020)
        cd ..\repomind
        .\.venv\Scripts\python -m uvicorn repomind.main:app --port 8020

    Terminal 5 - P5 gateway               (expected on http://127.0.0.1:8080)
        $env:PRODUCTION_RAG_URL="http://127.0.0.1:8000"
        $env:AGENTIC_RAG_URL="http://127.0.0.1:8010"
        $env:MAO_URL="http://127.0.0.1:8030"
        $env:REPOMIND_URL="http://127.0.0.1:8020"
        .\.venv\Scripts\python -m uvicorn gateway.main:app --port 8080

    The exact module path of each upstream belongs to that repository's README; check there
    if a command above has drifted. Then run this script from the gateway repository root.

.EXAMPLE
    .\scripts\e2e_local.ps1
#>

[CmdletBinding()]
param(
    [string]$GatewayUrl = "http://127.0.0.1:8080",
    [string]$ProductionRagUrl = "http://127.0.0.1:8000",
    [string]$AgenticRagUrl = "http://127.0.0.1:8010",
    [string]$MaoUrl = "http://127.0.0.1:8030",
    [string]$RepomindUrl = "http://127.0.0.1:8020",
    [string]$ApiKey = "dev-local"
)

$ErrorActionPreference = "Stop"

$targets = [ordered]@{
    "P5 gateway"    = $GatewayUrl
    "P1 rag"        = $ProductionRagUrl
    "P2 research"   = $AgenticRagUrl
    "P3 mao"        = $MaoUrl
    "P4 repomind"   = $RepomindUrl
}

$down = @()
foreach ($name in $targets.Keys) {
    $url = "$($targets[$name])/health"
    try {
        Invoke-RestMethod -Uri $url -TimeoutSec 5 | Out-Null
        Write-Host "ok   $name $url"
    }
    catch {
        Write-Host "down $name $url"
        $down += $name
    }
}

if ($down.Count -gt 0) {
    Write-Host ""
    Write-Host "Not running: $($down -join ', '). Start them as documented in this script's header."
    exit 1
}

$env:RUN_PORTFOLIO_E2E = "1"
$env:GATEWAY_URL = $GatewayUrl
$env:PRODUCTION_RAG_URL = $ProductionRagUrl
$env:AGENTIC_RAG_URL = $AgenticRagUrl
$env:MAO_URL = $MaoUrl
$env:REPOMIND_URL = $RepomindUrl
$env:GATEWAY_API_KEYS = $ApiKey

Write-Host ""
Write-Host "Running opt-in E2E against live services (never a CI gate)."
& .\.venv\Scripts\python -m pytest -m e2e -v
exit $LASTEXITCODE
