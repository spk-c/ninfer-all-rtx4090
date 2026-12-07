# The prefix cache must not change an answer, and must not serve a stale one (roadmap 8.1/9.1).
# Three greedy requests in one session: the same prompt twice (the second one hits whatever cache
# the first left) and a third that differs, which has to differ in its answer too.
param(
    [string]$Runtime = "C:\coding\ninfer-sm89-unlock\build-134\apps\ninfer-serve.exe",
    [string]$ModelPath = "C:\coding\ninfer-all\runtime\models\Qwen4-Heretic-UD-IQ4_XS-v2-denseonly-Vision-MTP-DFlash2-Q8_0.ninfer",
    [string]$NgramPath = "C:\coding\ninfer-all\runtime\models\Qwen4-35B-A3B-ngram-table-IQ4_NL-ninfer-v3.ninfer",
    [int]$Port = 18096
)
$ErrorActionPreference = 'Stop'
if (Get-Process ninfer-serve -ErrorAction SilentlyContinue) { throw "another server is running" }
$argv = @($ModelPath, "--ngram-table", $NgramPath, "--model-id", "qwen4-35b-a3b",
    "--host", "127.0.0.1", "--port", "$Port", "--device", "0", "--max-context", "8192",
    "--max-concurrency", "1", "--prefill-chunk", "1024", "--kv-dtype", "int8",
    "--kv-resident", "4096", "--expert-residency", "device", "--ngram-residency", "ram",
    "--host-cache-mib", "4096", "--device-profile", "auto")
$log = Join-Path $env:TEMP "cache-neutrality.log"
$p = Start-Process -FilePath $Runtime -ArgumentList (($argv | ForEach-Object { if ($_ -match "\s") { '"' + $_ + '"' } else { $_ } }) -join " ") -WorkingDirectory (Split-Path $Runtime) -RedirectStandardOutput $log -RedirectStandardError ($log + ".err") -WindowStyle Hidden -PassThru
try {
    for ($i = 0; $i -lt 120; $i++) {
        Start-Sleep -Milliseconds 500
        try { $null = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/v1/models" -TimeoutSec 2; break } catch { }
    }
    function Ask([string]$prompt) {
        $body = @{ model = "qwen4-35b-a3b"; prompt = $prompt; max_tokens = 40; temperature = 0 }
        $json = ConvertTo-Json -InputObject $body -Depth 8 -Compress
        $r = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/v1/completions" -Method Post -ContentType "application/json" -Body ([Text.Encoding]::UTF8.GetBytes($json)) -TimeoutSec 240
        return $r.choices[0].text
    }
    $base = "Summarise in one sentence what a KV cache stores in a transformer."
    $first = Ask $base
    $second = Ask $base
    $third = Ask ($base + " Answer in French.")
    Write-Output ("repeat is identical:      " + ($first -eq $second))
    Write-Output ("changed prompt differs:   " + ($first -ne $third))
    Write-Output ("--- first ---")
    Write-Output $first
    Write-Output ("--- third ---")
    Write-Output $third
} finally {
    if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force }
}
