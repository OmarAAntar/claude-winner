$ErrorActionPreference = "Stop"

# Install root is named after the repo (not the skill) so the per-skill junctions
# below never collide with it.
$PluginDir = "$env:USERPROFILE\.claude\skills\claude-winner"
$Venv = "$PluginDir\.venv"

Write-Host "Installing Claude Winner..."

# -- Python version check -----------------------------------------------------
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    Write-Error "Error: python is not on PATH. Install Python 3.10+ and re-run."
    exit 1
}

$pyVer = & python -c "import sys; print('{0}.{1}'.format(sys.version_info[0], sys.version_info[1]))"
$pyOk  = & python -c "import sys; print(1 if sys.version_info >= (3, 10) else 0)"
if ($pyOk -ne "1") {
    Write-Error "Error: Claude Winner requires Python 3.10 or newer. Found Python $pyVer."
    Write-Host  "Install a newer Python (https://www.python.org/downloads/) and re-run."
    exit 1
}

# -- Copy repo into the plugin dir, excluding noisy paths ---------------------
New-Item -ItemType Directory -Force -Path $PluginDir | Out-Null

$source = (Get-Location).Path
$excludedDirs  = @(".git", "__pycache__", ".venv", "node_modules")
$excludedFiles = @("*.pyc", ".DS_Store")

robocopy $source $PluginDir /E /XD @excludedDirs /XF @excludedFiles /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) {
    Write-Error "Error: robocopy failed with exit code $LASTEXITCODE."
    exit 1
}

# -- Bootstrap the virtualenv -------------------------------------------------
& python -m venv $Venv
& "$Venv\Scripts\pip" install --quiet --upgrade pip
& "$Venv\Scripts\pip" install --quiet -r requirements.txt

# -- Register skills ----------------------------------------------------------
$SkillsTarget = "$env:USERPROFILE\.claude\skills"
New-Item -ItemType Directory -Force -Path $SkillsTarget | Out-Null
foreach ($skill in Get-ChildItem -Path "skills" -Directory) {
    $target = Join-Path $SkillsTarget $skill.Name
    if (Test-Path $target) { Remove-Item $target -Force -Recurse }
    New-Item -ItemType Junction -Path $target -Value "$PluginDir\skills\$($skill.Name)" | Out-Null
}

Write-Host "Claude Winner installed. Use /winner <product-url> to start."
