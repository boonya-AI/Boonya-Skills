# 重新生成并安装 Word 题注工具模板
# 用法：右键 -> 使用 PowerShell 运行，或在 PowerShell 中 & .\build.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$sec = "HKCU:\Software\Microsoft\Office\16.0\Word\Security"
$src = Join-Path $root "src\modCaption.bas"
$out = Join-Path $root "CaptionTools.dotm"
$dep = Join-Path $env:APPDATA "Microsoft\Word\STARTUP\CaptionTools.dotm"

$word = $null
$doc = $null

try {
    # 记录原始 VBA 访问设置
    $existing = Get-ItemProperty -LiteralPath $sec -Name AccessVBOM -ErrorAction SilentlyContinue
    $hadValue = $null -ne $existing
    $original = if ($hadValue) { $existing.AccessVBOM } else { $null }

    # 临时开启 VBA 工程访问（注入代码需要）
    New-ItemProperty -LiteralPath $sec -Name AccessVBOM -PropertyType DWord -Value 1 -Force | Out-Null

    # 生成模板并注入宏模块
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $doc = $word.Documents.Add()
    $doc.VBProject.Name = "CaptionTools"
    $mod = $doc.VBProject.VBComponents.Add(1)
    $mod.Name = "modCaption"
    $raw = Get-Content -LiteralPath $src -Raw -Encoding UTF8
    $clean = ($raw -split "`r?`n" | Where-Object { $_ -notmatch '^Attribute VB_' }) -join "`n"
    $mod.CodeModule.AddFromString($clean)

    # 保存为 .dotm (wdFormatXMLTemplateMacroEnabled = 15)
    $doc.SaveAs2($out, 15)
    $doc.Close(0)
    $doc = $null
    $word.Quit()
    [System.Runtime.Interopservices.Marshal]::ReleaseComObject($word) | Out-Null
    $word = $null

    # 部署到启动目录
    Copy-Item -LiteralPath $out -Destination $dep -Force

    Write-Host "OK: 模板已生成并部署到 $dep"
    Write-Host "请重启 Word 生效。"
} finally {
    # 恢复 VBA 访问设置
    if ($hadValue) {
        New-ItemProperty -LiteralPath $sec -Name AccessVBOM -PropertyType DWord -Value $original -Force | Out-Null
    } else {
        Remove-ItemProperty -LiteralPath $sec -Name AccessVBOM -ErrorAction SilentlyContinue
    }
    if ($null -ne $doc) { try { $doc.Close(0) } catch {} }
    if ($null -ne $word) { try { $word.Quit() } catch {} }
}
