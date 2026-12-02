# -*- coding: utf-8 -*-
"""同步更新 docx 中交叉引用（REF 域）的编号缓存。

原理：题注段落开头有书签（如 _Ref246580273），正文 REF 域引用该书签。
题注编号重排后，REF 域缓存里显示的数字仍是旧值。本脚本：
1) 扫描每个题注段落，建立 书签 -> (类型, 新编号, 完整题注文字) 映射；
2) 扫描每个 REF 域，按其引用的书签，把缓存里的"图/表 N"替换为新值。

用法: python sync_refs.py <docx>
"""
import re, sys, io, zipfile, argparse
from pathlib import Path
from collections import defaultdict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

PARA_RE = re.compile(r'<w:p\b.*?</w:p>', re.S)
BOOKMARK_RE = re.compile(r'<w:bookmarkStart[^>]*w:name="([^"]+)"[^>]*/>')
FIELD_TOKEN_RE = re.compile(
    r'(<w:fldChar\s+w:fldCharType="(begin|separate|end)"[^>]*/>)'
    r'|(<w:instrText[^>]*>(.*?)</w:instrText>)'
    r'|(<w:t[^>]*>(.*?)</w:t>)',
    re.S,
)


def plain(p):
    return ''.join(re.findall(r'<w:t[^>]*>(.*?)</w:t>', p, re.S))


def parse_fields(text):
    """解析一段 XML 中所有域，返回 [(完整instr, 结果文本)]。"""
    fields = []
    cur_instr = ''
    cur_result = ''
    state = 0  # 0 普通, 1 域内未separate, 2 结果区
    for m in FIELD_TOKEN_RE.finditer(text):
        if m.group(2):
            t = m.group(2)
            if t == 'begin':
                cur_instr, cur_result, state = '', '', 1
            elif t == 'separate':
                state = 2
            elif t == 'end':
                fields.append((cur_instr, cur_result))
                state = 0
        elif m.group(4) is not None and state == 1:
            cur_instr += m.group(4)
        elif m.group(6) is not None and state == 2 and cur_result == '':
            cur_result += m.group(6)
    return fields


def build_bookmark_map(xml):
    """书签 -> (标签, 编号)。题注段落里的书签对应段落中的 SEQ 编号。"""
    bmap = {}
    for p in PARA_RE.findall(xml):
        if 'SEQ' not in p:
            continue
        bookmarks = BOOKMARK_RE.findall(p)
        if not bookmarks:
            continue
        for instr, result in parse_fields(p):
            tm = re.search(r'SEQ\s+(\S+)', instr)
            if not tm:
                continue
            tag = tm.group(1)
            nm = re.match(r'\s*(\d+)', result)
            if not nm:
                continue
            num = nm.group(1)
            for bm in bookmarks:
                bmap[bm] = (tag, num)
            break
    return bmap


def sync_ref_fields(xml, bmap):
    """按书签映射更新 REF 域缓存里的编号。"""
    changes = []
    spans_to_replace = []
    cur_instr = ''
    state = 0
    result_texts = []  # (start, end, text)

    def flush():
        """处理一个完整 REF 域的结果区。"""
        if state != 2 or not re.search(r'\bREF\s+', cur_instr):
            return
        bm_m = re.search(r'REF\s+(\S+)', cur_instr)
        if not bm_m or bm_m.group(1) not in bmap:
            return
        bm = bm_m.group(1)
        tag, new_num = bmap[bm]
        # 结果区的文本可能拆成多个 w:t（如 '表' ' ' '1'），拼起来定位数字节点
        joined = ''.join(t for _, _, t in result_texts)
        # 找到标签后第一个数字，并定位它在哪个 w:t 的哪个偏移
        pat = re.compile(rf'{re.escape(tag)}\s*(\d+)')
        mm = pat.search(joined)
        if not mm:
            return
        old_num = mm.group(1)
        if old_num == new_num:
            return
        # 把 joined 中的位置换算回某个 w:t 的绝对区间
        target_pos = mm.start(1)  # 数字在 joined 中的起点
        acc = 0
        for s, e, txt in result_texts:
            if acc <= target_pos < acc + len(txt):
                off = target_pos - acc
                abs_s = s + off
                abs_e = abs_s + len(old_num)
                spans_to_replace.append((abs_s, abs_e, new_num))
                changes.append((bm, old_num, new_num))
                return
            acc += len(txt)

    for m in FIELD_TOKEN_RE.finditer(xml):
        if m.group(2):
            t = m.group(2)
            if t == 'begin':
                flush()
                state = 1
                cur_instr = ''
                result_texts = []
            elif t == 'separate':
                if state == 1:
                    state = 2
            elif t == 'end':
                flush()
                state = 0
        elif m.group(4) is not None and state == 1:
            cur_instr += m.group(4)
        elif m.group(6) is not None and state == 2:
            result_texts.append((m.start(6), m.start(6) + len(m.group(6)), m.group(6)))

    # 从后往前替换
    for s, e, new in sorted(spans_to_replace, reverse=True):
        xml = xml[:s] + new + xml[e:]
    return xml, changes


def main():
    ap = argparse.ArgumentParser(description='同步 REF 交叉引用编号')
    ap.add_argument('docx')
    args = ap.parse_args()

    path = Path(args.docx)
    xml = zipfile.ZipFile(path).read('word/document.xml').decode('utf-8')

    bmap = build_bookmark_map(xml)
    print(f'书签->题注映射: {len(bmap)} 条')
    for bm, (tag, num) in list(bmap.items())[:5]:
        print(f'  {bm} -> {tag} {num}')

    xml, changes = sync_ref_fields(xml, bmap)
    print(f'\n更新 REF 引用缓存 {len(changes)} 处:')
    for bm, old, new in changes[:30]:
        print(f'  {bm}: {old} -> {new}')

    # 覆盖写回
    tmp = path.with_name(path.stem + '.tmp.docx')
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == 'word/document.xml':
                data = xml.encode('utf-8')
            zout.writestr(item, data)
    path.unlink()
    tmp.rename(path)
    print(f'\n已更新: {path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
