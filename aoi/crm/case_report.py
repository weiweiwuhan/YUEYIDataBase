"""Facts-first reports from program counts; no business-type/title substitution."""
import re


def report(data,question):
    if any(data.get(key) for key in ('需要确认工单字段','需要确认业务类型','需要确认客户','日期校验失败')):
        return data.get('说明') or data.get('字段说明') or '查询条件尚未确认，本分项未取得可供统计的工单。'
    period=', '.join(data.get('月份列表',[])) or data.get('月份') or '未限定日期'
    lines=['查询月份：'+period+'；业务类型：'+', '.join(data.get('业务类型口径',[]))+'。',
           '匹配工单 '+str(data.get('匹配工单数',0))+' 条；'+('已完成扫描。' if data.get('完整扫描') else '扫描尚未完整，以下仅为已读取部分。')]
    if data.get('问题分类筛选'):
        lines.append('分类条件：CRM售后分类 = '+ '、'.join(data['问题分类筛选'])+'。')
        lines.append('分类清单见下方折叠列表，已返回'+str(len(data.get('工单',[])))+'条；原文为空时标明未填写。'+('工具清单达到上限，未全部返回。' if data.get('工单列表截断') else ''))
        if data.get('分类筛选可确认') is False:lines.append('部分工单的分类编码尚未解析，当前匹配数不能当作该分类的完整总量。')
        return '\n\n'.join(lines)
    if re.search('客户',question) and re.search('最多|最高|排名|排行|哪个|哪些',question):
        ranking=data.get('客户售后排行',[])
        if ranking:
            top=ranking[0]['工单数'];leaders=[r for r in ranking if r['工单数']==top]
            lines.extend(['','按所选月份合计，工单数量最多：'+'、'.join(str(r.get('客户') or r['客户ID']) for r in leaders)+'，各 '+str(top)+' 条。','| 客户 | 工单数 |','|---|---:|'])
            for row in ranking[:10]:lines.append('| '+str(row.get('客户') or row['客户ID'])+' | '+str(row['工单数'])+' |')
            if data.get('客户排行截断'):lines.append('展示排名已截断，合计统计覆盖全部已匹配工单；并列客户可能尚未全部列出。')
        else:lines.append(('已匹配'+str(data.get('匹配工单数',0))+'条工单，但缺少可分组的客户ID，无法形成排名。' if data.get('匹配工单数') else '本次没有匹配到客户工单。')+'不能据此判断CRM没有客户问题。')
        lines.append('这里比较工单数量，不代表故障严重度、产品故障率或全部历史问题。')
        return '\n\n'.join(lines)
    problem=data.get('问题资料',{})
    lines.extend(['','问题资料来源：描述字段 '+str(problem.get('描述字段') or '未提供')+'；分类字段 '+str(problem.get('分类字段') or '未提供')+'。',
                  '有描述 '+str(problem.get('有描述工单数',0))+' 条，有分类 '+str(problem.get('有分类工单数',0))+' 条。'])
    categories=problem.get('售后分类频次',[])
    if categories:
        lines.extend(['','CRM售后分类频次（分类不自动等同于故障根因）：','| 分类 | 工单数 | 依据工单 |','|---|---:|---|'])
        for row in categories[:10]:lines.append('| '+str(row['分类']).replace('|','／')+' | '+str(row['工单数'])+' | '+', '.join(row['依据工单'])+' |')
    original=problem.get('相同问题原文频次',[])
    if original:
        lines.extend(['','完全相同问题原文的出现次数（不是语义归类后的故障次数）：'])
        for row in original[:5]:lines.append(str(row['工单数'])+' 条：'+row['原文片段'][:300]+'；依据：'+', '.join(row['依据工单']))
        if original[0]['工单数']==1:lines.append('原文未出现重复，不能据此判断某种故障最常见。')
    if not categories:lines.append('缺少可计数的结构化问题分类，暂不能严谨给出语义故障类型的最高频排名。')
    if not original:lines.append('没有读取到有效问题描述；不会用交机、拜访等工单主题替代售后问题。')
    return '\n\n'.join(lines)
