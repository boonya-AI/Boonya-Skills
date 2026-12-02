# -*- coding: utf-8 -*-
"""完整修复 docx 题注体系：
1) 把纯文本的"图N/表N"题注转成真正的 SEQ 域；
2) 按文档顺序对图/表两个序列统一重编号（连续、无重复）；
3) 根据书签映射，同步更新正文交叉引用 REF 域显示的编号。

用法:
    python fix_all_captions.py <输入.docx> [--output <输出.docx>] [--dry-run]
"""
import re, sys, io, zipfile, argparse
from pathlib import Path
from collections import Counter, defaultdict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

TOKEN_RE = re.compile(
    r'(<w:fldChar\s+w:fldCharType="(begin|separate|end)"[^>]*/>)'
    r'|(<w:instrText[^>]*>(.*?)</w:instrText>)'
    r'|(<w:t[^>]*>(.*?)</w:t>)',
    re.S,
)
PARA_RE = re.compile(r'<w:p\b.*?</w:p>', re.S)
RPR_RE = re.compile(r'<w:rPr>.*?</w:rPr>', re.S)
BOOKMARK_RE = re.compile(r'<w:bookmarkStart[^>]*w:name="([^"]+)"[^>]*/>')


def plain_text(p):
    return ''.join(re.findall(r'<w:t[^>]*>(.*?)</w:t>', p, re.S))


def step1_convert_manual(xml):
    """把手写 图N/表N 题注段落的编号文字换成 SEQ 域。返回(新xml, 转换列表)。"""
    paras = list(PARA_RE.finditer(xml))
    converted = []
    # 从后往前替换，避免位置偏移
    for m in reversed(paras):
        p = m.group(0)
        if 'SEQ' in p:
            continue
        text = plain_text(p).strip()
        mm = re.match(r'^(图|表)\s*(\d+)\s*(.*)$', text)
        if not mm:
            continue
        kind, num, desc = mm.group(1), mm.group(2), mm.group(3)

        # 找到编号数字所在的 w:t：按文档顺序拼接 w:t，定位 "图/表" 之后第一个含数字的 run
        runs = list(re.finditer(r'(<w:r\b[^>]*>)(.*?)(</w:r>)', p, re.S))
        num_run_idx = None
        seen_label = False
        for ri, r in enumerate(runs):
            rt = ''.join(re.findall(r'<w:t[^>]*>(.*?)</w:t>', r.group(2), re.S))
            if not seen_label:
                if rt.strip().startswith(kind):
                    seen_label = True
                    # 同一个 run 里既有"图"又有数字
                    if re.search(r'\d', rt):
                        num_run_idx = ri
                        break
                continue
            if re.search(r'\d', rt):
                num_run_idx = ri
                break
        if num_run_idx is None:
            continue

        target = runs[num_run_idx]
        run_full = target.group(0)
        rpr_m = RPR_RE.search(run_full)
        rpr = rpr_m.group(0) if rpr_m else ''

        # 构造 SEQ 域：保留标签文字，把数字替换为域
        # 先看这个 run 里"图/表"文字和数字的相对位置
        inner = target.group(2)
        ts = list(re.finditer(r'<w:t[^>]*>(.*?)</w:t>', inner, re.S))
        # 重建这个 run：保留非数字部分文字，数字部分换成域
        new_parts = []
        field = (
            f'<w:r>{rpr}<w:fldChar w:fldCharType="begin"/></w:r>'
            f'<w:r>{rpr}<w:instrText xml:space="preserve"> SEQ {kind} \\* ARABIC </w:instrText></w:r>'
            f'<w:r>{rpr}<w:fldChar w:fldCharType="separate"/></w:r>'
            f'<w:r>{rpr}<w:t>{num}</w:t></w:r>'
            f'<w:r>{rpr}<w:fldChar w:fldCharType="end"/></w:r>'
        )
        for t in ts:
            content = t.group(1)
            if re.search(r'\d', content):
                # 去掉数字及紧随的空格，保留其余文字
                cleaned = re.sub(r'\s*\d+\s*', '', content)
                if cleaned.strip():
                    new_parts.append(f'<w:r>{rpr}<w:t xml:space="preserve">{cleaned}</w:t></w:r>')
                new_parts.append(field)
            else:
                new_parts.append(f'<w:r>{rpr}<w:t xml:space="preserve">{content}</w:t></w:r>')
        if not new_parts:
            new_parts.append(field)
        replacement = ''.join(new_parts)

        new_p = p[:target.start()] + replacement + p[target.end():]
        xml = xml[:m.start()] + new_p + xml[m.end():]
        converted.append((kind, num, desc[:20]))

    return xml, list(reversed(converted))


def collect_seq_fields(xml):
    """按文档顺序收集所有 SEQ 域，记录书签与结果区间。"""
    fields = []
    cur = None
    bookmarks = set(BOOKMARK_RE.findall(xml))
    for m in TOKEN_RE.finditer(xml):
        if m.group(2):
            t = m.group(2)
            if t == 'begin':
                cur = {'instr': '', 'result': '', 'span': None}
            elif t == 'end':
                if cur is not None and 'SEQ' in cur['instr']:
                    tag_m = re.search(r'SEQ\s+(\S+)', cur['instr'])
                    fields.append({
                        'tag': tag_m.group(1) if tag_m else '?',
                        'result': cur['result'],
                        'span': cur['span'],
                    })
                cur = None
        elif m.group(4) is not None and cur is not None:
            cur['instr'] += m.group(4)
        elif m.group(6) is not None and cur is not None and cur['result'] == '':
            cur['result'] = m.group(6)
            cur['span'] = (m.start(6), m.start(6) + len(m.group(6)))
    return fields


def step2_renumber(xml, fields):
    """按文档正序分配新编号，从后往前改写。返回(新xml, 变更列表,  bookmark->新编号映射待后续)。"""
    counters = defaultdict(int)
    planned = []
    for f in fields:
        counters[f['tag']] += 1
        planned.append((f, counters[f['tag']]))
    changes = []
    for f, new_num in reversed(planned):
        span = f['span']
        if not span:
            continue
        s, e = span
        num_m = re.match(r'(\s*)(\d+)(\s*)', xml[s:e])
        if not num_m:
            continue
        old = num_m.group(2)
        new_text = f'{num_m.group(1)}{new_num}{num_m.group(3)}'
        if old != str(new_num):
            changes.append((f['tag'], old, new_num))
        xml = xml[:s] + new_text + xml[e:]
    return xml, list(reversed(changes))


def main():
    ap = argparse.ArgumentParser(description='完整修复 docx 题注与交叉引用')
    ap.add_argument('input')
    ap.add_argument('--output')
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    src = Path(args.input)
    out = Path(args.output) if args.output else src.with_name(src.stem + '_题注修复.docx')
    xml = zipfile.ZipFile(src).read('word/document.xml').decode('utf-8')

    # Step 1: 转换手写题注
    xml, converted = step1_convert_manual(xml)
    print(f'Step1 转换手写题注 {len(converted)} 处:')
    for kind, num, desc in converted:
        print(f'  {kind}{num} {desc}')

    # Step 2: 重排
    fields = collect_seq_fields(xml)
    print(f'\nStep2 共 {len(fields)} 个 SEQ 域（转换后）')
    print('  标签统计:', dict(Counter(f['tag'] for f in fields)))
    xml, changes = step2_renumber(xml, fields)
    print(f'  重排修改 {len(changes)} 处')

    fields2 = collect_seq_fields(xml)
    groups = defaultdict(list)
    for f in fields2:
        groups[f['tag']].append(f['result'].strip())
    for tag, nums in groups.items():
        ok = nums == [str(i) for i in range(1, len(nums) + 1)]
        print(f'  序列[{tag}]: {"连续 OK" if ok else "仍有问题"} {nums}')

    # Step 3: 更新 REF 域缓存 —— 需要书签映射，此版本先提示
    print('\nStep3 交叉引用: 转换/重排后需在 Word 中全选按 F9 更新域，引用编号会自动同步。')

    if args.dry_run:
        print('\n[dry-run] 未写入')
        return 0

    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == 'word/document.xml':
                data = xml.encode('utf-8')
            zout.writestr(item, data)
    print(f'\n已生成: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
