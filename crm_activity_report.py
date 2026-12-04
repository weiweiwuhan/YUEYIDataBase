"""Complete relation counts plus explicitly bounded activity text summaries."""
import re


def scope_conflict(answer,data):
    if re.search(r'售后类型口径|仅[^\n。]{0,30}售后(?:类型|活动)|匹配售后活动',answer):
        return '本次查询全部活动类型，不能称为售后类型筛选或售后活动总量'
    has_names=data.get('客户名称完整') or any(link.get('关联名称') and link['关联名称']!=link['关联ID'] for row in data.get('活动记录',[]) for link in row.get('关联对象',[]) if link['关联类型']=='客户')
    if has_names and re.search(r'客户名称(?:全部|均)未解析|[0-9,，]+个客户名称均未补齐',answer):
        return '工具已补齐客户名称，不能声称全部未解析'
    return None


def checked_summary(answer,data,retry):
    reason=scope_conflict(answer,data)
    if not reason:return answer,True
    try:corrected=retry(reason)
    except Exception:corrected=''
    if not corrected or scope_conflict(corrected,data):
        return report(data)+'\n\nAI摘要与实际查询口径不一致，已保留程序核对的统计及活动清单。',False
    return corrected,True


def reference_report(answer,data):
    """Append only source-verified relations for activities actually cited by AI."""
    cited=list(dict.fromkeys(re.findall(r'活动\s*(?:ID|编号)?\s*[:：#]?\s*([1-9][0-9]{0,39})',answer,re.I)))
    records={row['活动ID']:row for row in data.get('活动记录',[])}
    # Replace a bare customer ID only when a name is present in this query's
    # actual customer references. The model never chooses the mapping.
    names={link['关联ID']:link['关联名称'] for row in records.values() for link in row.get('关联对象',[]) if link['关联类型']=='客户' and link.get('关联名称') and link['关联名称']!=link['关联ID']}
    def replace_customer(match):
        identity=match['identity']
        return '客户 '+names[identity]+'（ID：'+identity+'）' if identity in names else match[0]
    answer=re.sub(r'客户\s*(?:ID\s*)?(?:\*\*)?(?P<identity>[1-9][0-9]{0,39})(?:\*\*)?(?![0-9])',replace_customer,answer)
    lines=[]
    for identity in cited:
        if identity not in records:continue
        links=records[identity].get('关联对象',[])
        labels=[]
        for link in links[:5]:
            name=link.get('关联名称')
            if not name or name==link['关联ID']:name='名称未解析'
            labels.append(link['关联类型']+'：'+name+'（ID：'+link['关联ID']+'）')
        lines.append('活动 '+identity+' → '+('；'.join(labels) or '客户/项目关联尚未解析'))
        if len(lines)>=50:break
    return answer+('\n\n摘要引用的活动与客户/项目（程序核对）：\n'+'\n'.join(lines) if lines else '')


def report(data):
    period=', '.join(data.get('月份列表',[])) or {'this_week':'本周','last_week':'上周'}.get(data.get('时间范围'),data.get('时间范围','未限定'))
    lines=['活动范围：'+period+'；按创建时间、北京时间。',
           '活动类型：全部类型，未按售后业务类型过滤。',
           '匹配活动 '+str(data.get('匹配活动数',0))+' 条；'+('已完整扫描。' if data.get('完整扫描') else '扫描未完整，以下仅为已读取部分。'),
           '未解析客户/售前项目关联 '+str(data.get('未解析客户或项目关联数',0))+' 条，不自动猜项目。',
           '客户/售前项目活动数量：']
    for month in data.get('按月活动统计',[]):lines.append(month['月份']+'：匹配'+str(month['匹配活动数'])+'条活动')
    for group in data.get('按关联对象汇总',[]):lines.append(group['关联类型']+'：'+str(group['关联名称'])+'（ID：'+group['关联ID']+'），'+str(group['活动数'])+'条')
    if data.get('未解析客户名称数'):lines.append(str(data['未解析客户名称数'])+'个客户名称尚未解析，保留ID以便核对；不能推测公司名称。')
    lines.append('客户关联活动与直接绑定项目的活动分别保留；可点击关联对象查看时间线。')
    if data.get('活动列表截断') or data.get('关联汇总截断'):lines.append('展示清单已达到上限；合计统计仍覆盖已扫描匹配记录。')
    return '\n'.join(lines)


def preview(data):
    result={k:v for k,v in data.items() if k!='活动记录'}
    groups=result.get('按关联对象汇总',[])
    if len(groups)>20:result['按关联对象汇总']=groups[:20];result['AI分组展示截断']=True
    records=data.get('活动记录',[]);selected=[];size=0
    # Share the bounded text context across months, rather than letting the
    # newest month's records consume all 30 examples in a multi-month query.
    by_month={}
    for row in reversed(records):by_month.setdefault(row.get('创建时间','')[:7],[]).append(row)
    ordered=[]
    for index in range(min(30,max((len(rows) for rows in by_month.values()),default=0))):
        for month in sorted(by_month):
            if index<len(by_month[month]):ordered.append(by_month[month][index])
    for row in ordered:
        candidate={**row,'内容':row['内容'][:1000]}
        size+=len(str(candidate))
        if len(selected)>=30 or size>12000:break
        selected.append(candidate)
    result['活动原文样例']=selected
    result['活动原文覆盖']=bool(data.get('完整扫描')) and not data.get('活动列表截断') and len(selected)==data.get('匹配活动数') and all(not r.get('内容已截断') and len(r['内容'])<=1000 for r in records)
    result['原文输入条数']=len(selected)
    result['AI原文样例月份覆盖']=sorted({row.get('创建时间','')[:7] for row in selected if row.get('创建时间')})
    result['摘要范围说明']='查询期间以月份列表和按月活动统计为准。程序关联统计覆盖匹配活动；样例按月份轮流选取近期原文，原文覆盖=false时不能概括全部正文。某月缺少样例不代表该月未查询或没有活动。完整列表可按客户/项目继续收敛查询。'
    return result
