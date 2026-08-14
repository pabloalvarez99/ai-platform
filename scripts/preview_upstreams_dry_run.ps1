# Preview upstreams dry-run (never production).
# Prints the env names and example values from docs/PREVIEW-UPSTREAMS.md without
# calling `vercel env` or mutating the pax-ai-gateway production project.
#
# Usage:
#   pwsh -File scripts/preview_upstreams_dry_run.ps1
#   pwsh -File scripts/preview_upstreams_dry_run.ps1 -CheckProduction

param(
    [switch]$CheckProduction
)

$ErrorActionPreference = "Stop"
$HostUrl = "https://pax-ai-gateway.vercel.app"

Write-Host "=== P5 preview upstream dry-run (no env writes) ==="
Write-Host "Production project must keep all four *_URL empty (ADR-0004)."
Write-Host ""
Write-Host "Would set Preview (not Production) only:"
Write-Host '  AGENTIC_RAG_URL  = https://pax-agentic-rag.vercel.app'
Write-Host '  MAO_URL          = https://pax-orchestration.vercel.app'
Write-Host '  REPOMIND_URL     = https://pax-repomind.vercel.app'
Write-Host '  PRODUCTION_RAG_URL = <leave empty — no P1 public host>'
Write-Host ""
Write-Host "Local equivalent (does not touch Vercel):"
Write-Host '  $env:AGENTIC_RAG_URL = "https://pax-agentic-rag.vercel.app"'
Write-Host '  $env:MAO_URL = "https://pax-orchestration.vercel.app"'
Write-Host '  $env:REPOMIND_URL = "https://pax-repomind.vercel.app"'
Write-Host '  py -3.12 -m uvicorn gateway.main:app --port 8080'
Write-Host ""
Write-Host "Explicitly NOT run by this script:"
Write-Host "  vercel env add ... production"
Write-Host "  vercel env add ... --environment production"
Write-Host "  any write to production upstream variables"
Write-Host ""

if ($CheckProduction) {
    Write-Host "Checking live production status (read-only)..."
    $resp = Invoke-WebRequest -Uri "$HostUrl/v1/platform/status" `
        -Headers @{ "X-API-Key" = "dev-local" } -UseBasicParsing
    $json = $resp.Content | ConvertFrom-Json
    $services = $json.services
    Write-Host "status=$($resp.StatusCode) gateway=$($services.gateway)"
    Write-Host "rag=$($services.rag) research=$($services.research) mao=$($services.mao) repomind=$($services.repomind)"
    $allUnconfigured = @(
        $services.rag, $services.research, $services.mao, $services.repomind
    ) | ForEach-Object { $_ -eq "unconfigured" }
    if ($allUnconfigured -contains $false) {
        Write-Error "Production is NOT four unconfigured — investigate before any release."
        exit 2
    }
    Write-Host "OK: production still four unconfigured."
}

Write-Host "Dry-run complete. See docs/PREVIEW-UPSTREAMS.md for captain-only live preview steps."
