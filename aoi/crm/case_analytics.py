"""Read-only serviceCase scan, status queues and employee/customer analytics.

Completion productivity uses an explicit handler and completion timestamp; owners
and creators are deliberately not used as substitutes. This is not attendance or
commission accounting. No guessed numeric status codes are accepted.
"""
from collections import Counter,defaultdict
from datetime import datetime,timedelta
import re
import time
import os
import html
import hashlib


def clean_text(value):
    if not isinstance(value,str):return ''
    value=re.sub(r'<(script|style)\b[^>]*>.*?</\1>', '',value,flags=re.I|re.S)
    return re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',value))).strip()


def analyze(api,month=None,status='',employee='',time_basis='created',case_type='全部服务工单',customer_name='',progress=None,months=None,analysis_kind='cases',problem_categories=None,list_all=False):
    if analysis_kind not in ('cases','problems'):raise ValueError('未知工单分析方式')
    problem_categories=problem_categories or []
    if not isinstance(problem_categories,list) or len(problem_categories)>20 or any(not isinstance(c,str) or not 1<=len(c)<=100 for c in problem_categories):raise ValueError('问题分类筛选无效')
    selected_months=sorted(set(months or ([month] if month else [])))
    if len(selected_months)>36 or any(not isinstance(m,str) or not re.fullmatch(r'20\d{2}-(0[1-9]|1[0-2])',m) for m in selected_months):raise ValueError('工单月份列表须为YYYY-MM且最多36个月')
    if month and months:raise ValueError('不能同时指定单月与多月')
    if status not in ('','待指派','待分配','待处理','处理中','未审批','已完成','未完结','处理超7天'):raise ValueError('未知工单状态筛选')
    if time_basis not in ('created','completed'):raise ValueError('未知工单日期口径')
    if not isinstance(employee,str) or len(employee)>100:raise ValueError('员工筛选格式无效')
    payload=api.crm_get('/rest/data/v2.0/xobjects/serviceCase/description')
    nodes=[payload]
    for _ in range(3):
        for node in list(nodes):
            for key in ('data','result','schema','description'):
                child=node.get(key)
                if isinstance(child,dict) and not any(child is n for n in nodes):nodes.append(child)
    schema=next((n for n in nodes if isinstance(n.get('fields'),list)),None)
    if schema is None:return {'需要确认工单字段':True,'说明':'未读到服务工单字段元数据'}
    definitions={};labels=defaultdict(set)
    for field in schema['fields']:
        if not isinstance(field,dict) or field.get('enabled') is False or field.get('queryable') is False:continue
        key=next((field.get(k) for k in ('propertyname','apiKey','apikey','apiName','name') if isinstance(field.get(k),str) and re.fullmatch('[A-Za-z_][A-Za-z0-9_]*',field[k])),None)
        if key:definitions[key]=field;labels[str(field.get('label','')).strip()].add(key)
    fields={}
    aliases={'处理人':('实际处理人','工单处理人','处理人','服务人员','维修人员'),'完成时间':('工单完成时间','完成时间','完工时间','结案时间','实际完成时间'),'开始处理时间':('开始处理时间','处理开始时间'),'修改时间':('修改日期','修改时间','最新修改日期','最后修改时间'),'问题描述':('工单描述','售后问题描述','问题描述','故障描述'),'售后分类':('工单类型（售后）','工单类型(售后)','售后问题类型','故障类型','问题类型')}
    for display,names in aliases.items():
        for name in names:
            if len(labels.get(name,set()))==1:fields[display]=next(iter(labels[name]));break
    if '问题描述' not in fields and 'caseDescription' in definitions:fields['问题描述']='caseDescription'
    core={'id':'id'}  # Standard system ID is queryable even when omitted from description.fields.
    core_labels={'name':('工单主题','主题'),'caseNo':('工单编号',),'caseAccountId':('客户名称','客户'),
                 'caseStatus':('工单状态',),'entityType':('业务类型',),'createdAt':('创建日期','创建时间')}
    for canonical,names in core_labels.items():
        if canonical in definitions:core[canonical]=canonical;continue
        candidates={key for key in definitions if key.casefold()==canonical.casefold()}
        if len(candidates)==1:core[canonical]=next(iter(candidates));continue
        candidates=set().union(*(labels.get(name,set()) for name in names))
        if len(candidates)==1:core[canonical]=next(iter(candidates))
    missing=[key for key in api.CASE_FIELDS if key not in core]
    if missing:
        return {'需要确认工单字段':True,'说明':'部分核心工单字段尚未唯一识别，未执行可能不准确的查询','缺失字段':missing,'核心字段映射':core,'已识别字段':fields,'可用字段标签':list(labels)[:100]}
    types={};statuses={}
    for node in nodes:
        for key,value in node.items():
            if key.replace('_','').casefold() in ('entitytypes','businesstypes','recordtypes'):types.update(api.option_names(value))
    for key,mapping in (('caseStatus',statuses),('entityType',types)):
        for option,value in definitions.get(core[key],{}).items():
            if option.replace('_','').casefold() in ('selectitem','selectitems','options','picklistvalues','enumvalues'):mapping.update(api.option_names(value))
    if problem_categories and '售后分类' not in fields:return {'需要确认工单字段':True,'说明':'缺少CRM售后分类字段，不能用主题或描述中的词替代精确分类筛选'}
    if status=='处理超7天' and '开始处理时间' not in fields:
        return {'需要确认工单字段':True,'说明':'缺少开始处理时间，不能用创建时间代替处理超7天'}
    if (employee or time_basis=='completed') and '处理人' not in fields:
        return {'需要确认工单字段':True,'说明':'未识别实际处理人字段，不能以创建人或负责人代替员工处理量','可用字段标签':list(labels)[:100]}
    if time_basis=='completed' and '完成时间' not in fields:
        return {'需要确认工单字段':True,'说明':'缺少完成时间字段，不能按创建月份代替员工月度完成量','已识别字段':fields}
    conditions,type_labels=api.type_scope(case_type,types)
    if conditions is None:return {'需要确认业务类型':True,'可选业务类型':type_labels}
    conditions=[value.replace('entityType',core['entityType']) for value in conditions]
    account_id=None
    if customer_name:
        account_id,_,choices=api.resolve_customer(customer_name)
        if not account_id:return {'需要确认客户':True,'候选客户':choices}
        conditions.append(core['caseAccountId']+' = '+account_id)
    date_key=fields['完成时间'] if time_basis=='completed' else core['createdAt']
    bounds=None
    if selected_months:
        date_filters=[api.month_filters(selected_months[0])[0],api.month_filters(selected_months[-1])[1]]
        conditions.extend([value.replace('createdAt',date_key) for value in date_filters])
        start=datetime.strptime(selected_months[0],'%Y-%m').replace(tzinfo=api.TZ)
        last=datetime.strptime(selected_months[-1],'%Y-%m').replace(tzinfo=api.TZ)
        end=last.replace(year=last.year+1,month=1) if last.month==12 else last.replace(month=last.month+1)
        bounds=(start.timestamp(),end.timestamp())
    def timestamp(value):
        try:return datetime.fromisoformat(api.case_date(value)).timestamp()
        except (ValueError,TypeError):return None
    known_statuses={'待指派','待分配','待处理','处理中','未审批','已完成','已关闭','已取消','待提交','已结案','已完工'}
    completed={'已完成','已关闭','已结案','已完工'}
    counts=Counter();customer_counts=Counter();employee_counts=Counter();unresolved=Counter();raw=0;match_count=0;matched=[];complete=False;cursor=None;seen=set();samples=[]
    category_options={}
    for key,value in definitions.get(fields.get('售后分类'),{}).items():
        if key.replace('_','').casefold() in ('selectitem','selectitems','options','picklistvalues','enumvalues'):category_options.update(api.option_names(value))
    categories=Counter();category_examples=defaultdict(list);texts=Counter();text_examples=defaultdict(list);text_labels={};described=classified=unknown_categories=0
    month_customers=defaultdict(Counter)
    cache_info={}
    deadline=time.monotonic()+1200
    for page_no in range(20000):
        if time.monotonic()>deadline:break
        projection=tuple(dict.fromkeys((*core.values(),*fields.values())))
        page_filters=api.page_conditions(conditions,cursor)
        if os.environ.get('AOI_CRM_CACHE_DIR'):
            from aoi.crm.order_cache import read
            try:rows,cache_info=read(os.environ['AOI_CRM_CACHE_DIR'],api.load_token(),projection,fields.get('修改时间'),api.query,page_filters,100,progress=progress,object_name='serviceCase',metadata=payload)
            except ValueError as exc:return {'日期校验失败':True,'完整扫描':False,'说明':str(exc)}
        else:rows=api.query('serviceCase',projection,page_filters,100)
        if not rows:complete=True;break
        for raw_row in rows:
            from aoi.crm.dates import field_value
            row={**raw_row,**{canonical:field_value(raw_row,key) for canonical,key in core.items()},**{key:field_value(raw_row,key) for key in fields.values()}}
            key=api.numeric_id(row.get('id'))
            if not key or key in seen:raise RuntimeError('工单分页ID缺失或重复，不能确认完整统计')
            if cursor and int(key)>=int(cursor):raise RuntimeError('工单游标未推进，不能确认完整统计')
            seen.add(key);raw+=1
            date=timestamp(row.get(date_key))
            if bounds and (date is None or not bounds[0]<=date<bounds[1]):
                return {'日期校验失败':True,'完整扫描':False,'说明':'工单API返回期间外记录或缺少指定日期，已停止统计'}
            if account_id and api.numeric_id(row.get('caseAccountId'))!=account_id:raise RuntimeError('工单客户筛选返回不一致，已停止统计')
            row_month=datetime.fromtimestamp(date,api.TZ).strftime('%Y-%m') if date is not None else None
            if selected_months and row_month not in selected_months:continue
            label=api.enum_label(row.get('caseStatus'),statuses)
            counts[label]+=1
            if label not in known_statuses:
                unresolved[label]+=1
                if status:continue
            if status=='未完结' and (label in completed or label=='已取消'):continue
            if status=='处理超7天':
                if '开始处理时间' not in fields:return {'需要确认工单字段':True,'说明':'缺少开始处理时间，不能用创建时间代替处理超7天'}
                began=timestamp(row.get(fields['开始处理时间']))
                if label=='处理中' and began is None:unresolved['缺少开始处理时间']+=1
                if label!='处理中' or began is None or datetime.now(api.TZ).timestamp()-began<=7*86400:continue
            elif status and status!='未完结' and label!=status:continue
            if time_basis=='completed' and label not in completed:continue
            handler=row.get(fields.get('处理人'))
            handler_id=api.numeric_id(handler)
            handler_name=(handler.get('name') or handler.get('label')) if isinstance(handler,dict) else None
            display=str(handler_name or handler_id or handler or '未返回处理人')
            if isinstance(handler,(list,tuple)):
                unresolved['多人处理字段口径需确认']+=1
                if employee or time_basis=='completed':continue
            if employee and not employee.isdigit() and handler_id and not handler_name:unresolved['无法按姓名核对员工']+=1
            if employee and employee not in (handler_id,display):continue
            raw_categories=row.get(fields.get('售后分类'))
            category_values=raw_categories if isinstance(raw_categories,list) else [raw_categories]
            decoded_categories={api.enum_label(v,category_options) for v in category_values if v is not None and v!=''}
            if problem_categories and any(value.isdigit() for value in decoded_categories):unresolved['未解析售后分类编码']+=1
            if problem_categories and not decoded_categories.intersection(problem_categories):continue
            customer_id=api.numeric_id(row.get('caseAccountId'))
            if customer_id:
                customer_counts[customer_id]+=1
                if row_month:month_customers[row_month][customer_id]+=1
            else:unresolved['缺少客户ID']+=1
            employee_counts[(handler_id or display,display)]+=1
            description=clean_text(row.get(fields.get('问题描述')))
            case_no=str(row.get('caseNo') or key)
            if description:
                described+=1;digest=hashlib.sha256(description.encode()).hexdigest();texts[digest]+=1;text_labels[digest]=description[:500]
                if len(text_examples[digest])<3:text_examples[digest].append(case_no)
            category_value=row.get(fields.get('售后分类'))
            category_values=category_value if isinstance(category_value,list) else [category_value]
            labels_in_case=set()
            for raw_category in category_values:
                if raw_category is None or raw_category=='':continue
                category=api.enum_label(raw_category,category_options)
                if category.isdigit():unknown_categories+=1;continue
                labels_in_case.add(category)
            if labels_in_case:classified+=1
            for category in labels_in_case:
                categories[category]+=1
                if len(category_examples[category])<3:category_examples[category].append(case_no)
            record={**api.row_summary(row,types,statuses),'工单ID':key,'处理人ID':handler_id,'处理人':display,'完成时间':api.case_date(row.get(fields.get('完成时间'))),'问题描述':description[:2000] if description else None,'问题描述已截断':len(description)>2000,'售后分类':sorted(labels_in_case)}
            match_count+=1
            if len(matched)<5000:matched.append(record)
        if progress:progress(raw,f'售后工单已读取{raw}条，正在按状态、客户和员工统计')
        next_id=min(int(row['id']) for row in rows)
        if cursor and next_id>=int(cursor):raise RuntimeError('工单分页未推进')
        cursor=str(next_id)
    names=api.customer_names([cid for cid,_ in customer_counts.most_common(100)])
    for row in matched:row['客户名称']=names.get(row['客户ID']) or row.get('客户名称')
    return {'缓存状态':cache_info,'来源对象':'serviceCase','月份':month,'月份列表':selected_months,'问题分类筛选':problem_categories,'分类筛选可确认':not unresolved['未解析售后分类编码'],'请求完整清单':list_all,'日期口径':('完成时间' if time_basis=='completed' else '创建时间')+'，北京时间；'+('所选月份为'+','.join(selected_months) if selected_months else '未限定日期'),
            '业务类型口径':type_labels,'状态筛选':status or '全部状态','员工筛选':employee,'完整扫描':complete,'扫描工单数':raw,'匹配工单数':match_count,'工单列表截断':match_count>len(matched),'状态分布（筛选前）':dict(counts),
            '超期口径可确认':not unresolved['缺少开始处理时间'],'员工口径可确认':not any(k in unresolved for k in ('多人处理字段口径需确认','无法按姓名核对员工')),'状态口径可确认':not any(k not in known_statuses for k in counts),'需核对项':dict(unresolved),'已识别字段':fields,'核心字段映射':core,
            '客户售后排行':[{'客户ID':cid,'客户':names.get(cid,cid),'工单数':count} for cid,count in customer_counts.most_common(100)],'客户排行截断':len(customer_counts)>100,'按月客户排行':[{'月份':m,'客户ID':cid,'客户':names.get(cid,cid),'工单数':n} for m,values in sorted(month_customers.items()) for cid,n in values.most_common(10)],
            '问题资料':{'描述字段':fields.get('问题描述'),'分类字段':fields.get('售后分类'),'有描述工单数':described,'有分类工单数':classified,'匹配工单数':match_count,'未解析分类编码数':unknown_categories,
                '售后分类频次':[{'分类':label,'工单数':n,'依据工单':category_examples[label]} for label,n in categories.most_common(30)],'分类排行截断':len(categories)>30,
                '相同问题原文频次':[{'原文片段':text_labels[key],'工单数':n,'依据工单':text_examples[key]} for key,n in texts.most_common(20)],'原文排行截断':len(texts)>20,
                '统计说明':'分类只来自CRM售后分类字段，可能是服务分类而非故障根因；原文频次仅按清理格式后完全相同的描述计数，不能当作语义故障类型频次。不用业务类型或工单主题冒充问题类型。'},
            '员工处理统计':[{'员工ID':key,'员工':name,'工单数':count,'口径':'完成时间范围内当前已完成工单（当前处理人，非历史参与人）' if time_basis=='completed' else '所选创建范围工单按当前实际处理人分组，不等于月度完成量'} for (key,name),count in employee_counts.most_common()],
            '工单':matched,'范围说明':'仅CRM授权账号可见的serviceCase工单；不代表售后服务全部菜单或历史处理轨迹。状态未知不能宣称该队列为空；快照统计会随状态变化。开始处理时间缺失不估算超期，处理人和完成时间缺失不估算员工完成量。'}
