# Verify provenance before the Windows packager creates or replaces any assets.
# A generated build-id header alone is insufficient: building test targets can
# refresh it while leaving the six portable launchers from an earlier commit.
function Assert-WindowsReleaseBuildRevision {
    param([string]$RepoRoot, [string]$BuildId, [string]$Revision,
          [bool]$ModifiedSources)
    if ($BuildId -eq 'unknown' -or [string]::IsNullOrWhiteSpace($BuildId)) {
        throw 'Build has no verifiable Git identity; rebuild before packaging'
    }
    $base = $BuildId -replace '-dirty$', ''
    # git rev-parse supports git-describe names, short/full SHAs and exact tags.
    $resolved = @(& git -C $RepoRoot rev-parse --verify --end-of-options "$base^{commit}" 2>$null)
    if ($LASTEXITCODE -ne 0 -or $resolved.Count -ne 1 -or $resolved[0].Trim() -ne $Revision) {
        throw "Build identity $BuildId does not resolve to package source $Revision; rebuild before packaging"
    }
    if ($BuildId.EndsWith('-dirty') -and -not $ModifiedSources) {
        throw 'Dirty build cannot be labeled as a clean source package; rebuild before packaging'
    }
}

function Assert-WindowsReleaseLauncherVersion {
    param([string]$Command, [string]$Version, [string]$BuildId,
          [string]$Reported)
    $expected = "$Command $Version+$BuildId"
    if ($Reported.Trim() -cne $expected) {
        throw "Stale launcher $Command reports '$Reported'; expected '$expected'. Rebuild all portable commands before packaging."
    }
}

function Assert-WindowsReleaseLaunchers {
    param([string]$BuildRoot, [string[]]$Products,
          [string]$Version, [string]$BuildId)
    $savedPath = $env:PATH
    try {
        $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
        foreach ($product in $Products) {
            $exe = Join-Path $BuildRoot $product
            $command = [IO.Path]::GetFileNameWithoutExtension($exe)
            $reported = (& $exe --version) -join "`n"
            if ($LASTEXITCODE -ne 0) { throw "Cannot read version of $exe" }
            Assert-WindowsReleaseLauncherVersion -Command $command -Version $Version -BuildId $BuildId -Reported $reported
        }
    } finally { $env:PATH = $savedPath }
}
