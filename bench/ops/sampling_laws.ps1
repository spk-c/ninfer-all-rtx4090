# Sampling-law checks (roadmap 9.1): greedy is deterministic, a seed reproduces its stream, a
# temperature actually randomises, and top_k = 1 collapses to greedy. Short prompts only, so this
# runs even when the host prefill rate is poor.
param(
    [string]$Runtime = "C:\coding\ninfer-sm89-unlock\build-134\apps\ninfer-serve.exe",
    [string]$ModelPath = "C:\coding\ninfer-all\runtime\models\Qwen4-Heretic-UD-IQ4_XS-v2-denseonly-Vision-MTP-DFlash2-Q8_0.ninfer",
    [string]$NgramPath = "C:\coding\ninfer-all\runtime\models\Qwen4-35B-A3B-ngram-table-IQ4_NL-ninfer-v3.ninfer",
    [int]$Port = 18092
)
$ErrorActionPreference = 'Stop'
if (Get-Process ninfer-serve -ErrorAction SilentlyContinue) { throw "another server is running" }
$argv = @(
    $ModelPath, "--ngram-table", $NgramPath, "--model-id", "qwen4-35b-a3b",
    "--host", "127.0.0.1", "--port", "$Port", "--device", "0", "--max-context", "8192",
    "--max-concurrency", "1", "--prefill-chunk", "1024", "--kv-dtype", "int8",
    "--kv-resident", "4096", "--expert-residency", "device", "--ngram-residency", "ram",
    "--host-cache-mib", "4096", "--device-profile", "auto"
)
$log = Join-Path $env:TEMP "sampling-laws.log"
$p = Start-Process -FilePath $Runtime -ArgumentList (($argv | ForEach-Object { if ($_ -match "\s") { '"' + $_ + '"' } else { $_ } }) -join " ") -WorkingDirectory (Split-Path $Runtime) -RedirectStandardOutput $log -RedirectStandardError ($log + ".err") -WindowStyle Hidden -PassThru
try {
    for ($i = 0; $i -lt 120; $i++) {
        Start-Sleep -Milliseconds 500
        try { $null = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/v1/models" -TimeoutSec 2; break } catch { }
    }
    function Ask($body) {
        $json = ConvertTo-Json -InputObject $body -Depth 8 -Compress
        $r = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/v1/completions" -Method Post -ContentType "application/json" -Body ([Text.Encoding]::UTF8.GetBytes($json)) -TimeoutSec 180
        return $r.choices[0].text
    }
    $prompt = "List three prime numbers between ten and thirty, separated by commas:"
    function Body([double]$temperature, [int]$seed, [int]$topK) {
        return @{ model = "qwen4-35b-a3b"; prompt = $prompt; max_tokens = 24;
                  temperature = $temperature; seed = $seed; top_k = $topK }
    }
    $greedy = @()
    foreach ($i in 1..3) { $greedy += Ask (Body 0.0 1 0) }
    Write-Output ("greedy runs identical: " + (($greedy | Select-Object -Unique).Count -eq 1))
    $seeded = @()
    foreach ($i in 1..2) { $seeded += Ask (Body 0.9 7 0) }
    Write-Output ("same seed reproduces:  " + ($seeded[0] -eq $seeded[1]))
    $free = @()
    foreach ($seed in 1..6) { $free += Ask (Body 0.9 $seed 0) }
    Write-Output ("distinct samples at T=0.9: " + (($free | Select-Object -Unique).Count) + " of 6")
    $hot = @()
    foreach ($seed in 1..6) { $hot += Ask (Body 1.5 $seed 0) }
    Write-Output ("distinct samples at T=1.5: " + (($hot | Select-Object -Unique).Count) + " of 6")
    $topOne = Ask (Body 0.9 7 1)
    Write-Output ("top_k=1 equals greedy:   " + ($topOne -eq $greedy[0]))
} finally {
    if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force }
}
