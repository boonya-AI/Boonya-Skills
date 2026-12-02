Attribute VB_Name = "modCaption"
Option Explicit

' ============================================================
' 题注与交叉引用工具  v1.0
' 项目名 / 模块名固定为 CaptionTools.modCaption，快捷键绑定依赖此名称
' ============================================================

Private Const LABEL_FIGURE As String = "图"
Private Const LABEL_TABLE  As String = "表"

' ---------- 加载时注册快捷键 ----------
Public Sub AutoExec()
    On Error Resume Next
    RegisterKey "InsertCaptionSmart",    BuildKeyCode(wdKeyAlt, wdKeyShift, wdKeyC)
    RegisterKey "UpdateAllCaptionRefs",  BuildKeyCode(wdKeyAlt, wdKeyShift, wdKeyU)
    RegisterKey "InsertCrossRefQuick",   BuildKeyCode(wdKeyAlt, wdKeyShift, wdKeyR)
    On Error GoTo 0
End Sub

Private Sub RegisterKey(ByVal macroName As String, ByVal keyCode As Long)
    Application.KeyBindings.Add _
        KeyCategory:=wdKeyCategoryMacro, _
        Command:="CaptionTools.modCaption." & macroName, _
        KeyCode:=keyCode
End Sub

' ---------- 一键插入题注 ----------
' 光标在表格内 -> 表格题注（上方）；选中图片 -> 图片题注（下方）
Public Sub InsertCaptionSmart()
    On Error GoTo Failed

    Dim labelName As String
    Dim captionPos As WdCaptionPosition

    If Selection.Information(wdWithInTable) Then
        labelName = LABEL_TABLE
        captionPos = wdCaptionPositionAbove
    ElseIf Selection.InlineShapes.Count > 0 Then
        labelName = LABEL_FIGURE
        captionPos = wdCaptionPositionBelow
    ElseIf Selection.ShapeRange.Count > 0 Then
        labelName = LABEL_FIGURE
        captionPos = wdCaptionPositionBelow
    Else
        MsgBox "请先把光标放进表格，或选中一张图片。", vbExclamation, "插入题注"
        Exit Sub
    End If

    EnsureLabel labelName

    Dim titleText As String
    titleText = InputBox("输入题注文字（可留空，只插入编号）：", _
                         "插入" & labelName & "题注")

    Selection.InsertCaption Label:=labelName, Title:=titleText, _
                            TitlePosition:=captionPos, ExcludeLabel:=0
    Exit Sub

Failed:
    MsgBox "插入题注失败：" & Err.Description, vbCritical, "插入题注"
End Sub

Private Sub EnsureLabel(ByVal labelName As String)
    On Error Resume Next
    Dim existing As CaptionLabel
    Set existing = Application.CaptionLabels(labelName)
    If existing Is Nothing Then Application.CaptionLabels.Add Name:=labelName
    On Error GoTo 0
End Sub

' ---------- 一键更新全文题注编号与交叉引用 ----------
Public Sub UpdateAllCaptionRefs()
    On Error GoTo Failed
    Dim doc As Document
    Set doc = ActiveDocument

    Application.ScreenUpdating = False

    ' 覆盖正文、页眉页脚、文本框、脚注尾注等所有 story
    Dim baseStory As Range
    Dim story As Range
    For Each baseStory In doc.StoryRanges
        Set story = baseStory
        Do
            story.Fields.Update
            Set story = story.NextStoryRange
        Loop Until story Is Nothing
    Next baseStory

    doc.Repaginate
    Application.ScreenUpdating = True
    MsgBox "已更新全文题注编号和交叉引用。", vbInformation, "更新完成"
    Exit Sub

Failed:
    Application.ScreenUpdating = True
    MsgBox "更新失败：" & Err.Description, vbCritical, "更新引用"
End Sub

' ---------- 快速插入交叉引用 ----------
Public Sub InsertCrossRefQuick()
    On Error GoTo Failed
    Dialogs(wdDialogInsertCrossReference).Show
    Exit Sub
Failed:
    MsgBox Err.Description, vbCritical, "交叉引用"
End Sub
