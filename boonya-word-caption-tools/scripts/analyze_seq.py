# -*- coding: utf-8 -*-
import re, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

path = r'C:\Users\Lenovo\AppData\Local\Temp\docx_inspect\word\document.xml'
xml = open(path, encoding='utf-8').read()

# 统计 SEQ 指令
seqs = re.findall(r'SEQ\s+([^\s\\]+)', xml)
from collections import Counter
print('SEQ 标签统计:', dict(Counter(seqs)))
print('SEQ 总数:', len(seqs))

# 提取所有 w:instrText 与紧随其后的 w:t 结果
# 找到每个 SEQ 域的 instrText 节点，向后取第一个 w:t 作为结果
pat = re.compile(r'<w:instrText[^>]*>(.*?)</w:instrText>', re.S)
items = []
for m in pat.finditer(xml):
    instr = m.group(1)
    if 'SEQ' not in instr:
        continue
    tag = re.search(r'SEQ\s+([^\s\\]+)', instr)
    tag = tag.group(1) if tag else '?'
    # 向后找最近的一个 w:t
    tail = xml[m.end():m.end()+3000]
    tm = re.search(r'<w:t[^>]*>(.*?)</w:t>', tail, re.S)
    result = tm.group(1) if tm else '(no result)'
    items.append((tag, result, instr.strip()))

print()
print('=== SEQ 域明细 ===')
for i, (tag, result, instr) in enumerate(items, 1):
    print(f'[{i:02d}] 标签={tag!r:12} 显示编号={result!r:10} 指令={instr[:60]}')

# 按标签分组，看编号序列
print()
print('=== 编号序列分析 ===')
from collections import defaultdict
groups = defaultdict(list)
for tag, result, instr in items:
    m = re.match(r'\s*(\d+)', result)
    num = int(m.group(1)) if m else None
    groups[tag].append(num)

for tag, nums in groups.items():
    print(f'标签 {tag}: {nums}')
    # 找重复
    c = Counter(nums)
    dups = {k:v for k,v in c.items() if v>1}
    if dups:
        print(f'  ⚠ 重复编号: {dups}')
    # 找不连续/乱序
    seq = [n for n in nums if n is not None]
    issues = []
    for i in range(1, len(seq)):
        if seq[i] != seq[i-1]+1:
            issues.append(f'位置{i}: {seq[i-1]}->{seq[i]}')
    if issues:
        print(f'  ⚠ 非连续: {"; ".join(issues[:10])}')
