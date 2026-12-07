param([ValidateSet("dflash2","mtp","none")][string]$Spec="dflash2",[ValidateSet("base","lt","mmq","moe","exact","all","exact-moe","exact-lt","exact-mmq","hc","sparse","fixed","winner")][string]$Mode="base",[string]$Lengths="16384",[int]$Chunk=1024,[string]$Round="A",[switch]$SelectiveStage,[switch]$LeaveStagingUnset,[int]$DraftTokens=6,[int]$Generate=128,[switch]$Adaptive,[string]$KvDtype='int8',[int]$MaxContext=204800,[int]$HostCacheMib=20480,[Parameter(Mandatory=$true)][string]$Runtime,[Parameter(Mandatory=$true)][string]$ModelPath,[Parameter(Mandatory=$true)][string]$NgramPath,[Parameter(Mandatory=$true)][string]$OutputDir)
$ErrorActionPreference='Stop'
if ($SelectiveStage -and $LeaveStagingUnset) {
 throw '-SelectiveStage and -LeaveStagingUnset are mutually exclusive'
}
$bin=(Resolve-Path -LiteralPath $Runtime).Path
$dir=[IO.Path]::GetFullPath($OutputDir)
New-Item -ItemType Directory -Force $dir | Out-Null
$selective = if ($SelectiveStage) { '1' } else { '0' }
$stagingTag = if ($LeaveStagingUnset) { 'unset' } else { $selective }
$adaptiveTag = if ($Adaptive) { 'ad' } else { 'fx' }
$tag="$Round-$Spec-$Mode-c$Chunk-k$DraftTokens-g$Generate-$adaptiveTag-sel$stagingTag"
$port=18080
if(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue){throw 'Benchmark port occupied'}
if(Get-Process ninfer,ninfer-serve -ErrorAction SilentlyContinue){throw 'Another NInfer process is running; will not stop it'}
$model=(Resolve-Path -LiteralPath $ModelPath).Path
$ngram=(Resolve-Path -LiteralPath $NgramPath).Path
$names=@('UNLOCK_LT','MMQ_TUNE','MOE_TUNE','FIXED_TUNE','SPARSE_TUNE','SPARSE_STREAM_TUNE','HC_TUNE','HC_FUSE')
# 'exact' and 'all' keep SPARSE_STREAM_TUNE and (for 'exact') FIXED_TUNE so they stay the arms the
# published tables name; the two switches execute nothing at these widths, so they change no time.
$exact=@('FIXED_TUNE','SPARSE_TUNE','SPARSE_STREAM_TUNE','HC_TUNE','HC_FUSE')
# Every switch the production path was measured to execute (docs/performance/rtx4090-dispatch-coverage-2026-12-07.md).
# MMQ_TUNE and SPARSE_STREAM_TUNE are absent: no real call shape reaches either, so carrying them
# in a profile only misdescribes what ran.
# FIXED_TUNE has no call at chunk 4096 and no measured effect anywhere, so it left the bundle.
# HC_TUNE stays although its own tiles do not fire there: dropping it costs the fused path its gain
# (measured: 8,480.0 against 8,467.9 tok/s without it, where the full bundle gave +3.1%).
$winner=@('SPARSE_TUNE','HC_TUNE','HC_FUSE')
$enabled=switch($Mode){
 'base' {}
 'lt' {'UNLOCK_LT'}
 'mmq' {'MMQ_TUNE'}
 'moe' {'MOE_TUNE'}
 'exact' {$exact}
 'all' {$names}
 'exact-moe' {$exact;'MOE_TUNE'}
 'exact-lt' {$exact;'UNLOCK_LT'}
 'exact-mmq' {$exact;'MMQ_TUNE'}
 'hc' {'HC_TUNE';'HC_FUSE'}
 'sparse' {'SPARSE_TUNE'}
 'fixed' {'FIXED_TUNE'}
 'winner' {$winner}
}
$settings=@{}
foreach($name in $names){
 $v=if($name -in @($enabled)){'1'}else{'0'}
 [Environment]::SetEnvironmentVariable("NINFER_SM89_$name",$v,'Process')
 $settings[$name]=$v
}
# Clear inherited overrides when measuring the engine default.
if($LeaveStagingUnset){
  Remove-Item Env:NINFER_KV_SELECTIVE_STAGE -ErrorAction SilentlyContinue
  $settings['KV_SELECTIVE_STAGE']='unset'
} else {
  [Environment]::SetEnvironmentVariable('NINFER_KV_SELECTIVE_STAGE',$selective,'Process')
  $settings['KV_SELECTIVE_STAGE']=$selective
}
$settings|ConvertTo-Json|Set-Content "$dir\$tag.flags.json"
$argv=@($model,'--ngram-table',$ngram,'--model-id','qwen4-35b-a3b','--host','127.0.0.1','--port',"$port",'--device','0','--max-context',"$MaxContext",'--max-concurrency','1','--prefill-chunk',"$Chunk",'--kv-dtype',"$KvDtype",'--kv-resident','32768','--expert-residency','device','--ngram-residency','ram','--host-cache-mib',"$HostCacheMib",'--device-profile','auto','--spec',$Spec,'--cuda-graph','--default-max-tokens','256','--default-reasoning-effort','none','--log-level','info','--log-colours','off','--log-stats-panel','off','--request-log-jsonl',"$dir\$tag.requests.jsonl")
if($Spec -ne 'none'){$argv+=@('--draft-tokens',"$DraftTokens",'--draft-min-p','0.6')}
if($Adaptive){$argv+=@('--adaptive-mtp')}
$stdout="$dir\$tag.stdout.log";$stderr="$dir\$tag.stderr.log"
$argv -join ' ' | Set-Content "$dir\$tag.args.txt"
 $telemetry=Start-Process -FilePath (Get-Command nvidia-smi).Source -ArgumentList @("--query-gpu=timestamp,memory.used,power.draw,temperature.gpu,clocks.sm,clocks.mem,utilization.gpu,utilization.memory","--format=csv","-lms","250") -RedirectStandardOutput "$dir\$tag.gpu.csv" -RedirectStandardError "$dir\$tag.gpu.err" -WindowStyle Hidden -PassThru
$p=Start-Process -FilePath $bin -ArgumentList (($argv | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' ') -WorkingDirectory (Split-Path $bin) -RedirectStandardOutput $stdout -RedirectStandardError $stderr -WindowStyle Hidden -PassThru
function Post($path,$body,$timeout=240){
 $json=ConvertTo-Json -InputObject $body -Depth 10 -Compress
 Invoke-RestMethod -Uri "http://127.0.0.1:$port$path" -Method Post -ContentType 'application/json' -Body ([Text.Encoding]::UTF8.GetBytes($json)) -TimeoutSec $timeout
}
function Save($obj,$file){$obj|ConvertTo-Json -Depth 20|Set-Content -Encoding UTF8 $file}
try{
 $deadline=(Get-Date).AddSeconds(150)
 do{
  $p.Refresh();if($p.HasExited){throw "server exited $($p.ExitCode)"}
  try{$health=Invoke-RestMethod "http://127.0.0.1:$port/health" -TimeoutSec 2;if($health.status -eq 'ok'){break}}catch{}
  Start-Sleep -Seconds 2
 }while((Get-Date) -lt $deadline)
 if($health.status -ne 'ok'){throw 'server readiness timeout'}
 Write-Output "READY $tag"
 $warm=Post '/completion' @{prompt='def fibonacci(n):';n_predict=16;temperature=0;seed=123;cache_prompt=$false;ignore_eos=$true}
 Save $warm "$dir\$tag-warm.json"
 Write-Output ("WARM "+($warm.timings|ConvertTo-Json -Compress))
 $sb=New-Object Text.StringBuilder
 $max=($Lengths.Split(',')|ForEach-Object{[int]$_}|Measure-Object -Maximum).Maximum
 for($i=0;$sb.Length -lt $max*8;$i++){
  [void]$sb.AppendLine("def transform_$i(value): return (value * $($i%97+1) + $($i%123)) % 65521 # fixture row $i")
 }
 $all=(Post '/tokenize' @{content=$sb.ToString()} 90).tokens
 $suffix=(Post '/tokenize' @{content=([char]10+'# Implement binary search over a sorted integer list. Python code:'+[char]10+'def binary_search(a, target):'+[char]10)}).tokens
 foreach($s in $Lengths.Split(',')){
  $n=[int]$s;if($all.Count -lt $n){throw 'not enough prompt tokens'}
  $ids=@($all[0..($n-$suffix.Count-1)])+@($suffix)
  $gpuBefore=(& nvidia-smi --query-gpu=memory.used,power.draw,temperature.gpu --format=csv,noheader|Out-String).Trim()
  $sw=[Diagnostics.Stopwatch]::StartNew()
  $r=Post '/completion' @{prompt=$ids;n_predict=$Generate;temperature=0;seed=123;cache_prompt=$false;ignore_eos=$true} 550
  $sw.Stop()
  $gpuAfter=(& nvidia-smi --query-gpu=memory.used,power.draw,temperature.gpu --format=csv,noheader|Out-String).Trim()
  Save @{mode=$Mode;flags=$settings;spec=$Spec;chunk=$Chunk;configured_context=$MaxContext;requested_prompt_tokens=$n;wall_seconds=$sw.Elapsed.TotalSeconds;gpu_before=$gpuBefore;gpu_after=$gpuAfter;response=$r} "$dir\$tag-$n.json"
  Write-Output ("RESULT $tag N=$n "+($r.timings|ConvertTo-Json -Compress))
 }
 $tasks=@(
  @{id='python-slice';question='What does Python print? print([0,1,2,3,4][::-2]) Reply with only the exact printed list.';expected='[4, 2, 0]'},
  @{id='python-bit';question='What decimal integer does Python print? print((29 & 14) ^ 3) Reply with only the integer.';expected='15'},
  @{id='python-set';question='What decimal integer does Python print? print(len(set([1,1,2,3]) & {2,3,4})) Reply with only the integer.';expected='2'}
 )
 foreach($task in $tasks){
  $r=Post '/v1/chat/completions' @{model='qwen4-35b-a3b';messages=@(@{role='user';content=$task.question});max_tokens=64;temperature=0;seed=123;reasoning_effort='none';stream=$false}
  Save @{task=$task;response=$r} "$dir\$tag-quality-$($task.id).json"
  Write-Output ("QUALITY $($task.id) "+$r.choices[0].message.content)
 }
}finally{
 $p.Refresh();if(!$p.HasExited){Stop-Process -Id $p.Id -Force; $p.WaitForExit()}
 $telemetry.Refresh();if(!$telemetry.HasExited){Stop-Process -Id $telemetry.Id -Force}
 Get-Content $stderr -Tail 10 -ErrorAction SilentlyContinue
}
