$log = "C:\Users\Lenovo\AppData\Local\Temp\test_update_log.txt"
$lines = @()
$src = "E:\DEVELOPMENT-WORKS\TASKS\HR1000E\docs\HR1000E上位机软件改进设计需求规格说明20161130.docx"
$tmp = "C:\Users\Lenovo\AppData\Local\Temp\docx_after_update.docx"
$word = $null
$doc = $null
try {
    Copy-Item -LiteralPath $src -Destination $tmp -Force
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0

    # OpenAndRepair=true (arg 13), ReadOnly=false
    $doc = $word.Documents.Open($tmp, $false, $false, $false, "", "", $false, "", "", 0, $false, $false, $true)
    $lines += "Opened with repair. Fields=$($doc.Fields.Count)"

    # 模拟 UpdateAllCaptionRefs 宏：遍历所有 StoryRanges 更新域
    Application.ScreenUpdating = $false
    foreach ($s in $doc.StoryRanges) {
        $r = $s
        do {
            $r.Fields.Update() | Out-Null
            $r = $r.NextStoryRange
        } while ($null -ne $r)
    }
    $doc.Repaginate()
    $lines += "Fields updated."

    $doc.Save()
    $lines += "Saved: $tmp"
    $doc.Close(0)
    $doc = $null
    $word.Quit()
    [System.Runtime.Interopservices.Marshal]::ReleaseComObject($word) | Out-Null
    $word = $null
    $lines += "TEST_OK"
} catch {
    $lines += "TEST_FAIL: $($_.Exception.Message)"
} finally {
    if ($null -ne $doc) { try { $doc.Close(0) } catch {} }
    if ($null -ne $word) { try { $word.Quit() } catch {} }
    $lines | Set-Content -LiteralPath $log -Encoding UTF8
}
