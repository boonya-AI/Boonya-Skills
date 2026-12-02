# -*- coding: utf-8 -*-
"""分析 docx 中的 SEQ 题注域，按图/表序列分别检查重复与断号。"""
import re, sys, io, zipfile
from collections import Counter, defaultdict
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

DOCX = sys.argv[1] if len(sys.argv) > 1 else r"E:\DEVELOPMENT-WORKS\TASKS\HR1000E\docs\HR1000E上位机软件改进设计需求规格说明20161130.docx"

with zipfile.ZipFile(DOCX) as z:
    xml = z.read('word/document.xml').decode('utf-8', 'replace')
    settings = z.read('word/settings.xml').decode('utf-8', 'replace')

print("=== 域状态诊断 ===")
print("fldLock 出现次数:", xml.count("fldLock"))
print("dirty 出现次数:", xml.count("dirty"))
print("updateFields:", re.findall(r"<w:updateFields[^>]*>", settings))
print("SEQ 域 begin 数:", len(re.findall(r'w:fldCharType="begin"', xml)))
print()

# 把 w:instrText 的内容按顺序抽出来，用特殊标记包裹，便于按域切分
# 域结构: <w:fldChar w:fldCharType="begin"/> ... instrText ... <w:fldChar w:fldCharType="separate"/> ... 结果 ... <w:fldChar w:fldCharType="end"/>

# 逐个 find fldChar begin/end 的位置比较稳，但简化做法：用 instrText 出现顺序 + 相邻结果
# 采用：正则匹配每个 <w:instrText...>text</w:instrText>，累积直到遇到 "end" 或 "separate"
instr_re = re.compile(r'<w:instrText[^>]*>(.*?)</w:instrText>', re.S)
fldchar_re = re.compile(r'<w:fldChar\s+w:fldCharType="(begin|separate|end)"\s*/>')
t_re = re.compile(r'<w:t[^>]*>(.*?)</w:t>', re.S)

# 用 token 流方式扫描
token_re = re.compile(
    r'(<w:fldChar\s+w:fldCharType="(begin|separate|end)"\s*/>)'
    r'|(<w:instrText[^>]*>(.*?)</w:instrText>)'
    r'|(<w:t[^>]*>(.*?)</w:t>)',
    re.S
)

fields = []   # (instr, result)
cur = None
for m in token_re.finditer(xml):
    if m.group(2):  # fldChar
        t = m.group(2)
        if t == 'begin':
            cur = {'instr': '', 'result': ''}
        elif t == 'separate':
            pass
        elif t == 'end':
            if cur is not None:
                fields.append((cur['instr'], cur['result']))
                cur = None
    elif m.group(4) is not None:  # instrText
        if cur is not None:
            cur['instr'] += m.group(4)
    elif m.group(6) is not None:  # w:t
        if cur is not None and cur['result'] == '':
            cur['result'] = m.group(6)

# 提取 SEQ 域
seqs = []
for instr, result in fields:
    if 'SEQ' in instr:
        tag_m = re.search(r'SEQ\s+(\S+)', instr)
        tag = tag_m.group(1) if tag_m else '?'
        num_m = re.match(r'\s*(\d+)', result)
        num = int(num_m.group(1)) if num_m else None
        seqs.append((tag, num, result, instr.strip()))

print(f'SEQ 域总数: {len(seqs)}')
print('标签统计:', dict(Counter(t for t,_,_,_ in seqs)))
print()

# 按标签分组分析
groups = defaultdict(list)
for idx, (tag, num, result, instr) in enumerate(seqs, 1):
    groups[tag].append((idx, num))

for tag in sorted(groups):
    items = groups[tag]
    nums = [n for _,n in items]
    print(f'=== 序列「{tag}」 共 {len(items)} 个 ===')
    print('编号:', nums)
    c = Counter(nums)
    dups = {k:v for k,v in c.items() if v and v>1}
    if dups:
        print('  重复编号:', dict(sorted(dups.items())))
    # 连续位置上的重复（真正错乱点）
    consecutive_dups = []
    for i in range(1,len(nums)):
        if nums[i]==nums[i-1]:
            consecutive_dups.append((i, nums[i]))
    if consecutive_dups:
        print('  相邻重复:', consecutive_dups)
    # 非递增（下降）点
    drops = []
    for i in range(1,len(nums)):
        if nums[i] is not None and nums[i-1] is not None and nums[i] < nums[i-1]:
            drops.append((i, nums[i-1], nums[i]))
    if drops:
        print(f'  编号回退点 {len(drops)} 处:', drops[:15])
    # 缺失编号
    valid = [n for n in nums if n]
    if valid:
        full = set(range(1, max(valid)+1))
        missing = sorted(full - set(valid))
        if missing:
            print('  缺失编号:', missing)
    print()
