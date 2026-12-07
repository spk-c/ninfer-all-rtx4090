# The three cells this session could not finish, in one run, behind a health gate.
#
# The host ran about 22% slower from 15:40 onward and then began hanging 16,384-token requests, so
# these cells were left open. Run this on a host whose 16,384-token base arm reads about 8,900 tok/s:
#   powershell -File bench/ops/sm89_pending_cells.ps1
param(
    [string]$Runtime = "C:\coding\ninfer-sm89-unlock\build-134\apps\ninfer-serve.exe",
    [string]$ModelPath = "C:\coding\ninfer-all\runtime\models\Qwen4-Heretic-UD-IQ4_XS-v2-denseonly-Vision-MTP-DFlash2-Q8_0.ninfer",
    [string]$NgramPath = "C:\coding\ninfer-all\runtime\models\Qwen4-35B-A3B-ngram-table-IQ4_NL-ninfer-v3.ninfer",
    [string]$OutputDir = "C:\coding\ninfer-sm89-unlock\build-unlock\pending-cells",
    [int]$HealthyBase = 8500,
    [int]$KvResident = 32768,
    [int]$HostCacheMib = 20480,
    [switch]$SkipGate
)
$ErrorActionPreference = 'Continue'
New-Item -ItemType Directory -Force $OutputDir | Out-Null
function Run-Cell([string]$mode, [int]$chunk, [string]$round, [int]$generate, [int]$maxContext) {
    $params = @{
        Runtime = $Runtime; ModelPath = $ModelPath; NgramPath = $NgramPath; OutputDir = $OutputDir;
        Mode = $mode; Spec = "dflash2"; Chunk = $chunk; Lengths = "16384"; Round = $round;
        Generate = $generate; MaxContext = $maxContext; HostCacheMib = $HostCacheMib
    }
    & "C:\coding\ninfer-sm89-unlock\bench\ops\sm89_combined_profile.ps1" @params 2>&1 |
        Select-String -SimpleMatch "RESULT" | Select-Object -First 1 | ForEach-Object { $_.Line }
}
# 1. Health gate: the 16,384-token base arm sets the tone for everything after it.
if (-not $SkipGate) {
    $line = Run-Cell "base" 4096 "gate" 32 204800
    $rate = 0.0
    if ($line -match '"prompt_per_second":([0-9.]+)') { $rate = [double]$Matches[1] }
    Write-Output ("gate: 16,384-token base arm reads " + [math]::Round($rate, 0) + " tok/s")
    if ($rate -lt $HealthyBase) {
        Write-Output ("STOP: below " + $HealthyBase + " tok/s, the host is not in a measurable state.")
        exit 1
    }
}
# 2. Chunk 4,096, three order-balanced pairs (roadmap 6.1 third row).
foreach ($pair in 1..3) {
    $first = if ($pair % 2 -eq 1) { "base" } else { "winner" }
    $second = if ($first -eq "base") { "winner" } else { "base" }
    Write-Output (Run-Cell $first 4096 ("c4096-p" + $pair + "-" + $first) 32 204800)
    Write-Output (Run-Cell $second 4096 ("c4096-p" + $pair + "-" + $second) 32 204800)
}
# 3. A fresh union distribution with selective staging and the ledger writing every second.
$env:NINFER_KV_SELECTIVE_STAGE = "1"
$env:NINFER_DISPATCH_LEDGER = "1"
$env:NINFER_DISPATCH_LEDGER_OUT = (Join-Path $OutputDir "union-ledger.json")
$env:NINFER_DISPATCH_LEDGER_INTERVAL_S = "1"
Write-Output (Run-Cell "base" 4096 "union" 64 32768)
$env:NINFER_KV_SELECTIVE_STAGE = ""
$env:NINFER_DISPATCH_LEDGER = ""
$env:NINFER_DISPATCH_LEDGER_OUT = ""
$env:NINFER_DISPATCH_LEDGER_INTERVAL_S = ""
# 4. The 131,000-token cell, three order-balanced pairs, each after the card has been given back.
foreach ($pair in 1..3) {
    foreach ($mode in @("base", "winner")) {
        for ($wait = 0; $wait -lt 60; $wait++) {
            Start-Sleep -Seconds 1
            $used = [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits)
            if ($used -lt 3000) { break }
        }
        $params = @{
            Runtime = $Runtime; ModelPath = $ModelPath; NgramPath = $NgramPath; OutputDir = $OutputDir;
            Mode = $mode; Spec = "dflash2"; Chunk = 4096; Lengths = "131000";
            Round = ("k131-p" + $pair + "-" + $mode); Generate = 32; MaxContext = 131072;
            HostCacheMib = $HostCacheMib
        }
        & "C:\coding\ninfer-sm89-unlock\bench\ops\sm89_combined_profile.ps1" @params 2>&1 |
            Select-String -SimpleMatch "RESULT" | Select-Object -First 1 | ForEach-Object { $_.Line }
    }
}
Write-Output ("done: results in " + $OutputDir)
