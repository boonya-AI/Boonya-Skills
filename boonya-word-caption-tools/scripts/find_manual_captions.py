# -*- coding: utf-8 -*-
"""找出文档里手写（非 SEQ 域）的图/表题注段落。"""
import re, sys, io, zipfile
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

DOCX = sys.argv[1] if len(sys.argv) > 1 else r"E:\DEVELOPMENT-WORKS\TASKS\HR1000E\docs\HR1000E上位机软件改进设计需求规格说明20161130_已重排.docx"

with zipfile.ZipFile(DOCX) as z:
    xml = z.read('word/document.xml').decode('utf-8', 'replace')

paras = re.findall(r'<w:p\b.*?</w:p>', xml, re.S)

def clean(p):
    return ''.join(re.findall(r'<w:t[^>]*>(.*?)</w:t>', p, re.S))

manual = []
for i, p in enumerate(paras):
    text = clean(p).strip()
    has_seq = 'SEQ' in p
    # 段落以 图N / 表N 开头（题注样式）
    m = re.match(r'^(图|表)\s*(\d+)\s*(.*)', text)
    if m and not has_seq:
        manual.append((i, m.group(1), m.group(2), text))

print(f'手写题注（以 图N/表N 开头但无 SEQ 域）共 {len(manual)} 处:')
for i, kind, num, text in manual:
    print(f'  [{i}] {kind}{num}: {text[:80]}')
