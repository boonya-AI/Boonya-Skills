# -*- coding: utf-8 -*-
"""按文档顺序重排 docx 中 SEQ 题注域的编号，修复重复/回退/断号。

用法:
    python renumber_captions.py <输入.docx> [--output <输出.docx>] [--dry-run]

原理: Word 的题注编号是 SEQ 域的"缓存结果"（w:t 里的数字）。
当从中间插入图/表后，缓存结果可能重复或错乱。本脚本按文档出现顺序，
对"图"和"表"两个序列分别重新计数，把每个域的缓存结果改写为连续编号。
不改动题注文字、图片、表格、交叉引用结构，只改编号数字。
"""

import re
import sys
import io
import shutil
import zipfile
import argparse
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

TOKEN_RE = re.compile(
    r'(<w:fldChar\s+w:fldCharType="(begin|separate|end)"[^>]*/>)'
    r'|(<w:instrText[^>]*>(.*?)</w:instrText>)'
    r'|(<w:t[^>]*>(.*?)</w:t>)',
    re.S,
)


def analyze(xml: str):
    """返回 SEQ 域列表，每项含标签、当前编号、以及结果 w:t 节点的字符区间。"""
    fields = []
    cur = None
    for m in TOKEN_RE.finditer(xml):
        if m.group(2):  # fldChar
            t = m.group(2)
            if t == 'begin':
                cur = {'instr': '', 'result': '', 'result_span': None}
            elif t == 'end':
                if cur is not None:
                    if 'SEQ' in cur['instr']:
                        tag_m = re.search(r'SEQ\s+(\S+)', cur['instr'])
                        tag = tag_m.group(1) if tag_m else '?'
                        fields.append({
                            'tag': tag,
                            'result': cur['result'],
                            'result_span': cur['result_span'],
                        })
                    cur = None
        elif m.group(4) is not None:  # instrText
            if cur is not None:
                cur['instr'] += m.group(4)
        elif m.group(6) is not None:  # w:t
            if cur is not None and cur['result'] == '':
                cur['result'] = m.group(6)
                # 记录这个 w:t 内容在 xml 中的精确位置
                content_start = m.start(6)
                cur['result_span'] = (content_start, content_start + len(m.group(6)))
    return fields


def renumber(xml: str):
    fields = analyze(xml)
    counters = {}
    changes = []
    # 从后往前替换，避免位置偏移；但编号按文档正序分配
    # fields 已是文档正序，先算出每个域应得的新编号
    planned = []
    for f in fields:
        tag = f['tag']
        counters[tag] = counters.get(tag, 0) + 1
        planned.append((f, counters[tag]))

    # 按位置从后往前改写
    for f, new_num in reversed(planned):
        old = f['result'].strip()
        span = f['result_span']
        if span is None:
            continue
        s, e = span
        num_m = re.match(r'(\s*)(\d+)(\s*)', xml[s:e])
        if not num_m:
            continue
        before, after = num_m.group(1), num_m.group(3)
        new_text = f'{before}{new_num}{after}'
        if old != str(new_num):
            changes.append((f['tag'], old, new_num))
        xml = xml[:s] + new_text + xml[e:]
    return xml, fields, list(reversed(changes))


def main():
    ap = argparse.ArgumentParser(description='重排 docx 题注 SEQ 编号')
    ap.add_argument('input', help='输入 docx 路径')
    ap.add_argument('--output', help='输出 docx 路径（默认 输入名_已重排.docx）')
    ap.add_argument('--dry-run', action='store_true', help='只分析不写入')
    args = ap.parse_args()

    src = Path(args.input)
    if not src.is_file():
        print(f'错误: 文件不存在: {src}')
        return 1

    out = Path(args.output) if args.output else src.with_name(src.stem + '_已重排.docx')

    with zipfile.ZipFile(src) as z:
        names = z.namelist()
        xml = z.read('word/document.xml').decode('utf-8')

    fields = analyze(xml)
    from collections import Counter
    print(f'共发现 {len(fields)} 个 SEQ 题注域')
    print('按标签:', dict(Counter(f['tag'] for f in fields)))

    groups = {}
    for f in fields:
        groups.setdefault(f['tag'], []).append(f['result'].strip())
    for tag, nums in groups.items():
        print(f'  序列[{tag}] 原编号: {nums}')

    new_xml, _, changes = renumber(xml)
    print(f'\n将修改 {len(changes)} 处编号:')
    for tag, old, new in changes:
        print(f'  {tag} {old} -> {new}')

    if args.dry_run:
        print('\n[dry-run] 未写入文件')
        return 0

    # 写回 docx（保持其他所有部件不变）
    if out.exists():
        out.unlink()
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == 'word/document.xml':
                data = new_xml.encode('utf-8')
            zout.writestr(item, data)

    print(f'\n已生成: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
