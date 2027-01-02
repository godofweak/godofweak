[CmdletBinding(SupportsShouldProcess=$true)]
param(
    [string]$RepositoryPath,
    [switch]$Refresh,
    [switch]$Offline,
    [switch]$OpenPreview,
    [string]$ImportLogo,
    [string]$Language
)
$ErrorActionPreference = 'Stop'
$source = $PSScriptRoot

function Find-Python {
    foreach ($name in @('python3', 'python', 'py')) {
        $command = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($command) {
            & $command.Source -B -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>$null
            if ($LASTEXITCODE -eq 0) { return $command.Source }
        }
    }
    throw 'Python 3.11 or newer is required. Install from python.org, then reopen PowerShell.'
}

if ($ImportLogo) {
    if (!$Language -or $RepositoryPath -or $Refresh -or $Offline -or $OpenPreview) {
        throw 'Use -ImportLogo <path> -Language <name> by itself.'
    }
    $logo = (Resolve-Path -LiteralPath $ImportLogo).Path
    if ($PSCmdlet.ShouldProcess($logo, 'Validate and import into assets/solar-logos/custom')) {
        $python = Find-Python
        Push-Location -LiteralPath $source
        try {
            $entry = & $python -B -c 'import json, sys; from pathlib import Path; from solar.cards import import_logo; print(json.dumps({sys.argv[2]: import_logo(Path(''assets/solar-logos''), Path(sys.argv[1]))})[1:-1])' $logo $Language
            if ($LASTEXITCODE -ne 0) { throw 'Logo import failed; existing assets were not replaced.' }
            Write-Host "Add under logos in config/study.jsonc: $entry"
        } finally { Pop-Location }
    }
    return
}

$preview = Join-Path $source 'preview.html'
if ($Refresh -or $Offline -or !(Test-Path -LiteralPath $preview -PathType Leaf)) {
    if ($PSCmdlet.ShouldProcess($source, 'Rebuild local SOLAR PROFILE')) {
        $python = Find-Python
        Push-Location -LiteralPath $source
        try {
            $arguments = @('-B', '-m', 'solar.publish')
            if ($Offline) { $arguments += '--offline' }
            & $python @arguments
            if ($LASTEXITCODE -ne 0) { throw 'SOLAR PROFILE build failed.' }
        } finally { Pop-Location }
    }
}

if ($RepositoryPath) {
    $target = (Resolve-Path -LiteralPath $RepositoryPath).Path
    $top = & git -C $target rev-parse --show-toplevel
    if ($LASTEXITCODE -ne 0 -or !$top -or [IO.Path]::GetFullPath($top) -ne [IO.Path]::GetFullPath($target)) {
        throw 'Specify the root of an existing local Git clone.'
    }
    $origin = & git -C $target remote get-url origin
    $account = (Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $source 'data/solar-state.json') | ConvertFrom-Json).username
    if ($LASTEXITCODE -ne 0 -or $account -notmatch '^[A-Za-z0-9-]{1,39}$' -or $origin -notmatch "^(https://github\.com/|git@github\.com:|ssh://git@github\.com/)$account/$account(\.git)?/?$") {
        throw "The clone must point at the profile repository of the built account: $account."
    }
    $working = & git -C $target status --porcelain
    if ($LASTEXITCODE -ne 0 -or $working) { throw 'The clone has local changes; use a clean clone.' }
    $gitDir = & git -C $target rev-parse --absolute-git-dir
    if ($LASTEXITCODE -ne 0) { throw 'Could not resolve the clone Git directory.' }

    # Explicit public files only: do not copy any local overrides under config/.
    $files = @('.gitignore', 'README.md', 'LICENSE', 'INSTALL.md', 'install.ps1', '.github/workflows/solar-profile.yml', 'data/solar-state.json', 'config/README.md', 'config/profile.jsonc', 'config/study.jsonc', 'config/world.jsonc', 'config/repos.jsonc', 'config/appearance.jsonc')
    foreach ($folder in @('solar', 'tests', 'assets/solar', 'assets/solar-logos')) {
        $files += @(Get-ChildItem -LiteralPath (Join-Path $source $folder) -Recurse -File | Where-Object { $_.FullName -notmatch '[\\/]__pycache__[\\/]' -and $_.Extension -ne '.pyc' } | ForEach-Object { $_.FullName.Substring($source.Length + 1) })
    }
    foreach ($file in $files) {
        $from = Join-Path $source $file
        $to = Join-Path $target $file
        if (!(Test-Path -LiteralPath $from -PathType Leaf)) { throw "Package file missing: $file" }
        if ($file -ne 'README.md' -and (Test-Path -LiteralPath $to)) {
            if (!(Test-Path -LiteralPath $to -PathType Leaf) -or (Get-FileHash -LiteralPath $from).Hash -ne (Get-FileHash -LiteralPath $to).Hash) {
                throw "Refusing to replace a different existing file: $file"
            }
        }
    }
    if ($PSCmdlet.ShouldProcess($target, 'Back up README and copy SOLAR PROFILE files locally (no commit or push)')) {
        $readme = Join-Path $target 'README.md'
        if (Test-Path -LiteralPath $readme -PathType Leaf) {
            $hash = (Get-FileHash -LiteralPath $readme).Hash.ToLowerInvariant()
            $backupDir = Join-Path $gitDir 'solar-profile-backup'
            New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
            $backup = Join-Path $backupDir "README.$hash.md"
            if (!(Test-Path -LiteralPath $backup)) { Copy-Item -LiteralPath $readme -Destination $backup }
            if ((Get-FileHash -LiteralPath $backup).Hash.ToLowerInvariant() -ne $hash) { throw 'README backup failed integrity check.' }
            Write-Host "README backup: $backup"
        }
        foreach ($file in $files) {
            $from = Join-Path $source $file
            $to = Join-Path $target $file
            if ((Test-Path -LiteralPath $to -PathType Leaf) -and (Get-FileHash -LiteralPath $from).Hash -eq (Get-FileHash -LiteralPath $to).Hash) { continue }
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $to) | Out-Null
            Copy-Item -LiteralPath $from -Destination $to
        }
        Write-Host 'Copied locally. Review Git diff before committing or pushing.'
    }
}
if ($OpenPreview -and $PSCmdlet.ShouldProcess($preview, 'Open local preview')) {
    Start-Process -FilePath $preview
}
Write-Host "Preview: $preview"
