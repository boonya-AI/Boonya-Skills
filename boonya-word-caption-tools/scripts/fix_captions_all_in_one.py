# -*- coding: utf-8 -*-
"""一键完整修复 Word 题注与交叉引用（三步合一）：
1) 手写 图N/表N 题注 -> SEQ 域
2) 全文图/表重新连续编号
3) 同步更新正文 REF 交叉引用的编号缓存

用法:
    python fix_captions_all_in_one.py <输入.docx> [--output <输出.docx>] [--dry-run]

原文件不会被修改，默认输出 xxx_题注全修复.docx。
"""
import sys, io, subprocess
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

HERE = Path(__file__).resolve().parent


def main():
    import argparse
    ap = argparse.ArgumentParser(description='一键修复 Word 题注与交叉引用')
    ap.add_argument('docx')
    ap.add_argument('--output')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    src = Path(args.docx)
    out = Path(args.output) if args.output else src.with_name(src.stem + '_题注全修复.docx')
    py = sys.executable

    # Step 1+2: 转换手写题注 + 重排编号（脚本内部已含重排）
    fix = HERE / 'fix_all_captions.py'
    cmd = [py, str(fix), str(src), '--output', str(out)]
    if args.dry_run:
        cmd.append('--dry-run')
    print('>>> Step 1+2: 转换手写题注 + 全文重排')
    rc = subprocess.run(cmd).returncode
    if rc != 0 or args.dry_run:
        return rc

    # Step 3: 同步交叉引用
    print('\n>>> Step 3: 同步交叉引用编号')
    rc = subprocess.run([py, str(HERE / 'sync_refs.py'), str(out)]).returncode
    if rc != 0:
        return rc

    print(f'\n完成，输出: {out}')
    print('提示：在 Word 中打开后，可全选(Ctrl+A)按 F9 刷新一次域以确保显示一致。')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
