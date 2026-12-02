# -*- coding: utf-8 -*-
"""在 docx 中查找指定文本，输出所在段落及是否为 SEQ 域。"""
import re, sys, io, zipfile
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

DOCX = sys.argv[1] if len(sys.argv) > 1 else r"E:\DEVELOPMENT-WORKS\TASKS\HR1000E\docs\HR1000E上位机软件改进设计需求规格说明20161130_已重排.docx"
KEYWORDS = sys.argv[2:] if len(sys.argv) > 2 else ["3.2.14"]

with zipfile.ZipFile(DOCX) as z:
    xml = z.read('word/document.xml').decode('utf-8', 'replace')

# 按段落切分
paras = re.findall(r'<w:p\b.*?</w:p>', xml, re.S)

def clean(p):
    texts = re.findall(r'<w:t[^>]*>(.*?)</w:t>', p, re.S)
    return ''.join(texts)

def has_seq(p):
    return 'SEQ' in p

def has_ref(p):
    return 'REF' in p or '_Ref' in p

print(f'段落总数: {len(paras)}')
for kw in KEYWORDS:
    print(f'\n=== 查找: {kw} ===')
    found = 0
    for i, p in enumerate(paras):
        text = clean(p)
        if kw in text:
            found += 1
            flag = []
            if has_seq(p): flag.append('SEQ')
            if has_ref(p): flag.append('REF')
            print(f'[{i}] {"|".join(flag) or "纯文本"}: {text[:200]}')
    print(f'命中: {found} 处')
