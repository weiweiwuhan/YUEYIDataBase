"""Complete relation counts plus explicitly bounded activity text summaries."""
def report(data):
    period=', '.join(data.get('月份列表',[])) or {'this_week':'本周','last_week':'上周'}.get(data.get('时间范围'),data.get('时间范围','未限定'))
    lines=['活动范围：'+period+'；按创建时间、北京时间。',
           '匹配活动 '+str(data.get('匹配活动数',0))+' 条；'+('已完整扫描。' if data.get('完整扫描') else '扫描未完整，以下仅为已读取部分。'),
           '未解析客户/售前项目关联 '+str(data.get('未解析客户或项目关联数',0))+' 条，不自动猜项目。',
           '客户/售前项目活动数量：']
    for group in data.get('按关联对象汇总',[]):lines.append(group['关联类型']+'：'+str(group['关联名称'])+'，'+str(group['活动数'])+'条')
    lines.append('客户关联活动与直接绑定项目的活动分别保留；可点击关联对象查看时间线。')
    if data.get('活动列表截断') or data.get('关联汇总截断'):lines.append('展示清单已达到上限；合计统计仍覆盖已扫描匹配记录。')
    return '\n'.join(lines)


def preview(data):
    result={k:v for k,v in data.items() if k!='活动记录'}
    groups=result.get('按关联对象汇总',[])
    if len(groups)>20:result['按关联对象汇总']=groups[:20];result['AI分组展示截断']=True
    records=data.get('活动记录',[]);selected=[];size=0
    for row in reversed(records):
        candidate={**row,'内容':row['内容'][:1000]}
        size+=len(str(candidate))
        if len(selected)>=30 or size>12000:break
        selected.append(candidate)
    result['活动原文样例']=selected
    result['活动原文覆盖']=bool(data.get('完整扫描')) and not data.get('活动列表截断') and len(selected)==data.get('匹配活动数') and all(not r.get('内容已截断') and len(r['内容'])<=1000 for r in records)
    result['原文输入条数']=len(selected)
    result['摘要范围说明']='程序关联统计覆盖匹配活动；原文覆盖=false时AI仅摘要已提供的最近活动样例，不能概括未提供正文。完整列表可按客户/项目继续收敛查询。'
    return result
