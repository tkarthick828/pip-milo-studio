# Run local verification and build for 09_Good_Habits
# Usage: .\Projects\09_Good_Habits\run_build.ps1

$ErrorActionPreference = "Stop"

$Root = "D:\PipAndMilo_Factory"
$ProjectDir = Join-Path $Root "Projects\09_Good_Habits"
$KeyframesDir = Join-Path $ProjectDir "keyframes"
$ClipsDir = Join-Path $ProjectDir "clips"
$OutputDir = Join-Path $ProjectDir "output"
$PromptsJson = Join-Path $ProjectDir "prompts.json"
$BuildScript = Join-Path $ProjectDir "build_good_habits.py"

Write-Host "`n=== 09_Good_Habits — Pre-Build Verification ===" -ForegroundColor Cyan

# 1. Ensure required folders exist
foreach ($dir in @($KeyframesDir, $ClipsDir, $OutputDir)) {
    if (-not (Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir | Out-Null
        Write-Host "  [CREATED] $dir" -ForegroundColor Yellow
    } else {
        Write-Host "  [OK]      $dir" -ForegroundColor Green
    }
}

# 2. Check FFmpeg / FFprobe / Python
foreach ($tool in @("ffmpeg", "ffprobe", "python")) {
    if (Get-Command $tool -ErrorAction SilentlyContinue) {
        Write-Host "  [OK]      $tool found on PATH" -ForegroundColor Green
    } else {
        Write-Host "  [MISSING] $tool not found on PATH!" -ForegroundColor Red
        exit 1
    }
}

# 3. Verify expected clip files from prompts.json
$prompts = Get-Content -Path $PromptsJson -Raw | ConvertFrom-Json
$missing = @()
Write-Host "`n=== Clip Checklist ($ClipsDir) ===" -ForegroundColor Cyan
foreach ($clip in $prompts.clips) {
    $clipPath = Join-Path $ClipsDir $clip.file
    if (Test-Path $clipPath) {
        $sizeMB = [math]::Round((Get-Item $clipPath).Length / 1MB, 2)
        Write-Host "  [OK]      $($clip.id) - $($clip.file) ($sizeMB MB)" -ForegroundColor Green
    } else {
        Write-Host "  [MISSING] $($clip.id) - $($clip.file)" -ForegroundColor Red
        $missing += $clip.file
    }
}

if ($missing.Count -gt 0) {
    Write-Host "`nStopped: $($missing.Count) clip(s) missing. Place them in $ClipsDir and re-run this script." -ForegroundColor Yellow
    exit 1
}

# 4. Build final video
Write-Host "`n=== Running build_good_habits.py ===" -ForegroundColor Cyan
Set-Location $Root
python $BuildScript
