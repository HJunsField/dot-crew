# 알림을 켜고 끈다:  setup.ps1        켜기
#                    setup.ps1 -Remove 끄기
# Claude Code와 Codex 설정에 "끝나면 notify.ps1을 실행" 한 줄씩만 넣고 뺀다. 다른 설정은 그대로 둔다.
param([switch]$Remove)
$ErrorActionPreference = "Stop"
$mark = "dot-crew-notify"
$folder = Join-Path $env:LOCALAPPDATA $mark
$script = (Join-Path $folder "notify.ps1").Replace('\', '/')
$claude = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $env:USERPROFILE ".claude" }
$codex = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE ".codex" }
$utf8 = New-Object Text.UTF8Encoding($false)
$app = "HKCU:\Software\Classes\AppUserModelId\dot-crew.notify"

function Keep-Copy($path) {
    $copy = "$path.before-$mark"
    if ((Test-Path $path) -and -not (Test-Path $copy)) { Copy-Item $path $copy }
}

function Set-Claude {
    $path = Join-Path $claude "settings.json"
    $config = $null
    if (Test-Path $path) {
        try { $config = [IO.File]::ReadAllText($path) | ConvertFrom-Json }
        catch { Write-Host "Claude Code: 설정 파일을 읽지 못해 건드리지 않았어요. 쉼표나 따옴표를 확인하세요. ($path)"; return }
    }
    if (-not $config) { $config = [pscustomobject]@{} }
    if (-not $config.hooks) { $config | Add-Member -Force -NotePropertyName hooks -NotePropertyValue ([pscustomobject]@{}) }
    $groups = @($config.hooks.Stop | Where-Object { $_ -and -not ($_.hooks | Where-Object { $_.command -like "*$mark*" }) })
    if (-not $Remove) {
        $command = "powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`" claude"
        $hook = [pscustomobject]@{ type = "command"; command = $command; async = $true; timeout = 20 }
        $groups += [pscustomobject]@{ hooks = @($hook) }
    }
    if ($groups.Count) { $config.hooks | Add-Member -Force -NotePropertyName Stop -NotePropertyValue $groups }
    else { $config.hooks.PSObject.Properties.Remove("Stop") }
    if (-not @($config.hooks.PSObject.Properties).Count) { $config.PSObject.Properties.Remove("hooks") }
    Keep-Copy $path
    [IO.File]::WriteAllText($path, (ConvertTo-Json -InputObject $config -Depth 100), $utf8)
    Write-Host "Claude Code: $(if ($Remove) { '껐어요' } else { '켰어요' })"
}

function Set-Codex {
    $path = Join-Path $codex "config.toml"
    $lines = @()
    if (Test-Path $path) { $lines = @([IO.File]::ReadAllLines($path)) }
    $lines = @($lines | Where-Object { $_ -notmatch "^\s*notify\s*=.*$mark" })
    if (-not $Remove) {
        # notify는 첫 [표] 앞에 있어야 하고 하나만 둘 수 있다
        foreach ($line in $lines) {
            if ($line -match "^\s*\[") { break }
            if ($line -match "^\s*notify\s*=") {
                Write-Host "Codex: 이미 다른 notify 설정이 있어 건드리지 않았어요. ($path)"
                return
            }
        }
        $words = "powershell", "-NoProfile", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass", "-File", $script, "codex"
        $lines = @("notify = [" + (($words | ForEach-Object { "`"$_`"" }) -join ", ") + "]") + $lines
    }
    Keep-Copy $path
    [IO.File]::WriteAllLines($path, [string[]]$lines, $utf8)
    Write-Host "Codex: $(if ($Remove) { '껐어요' } else { '켰어요' })"
}

if (-not $Remove) {
    New-Item -ItemType Directory -Force $folder | Out-Null
    Copy-Item (Join-Path $PSScriptRoot "notify.ps1"), (Join-Path $PSScriptRoot "icon.png") $folder -Force
}
if (Test-Path $claude) { Set-Claude } else { Write-Host "Claude Code: 설정 폴더가 없어 건너뛰었어요. 깔고 한 번 켠 뒤 다시 실행하세요." }
if (Test-Path $codex) { Set-Codex } else { Write-Host "Codex: 설정 폴더가 없어 건너뛰었어요. 깔고 한 번 켠 뒤 다시 실행하세요." }

# 알림에 이름과 얼굴을 붙이는 자리 (Windows)
if ($Remove) {
    if (Test-Path $app) { Remove-Item $app -Recurse -Force }
    foreach ($file in "notify.ps1", "icon.png") {
        $path = Join-Path $folder $file
        if (Test-Path $path) { Remove-Item $path -Force }
    }
} elseif ($env:OS -eq "Windows_NT") {
    New-Item -Path $app -Force | Out-Null
    Set-ItemProperty $app DisplayName "dot-crew 알림"
    Set-ItemProperty $app IconUri (Join-Path $folder "icon.png")
    powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $folder "notify.ps1") test
    Write-Host "방금 시험 알림을 보냈어요. 이미 켜 둔 Claude Code와 Codex는 다시 켜야 적용돼요."
}
