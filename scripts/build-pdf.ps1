<#
.SYNOPSIS
  Convert an Arabic (RTL) Markdown transcript to PDF via Pandoc -> HTML -> headless Microsoft Edge.
  Writes <name>.html and <name>.pdf next to the input file.

.EXAMPLE
  ./scripts/build-pdf.ps1 samples/barbahari/01/ai-studio/transcript.md -Title "شرح السنة - المجلس الأول"
#>
param(
  [Parameter(Mandatory = $true, Position = 0)]
  [string]$InputFile,
  [string]$Title = "",
  [string]$Css   = (Join-Path $PSScriptRoot "style.css")
)

$ErrorActionPreference = "Stop"

$InputFile = (Resolve-Path $InputFile).Path
$Css       = (Resolve-Path $Css).Path

# --- Locate Pandoc (PATH may not be refreshed right after a winget install) ---
$pandoc = (Get-Command pandoc -ErrorAction SilentlyContinue).Source
if (-not $pandoc) {
  $candidates = @(
    "$env:LOCALAPPDATA\Pandoc\pandoc.exe",
    "$env:ProgramFiles\Pandoc\pandoc.exe"
  )
  $pandoc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $pandoc) { throw "Pandoc not found. Install it with: winget install --id JohnMacFarlane.Pandoc -e" }

# --- Locate Edge ---
$edge = @(
  "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
  "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $edge) { throw "Microsoft Edge not found." }

$dir     = Split-Path $InputFile -Parent
$base    = [IO.Path]::GetFileNameWithoutExtension($InputFile)
$htmlOut = Join-Path $dir "$base.html"
$pdfOut  = Join-Path $dir "$base.pdf"
if (-not $Title) { $Title = $base }

Write-Host "Pandoc: $(& $pandoc --version | Select-Object -First 1)"
Write-Host "[1/2] Markdown -> HTML ($htmlOut)"
& $pandoc $InputFile -s -o $htmlOut `
  -V dir=rtl -V lang=ar `
  --css $Css --embed-resources `
  --metadata title="$Title"
if ($LASTEXITCODE -ne 0) { throw "Pandoc failed with exit code $LASTEXITCODE" }

Write-Host "[2/2] HTML -> PDF ($pdfOut)"
if (Test-Path $pdfOut) { Remove-Item $pdfOut -Force }
$fileUri = ([Uri]$htmlOut).AbsoluteUri
$edgeArgs = @(
  "--headless", "--disable-gpu", "--no-pdf-header-footer",
  "--user-data-dir=`"$env:TEMP\edge-pdf-profile`"",
  "--print-to-pdf=`"$pdfOut`"",
  $fileUri
)
Start-Process -FilePath $edge -ArgumentList $edgeArgs -Wait -NoNewWindow

if (-not (Test-Path $pdfOut)) { throw "Edge did not produce $pdfOut" }
Write-Host ("Done: {0} ({1:N0} KB)" -f $pdfOut, ((Get-Item $pdfOut).Length / 1KB))
