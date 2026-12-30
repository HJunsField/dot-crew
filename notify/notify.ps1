# Claude Code와 Codex가 일을 마칠 때 부른다. 알림 하나를 띄우고 바로 끝난다. 켜 두는 프로그램은 없다.
#   claude: 내용이 표준 입력(JSON)으로 온다
#   codex : 내용이 마지막 인자(JSON)로 온다
param([string]$tool = "claude")
$ErrorActionPreference = "SilentlyContinue"

$raw = ""
if ($tool -eq "claude") {
    $reader = New-Object IO.StreamReader([Console]::OpenStandardInput(), [Text.Encoding]::UTF8)
    $raw = $reader.ReadToEnd()
} elseif ($tool -eq "codex") {
    $raw = "$args"
    # Codex는 대화 제목을 짓는 안쪽 작업이 끝나도 알린다
    if ($raw -like "*Generate a concise, single-line task title*") { exit }
}
$data = $null
try { $data = $raw | ConvertFrom-Json } catch {}

$name = @{ claude = "Claude"; codex = "Codex"; test = "dot-crew" }[$tool]
$title = "$name 작업 완료"
$body = "끝났어요."
if ($tool -eq "test") { $title = "알림을 켰어요"; $body = "작업이 끝나면 이렇게 알려 드려요." }
if ($data.cwd) { $body = "$(Split-Path $data.cwd -Leaf) 에서 끝났어요." }

$icon = ([Uri](Join-Path $PSScriptRoot "icon.png")).AbsoluteUri
$escape = { param($text) [Security.SecurityElement]::Escape($text) }
$xml = "<toast><visual><binding template='ToastGeneric'><text>$(& $escape $title)</text><text>$(& $escape $body)</text>" +
       "<image placement='appLogoOverride' src='$(& $escape $icon)'/></binding></visual></toast>"

[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$document = New-Object Windows.Data.Xml.Dom.XmlDocument
$document.LoadXml($xml)
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("dot-crew.notify").Show(
    (New-Object Windows.UI.Notifications.ToastNotification $document))
