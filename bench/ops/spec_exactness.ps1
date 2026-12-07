# Speculative decoding must not change a greedy answer (roadmap 9.1). Greedy output with the
# drafter and without it has to be identical: verification accepts only what the target model
# would have produced, so the drafter may change the speed and nothing else.
param(
    [string]$Runtime = "C:\coding\ninfer-sm89-unlock\build-134\apps\ninfer-serve.exe",
    [string]$ModelPath = "C:\coding\ninfer-all\runtime\models\Qwen4-Heretic-UD-IQ4_XS-v2-denseonly-Vision-MTP-DFlash2-Q8_0.ninfer",
    [string]$NgramPath = "C:\coding\ninfer-all\runtime\models\Qwen4-35B-A3B-ngram-table-IQ4_NL-ninfer-v3.ninfer",
    [string]$Spec = "dflash2",
    [int]$Port = 18094
)
$ErrorActionPreference = 'Stop'
$prompts = @(
    "Name the capital of France in one word.",
    "Write the first eight prime numbers, comma separated.",
    "In one sentence, what does a KV cache hold?"
)
function Run-Arm([string]$spec) {
    if (Get-Process ninfer-serve -ErrorAction SilentlyContinue) { $null = Wait-Process -Name ninfer-serve -Timeout 5 -ErrorAction SilentlyContinue }
    $argv = @($ModelPath, "--ngram-table", $NgramPath, "--model-id", "qwen4-35b-a3b",
        "--host", "127.0.0.1", "--port", "$Port", "--device", "0", "--max-context", "8192",
        "--max-concurrency", "1", "--prefill-chunk", "1024", "--kv-dtype", "int8",
        "--kv-resident", "4096", "--expert-residency", "device", "--ngram-residency", "ram",
        "--host-cache-mib", "4096", "--device-profile", "auto")
    if ($spec -ne "none") { $argv += @("--spec", $spec, "--draft-tokens", "6", "--draft-min-p", "0.6") }
    $log = Join-Path $env:TEMP ("spec-" + $spec + ".log")
    $p = Start-Process -FilePath $Runtime -ArgumentList (($argv | ForEach-Object { if ($_ -match "\s") { '"' + $_ + '"' } else { $_ } }) -join " ") -WorkingDirectory (Split-Path $Runtime) -RedirectStandardOutput $log -RedirectStandardError ($log + ".err") -WindowStyle Hidden -PassThru
    $answers = @()
    try {
        for ($i = 0; $i -lt 120; $i++) {
            Start-Sleep -Milliseconds 500
            try { $null = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/v1/models" -TimeoutSec 2; break } catch { }
        }
        foreach ($prompt in $prompts) {
            $body = @{ model = "qwen4-35b-a3b"; prompt = $prompt; max_tokens = 48; temperature = 0 }
            $json = ConvertTo-Json -InputObject $body -Depth 8 -Compress
            $r = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/v1/completions" -Method Post -ContentType "application/json" -Body ([Text.Encoding]::UTF8.GetBytes($json)) -TimeoutSec 180
            $answers += $r.choices[0].text
        }
    } finally {
        if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force }
        Start-Sleep -Seconds 2
    }
    return ,$answers
}
$plain = Run-Arm "none"
$drafted = Run-Arm $Spec
for ($i = 0; $i -lt $prompts.Count; $i++) {
    $same = $plain[$i] -eq $drafted[$i]
    Write-Output ("prompt " + ($i + 1) + ": identical=" + $same)
    if (-not $same) {
        Write-Output ("  plain:   " + $plain[$i])
        Write-Output ("  drafted: " + $drafted[$i])
    }
}
