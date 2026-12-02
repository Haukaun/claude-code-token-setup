# Install or update rtk on Windows. Run by `just win-install-rtk`, and with -Update
# by `just win-update-rtk`. Kept as a script file so PowerShell's $variables
# don't pass through the justfile's sh, which would expand them to empty strings.
#
#   install: skip if rtk is on PATH; else `cargo install` if cargo exists; else
#            download the latest release zip into ~\.local\bin and add it to PATH.
#   -Update: update rtk the same way it was installed.
# Both then run `rtk init -g --auto-patch` (the global Claude hook) from here, since a
# freshly added PATH entry isn't visible to the justfile's next line.
param([switch]$Update)
$ErrorActionPreference = 'Stop'

$localBin = Join-Path $env:USERPROFILE '.local\bin'
$cargoBin = Join-Path $env:USERPROFILE '.cargo\bin'
$repo = 'https://github.com/rtk-ai/rtk'

function Install-FromRelease {
    New-Item -ItemType Directory -Force -Path $localBin | Out-Null
    $zip = Join-Path $env:TEMP 'rtk.zip'
    $url = (Invoke-RestMethod https://api.github.com/repos/rtk-ai/rtk/releases/latest).assets |
        Where-Object { $_.name -like '*pc-windows-msvc.zip' } |
        Select-Object -First 1 -ExpandProperty browser_download_url
    if (-not $url) { throw 'No Windows release zip found in the latest rtk release.' }
    Invoke-WebRequest -Uri $url -OutFile $zip
    Expand-Archive -Path $zip -DestinationPath $localBin -Force
    Remove-Item $zip
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (($userPath -split ';') -notcontains $localBin) {
        [Environment]::SetEnvironmentVariable('Path', "$userPath;$localBin", 'User')
    }
    if (($env:PATH -split ';') -notcontains $localBin) { $env:PATH += ";$localBin" }
    Write-Host "Installed rtk.exe to $localBin"
}

function Initialize-Hook {
    $exe = (Get-Command rtk -ErrorAction SilentlyContinue).Source
    if (-not $exe) {
        foreach ($dir in $localBin, $cargoBin) {
            $candidate = Join-Path $dir 'rtk.exe'
            if (Test-Path $candidate) { $exe = $candidate; break }
        }
    }
    if (-not $exe) { throw 'rtk.exe not found after install.' }
    & $exe init -g --auto-patch
}

$cmd = Get-Command rtk -ErrorAction SilentlyContinue

if (-not $Update) {
    if ($cmd) { Write-Host "rtk already installed at $($cmd.Source)." }
    elseif (Get-Command cargo -ErrorAction SilentlyContinue) { cargo install --git $repo }
    else { Install-FromRelease }
}
elseif (-not $cmd) {
    Write-Host 'rtk is not installed. Run: just win-install-rtk'
    exit 1
}
elseif ($cmd.Source.StartsWith($localBin, [StringComparison]::OrdinalIgnoreCase)) {
    Install-FromRelease
}
elseif ($cmd.Source.StartsWith($cargoBin, [StringComparison]::OrdinalIgnoreCase)) {
    cargo install --git $repo --force
}
else {
    Write-Host "rtk at $($cmd.Source) was not installed by this setup. Update it with the tool you installed it with."
}

Initialize-Hook
