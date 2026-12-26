# Tell the Power BI project where this folder is, before opening powerbi\BidOrWait.pbip.
# Power BI cannot use relative paths, so the folder is stored in the project file.
# Before publishing or committing, put the placeholder back so your folder name is not shared:
#   powershell -ExecutionPolicy Bypass -File scripts\set_powerbi_folder.ps1 -Reset
param([switch]$Reset)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$file = Join-Path $root 'powerbi\BidOrWait.SemanticModel\definition\expressions.tmdl'
$folder = if ($Reset) { 'C:\path\to\BidOrWait\' } else { $root.TrimEnd('\') + '\' }

$text = [IO.File]::ReadAllText($file)
$pattern = '(?m)^(expression ProjectFolder = ")[^"]*(")'
if (-not [regex]::IsMatch($text, $pattern)) { throw "ProjectFolder not found in $file" }
$text = [regex]::Replace($text, $pattern, { param($m) $m.Groups[1].Value + $folder + $m.Groups[2].Value })
[IO.File]::WriteAllText($file, $text, (New-Object Text.UTF8Encoding($false)))
"ProjectFolder is now $folder"
