"""Deterministic period intent: a whole-year monthly report is one scan."""
import re


def annual_monthly(question,payload=None):
    return not (payload or {}).get('month') and bool(re.search(r'每(?:个|一个)?月|各月|逐月|分月|按月|月度|12个月',question)) and not bool(re.search(r'(?:20\d{2}年)?(?:1[0-2]|0?[1-9])月',question))


def monthly_answer(data):
    rows=data.get('月度业绩',[])
    lines=['按月统计如下（人民币CNY，按创建时间、审批通过且未取消的订单/合同金额；非回款或会计收入）。',
           '', '| 月份 | 有效订单数 | 金额（CNY） | 状态 |','|---|---:|---:|---|']
    for row in rows:
        lines.append('| '+str(row['月份'])+' | '+str(row['有效订单数'] if row['有效订单数'] is not None else '未确认')+' | '+str(row['金额'] if row['金额'] is not None else '未确认')+' | '+row['状态']+' |')
    lines.extend(['','扫描原始订单：'+str(data.get('扫描订单数',0))+'条。'])
    if not data.get('业绩可确认'):
        lines.append('以上金额仅为已核实小计，不能作为完整业绩。待核实原因：'+('；'.join(f'{key} {value}笔' for key,value in data.get('待核实订单原因',{}).items()) or '扫描或口径尚未确认'))
    lines.append('当年月份统计截至本次查询时已发生的记录；未来月份不计为零销售。')
    return '\n'.join(lines)
