# Word 题注与交叉引用工具

解决痛点：从中间插入图/表后，忘记用题注和交叉引用，导致后面所有序号错乱。

这个工具把它变成**三个快捷键**，插完图/表顺手按一下即可，序号和引用永远不乱。

另外提供 `scripts\renumber_captions.py`：当文档已经出现重复编号、断号、回退时，直接按文档顺序把图/表题注重排成连续编号（不依赖 Word，中文长路径也能处理）。

## 已安装状态

- 加载项模板：`C:\Users\Lenovo\AppData\Roaming\Microsoft\Word\STARTUP\CaptionTools.dotm`
- 已验证：Word 启动时自动加载（Installed=True），宏自动可用
- 源码：`src\modCaption.bas`（改完运行 `scripts\build.ps1` 重新生成）

> 如果 Word 当前正开着，需**重启 Word** 才会加载新模板。

## 快捷键

| 快捷键 | 功能 |
|---|---|
| `Alt + Shift + C` | 给选中的图/表插入题注 |
| `Alt + Shift + U` | 更新全文题注编号 + 交叉引用 |
| `Alt + Shift + R` | 快速插入交叉引用 |

## 使用方法

### 1. 插入题注（Alt+Shift+C）

- **图片**：单击选中图片 → 按 `Alt+Shift+C` → 输入题注文字（可留空只留编号）→ 确定
  - 自动用「图」标签，题注放在图片**下方**
- **表格**：把光标放进表格任意单元格 → 按 `Alt+Shift+C` → 输入题注文字 → 确定
  - 自动用「表」标签，题注放在表格**上方**

序号由 Word 的 `SEQ` 域自动生成，不用手动编号。

### 2. 插入交叉引用（Alt+Shift+R）

正文中要写"见图 3"时：
1. 光标放到要写引用的位置，输入"见图 "（"图"和空格先打出来）
2. 按 `Alt+Shift+R` 打开交叉引用对话框
3. 引用类型选「图」或「表」，引用内容选「只有标签和编号」
4. 选中目标题注 → 插入

这样引用的是域，不是死文字，序号变了会自动跟着变。

### 3. 更新全文（Alt+Shift+U）—— 关键一步

**任何时候**插入/删除了图或表，或调整了顺序，按一下 `Alt+Shift+U`：

- 全文所有题注序号自动重排（图1、图2、图3… 表1、表2…）
- 所有交叉引用自动更新到新编号

建议**定稿前按一次**，养成习惯就不会错乱了。

## 为什么不会再错乱

- 题注序号 = `SEQ` 域，Word 自动计数
- 交叉引用 = `REF` 域，指向题注的编号
- `Alt+Shift+U` 一次性刷新所有域（含页眉页脚、文本框、脚注）

你不再是手打"图5"，所以不存在数字对不上的问题。

## 修复已错乱的编号（重要）

如果文档**已经**出现重复编号（两个"表10"）、断号（表30 后跳到表34）、回退（图26 后是图25），
按 `Alt+Shift+U` 不一定能修好——因为 Word 的 SEQ 编号结果常常是"缓存值"，没有标脏时不会重算。

这时用 Python 脚本直接重排：

```bash
# 先预览会改哪些编号
python scripts/renumber_captions.py "你的文档.docx" --dry-run

# 生成修复版（原文件不动，输出 xxx_已重排.docx）
python scripts/renumber_captions.py "你的文档.docx"
# 或指定输出
python scripts/renumber_captions.py "你的文档.docx" --output "修复版.docx"
```

它按文档出现顺序，对「图」「表」两个序列分别重新计数，把每个 SEQ 域的编号改写为连续值；
不动题注文字、图片、表格和交叉引用结构。

配套分析脚本 `scripts/analyze_seq2.py` 可查看某文档里图/表编号的重复、断号、回退情况：

```bash
python scripts/analyze_seq2.py "你的文档.docx"
```

> 注意快捷键是 **Alt+Shift+U**（不是 Ctrl+Shift+U）。Ctrl+Shift+U 在 Word 里是别的命令，按了不会运行宏。

## 重新生成模板（改了源码后）

源码在 `src\modCaption.bas`。修改后运行 `scripts\build.ps1`（用 PowerShell），会：
1. 临时开启 VBA 工程访问
2. 重新生成 `CaptionTools.dotm`
3. 部署到启动目录
4. 恢复注册表原值

然后**重启 Word** 生效。

## 故障排查

- **快捷键没反应**：确认 Word 已重启；确认 `CaptionTools.dotm` 在启动目录且未被禁用（文件 → 选项 → 加载项 → 管理"Word 加载项"）
- **提示宏被禁用**：文件 → 选项 → 信任中心 → 信任中心设置 → 宏设置，选"禁用宏但发出通知"，打开时点"启用内容"（本模板所在启动目录已加入受信任位置，通常不会提示）
- **题注标签想改成别的**：编辑 `src\modCaption.bas` 顶部的 `LABEL_FIGURE` / `LABEL_TABLE` 常量后重新生成
