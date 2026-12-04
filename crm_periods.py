"""Deterministic period intent: a whole-year monthly report is one scan."""
import re


def annual_monthly(question,payload=None):
    return not (payload or {}).get('month') and bool(re.search(r'每(?:个|一个)?月|各月|逐月|分月|按月|月度|12个月',question)) and not bool(re.search(r'(?:20\d{2}年)?(?:1[0-2]|0?[1-9])月',question))


def monthly_answer(data,growth=False):
    rows=data.get('月度业绩',[])
    lines=['按月统计如下（人民币CNY，按创建时间、审批通过且未取消的订单/合同金额；非回款或会计收入）。',
           '', '| 月份 | 有效订单数 | 金额（CNY） | 状态 |','|---|---:|---:|---|']
    for row in rows:
        lines.append('| '+str(row['月份'])+' | '+str(row['有效订单数'] if row['有效订单数'] is not None else '未确认')+' | '+str(row['金额'] if row['金额'] is not None else '未确认')+' | '+row['状态']+' |')
    if growth:
        lines.extend(['','月度增长率（订单数与金额并列；环比为上月，同比为上年同月）：'])
        prefix='' if data.get('业绩可确认') else '小计'
        if prefix:lines.append('以下仅为已核实小计的变动，不代表全量增长；待核实订单未纳入。')
        lines.extend(['','| 月份 | '+prefix+'订单数环比 | '+prefix+'金额环比 | '+prefix+'订单数同比 | '+prefix+'金额同比 |','|---|---:|---:|---:|---:|'])
        for row in rows:lines.append('| '+row['月份']+' | '+' | '.join(row.get(prefix+key) or '未计算' for key in ('订单数环比','金额环比','订单数同比','金额同比'))+' |')
        lines.append('基期未读取、为0或当月尚未结束时不计算；口径待核实只展示小计变动。')
    lines.extend(['','扫描原始订单：'+str(data.get('扫描订单数',0))+'条。'])
    if not data.get('业绩可确认'):
        lines.append('以上金额仅为已核实小计，不能作为完整业绩。待核实原因：'+('；'.join(f'{key} {value}笔' for key,value in data.get('待核实订单原因',{}).items()) or '扫描或口径尚未确认'))
    lines.append('当年月份统计截至本次查询时已发生的记录；未来月份不计为零销售。')
    return '\n'.join(lines)


def requested_months(question,payload=None,now=None):
    """Return explicit month sets, including '9 10 11三个月' and relative months."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    payload=payload or {}
    if payload.get('month'):return [payload['month']]
    now=now or datetime.now(ZoneInfo('Asia/Shanghai'))
    years=list(dict.fromkeys(re.findall(r'20\d{2}',question)))
    year=int(years[0]) if len(years)==1 else now.year
    if '去年' in question and not years:year=now.year-1
    if '上个月' in question or '上月' in question:
        return [f'{now.year if now.month>1 else now.year-1:04d}-{now.month-1 if now.month>1 else 12:02d}']
    if '本月' in question or '这个月' in question:return [f'{now.year:04d}-{now.month:02d}']
    span=re.search(r'(?<!\d)(1[0-2]|0?[1-9])月?\s*(?:到|至|[-~～])\s*(1[0-2]|0?[1-9])月',question)
    if span:
        start,end=map(int,span.groups())
        if start>end:raise ValueError('月份范围跨年时请明确写出起止年份')
        return [f'{year:04d}-{month:02d}' for month in range(start,end+1)]
    group=re.search(r'(?<!\d)((?:1[0-2]|0?[1-9])(?:[\s、,，/和及]+(?:1[0-2]|0?[1-9]))+)\s*(?:三|两|二|几个|[0-9]+)?个?月',question)
    if group:
        return list(dict.fromkeys(f'{year:04d}-{int(m):02d}' for m in re.findall(r'1[0-2]|0?[1-9]',group[1])))
    # Read all month mentions in order, inheriting the nearest explicit year.
    # Returning after the first YYYY年MM月 used to drop the trailing 11月.
    months=[];active_year=year
    tokens=r'(?P<year>20\d{2})[-年/](?P<month>1[0-2]|0?[1-9])(?!\d)月?|(?P<year_only>20\d{2})年|(?<!\d)(?P<bare_month>1[0-2]|0?[1-9])月'
    for match in re.finditer(tokens,question):
        if match['year_only']:active_year=int(match['year_only']);continue
        if match['year']:active_year=int(match['year'])
        months.append(f"{active_year:04d}-{int(match['month'] or match['bare_month']):02d}")
    if months:return list(dict.fromkeys(months))
    if years:
        selected=range(min(map(int,years)),now.year+1) if re.search('以来|年来|年起|年至今',question) else sorted(map(int,years))
        return [f'{y:04d}-{m:02d}' for y in selected for m in range(1,13)]
    if re.search('今年|本年|年初至今',question):return [f'{now.year:04d}-{m:02d}' for m in range(1,13)]
    return []


def monthly_growth(rows,verified,now=None):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from decimal import Decimal
    now=now or datetime.now(ZoneInfo('Asia/Shanghai'))
    indexed={row['月份']:row for row in rows}
    def rate(current,base,key):
        if current is None or not base or current.get(key) is None or base.get(key) is None:return None
        denominator=Decimal(str(base[key]))
        return f'{(Decimal(str(current[key]))-denominator)/denominator*100:.2f}%' if denominator else None
    for row in rows:
        y,m=map(int,row['月份'].split('-'))
        past=(y,m)<(now.year,now.month)
        previous=indexed.get(f'{y if m>1 else y-1:04d}-{m-1 if m>1 else 12:02d}')
        year_ago=indexed.get(f'{y-1:04d}-{m:02d}')
        allowed=verified and past
        row.update({'订单数环比':rate(row,previous,'有效订单数') if allowed else None,'金额环比':rate(row,previous,'金额') if allowed else None,
                    '订单数同比':rate(row,year_ago,'有效订单数') if allowed else None,'金额同比':rate(row,year_ago,'金额') if allowed else None,
                    '小计订单数环比':rate(row,previous,'有效订单数') if past else None,'小计金额环比':rate(row,previous,'金额') if past else None,'小计订单数同比':rate(row,year_ago,'有效订单数') if past else None,'小计金额同比':rate(row,year_ago,'金额') if past else None,'增长说明':'口径存在待核实项，仅可比较已核实小计，不作为全量增长率' if not verified else '当月未结束或月份尚未到，不与前期整月直接比较' if not past else '基期未读取或为0时不计算增长率'})
    return rows
