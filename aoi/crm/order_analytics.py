"""Deterministic order statistics. The model never supplies SQL or status-code rules.

Metadata resolves field labels. Numeric approval codes require metadata labels or
administrator configuration; an unknown status is never considered approved.
All returned financial values are decimal strings, not binary float sums.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
import os
import re
import time

TZ = timezone(timedelta(hours=8))


def codes(name):
    return {v.strip() for v in os.environ.get(name, '').split(',') if v.strip()}


def scalar(value):
    if isinstance(value, dict):
        return str(value.get('name') or value.get('label') or value.get('id') or '')
    return '' if value is None else str(value).strip()


def money(value):
    # Reject ambiguous/localized representations; CRM numeric strings may contain commas.
    if isinstance(value, bool) or not re.fullmatch(r'-?\d+(?:\.\d+)?', str(value)):
        raise ValueError('金额不是明确数值')
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        raise ValueError('金额无效') from None
    if not result.is_finite() or abs(result) >= Decimal('1e18'):
        raise ValueError('金额超出范围')
    return result


def analyze(page, get_metadata, start_year, end_year, month=None, customer_name='', keyword='', resolver=None, progress=None):
    if type(start_year) is not int or type(end_year) is not int or not 2000 <= start_year <= end_year <= 2099 or end_year-start_year > 9:
        raise ValueError('统计年份须为2000至2099，单次最多10年')
    if month and (not re.fullmatch(r'20\d{2}-(0[1-9]|1[0-2])', month) or not start_year <= int(month[:4]) <= end_year):
        raise ValueError('统计月份须在指定年份范围内')
    period = (int(datetime(start_year, 1, 1, tzinfo=TZ).timestamp()*1000),
              int(datetime(end_year+1, 1, 1, tzinfo=TZ).timestamp()*1000))
    metadata = get_metadata('/rest/data/v2.0/xobjects/order/description')
    approved_codes = codes('AOI_CRM_ORDER_APPROVED_VALUES')
    cancelled_codes = codes('AOI_CRM_ORDER_CANCELLED_VALUES')
    active_codes = codes('AOI_CRM_ORDER_ACTIVE_VALUES')
    approved_active = os.environ.get('AOI_CRM_ORDER_APPROVAL_IMPLIES_ACTIVE') == '1'
    groups = {name: defaultdict(lambda: [0, Decimal(0), Decimal(0), 0])
              for name in ('年度', '月份', '客户', '机型', '业务员')}
    totals = defaultdict(lambda: [0, Decimal(0)])
    totals['CNY']
    names={}
    issues, excluded, missing = Counter(), Counter(), Counter()
    seen, customer_counts = set(), Counter()
    status_samples=Counter()
    cursor = None
    complete = False
    scanned = 0
    deadline = time.monotonic()+1200
    coverage=Counter()
    raw_customers=defaultdict(set)
    customer_max_orders={}
    customer_max_units={}
    max_orders=[]
    max_units=[]
    unit_missing=0
    for _ in range(20000):
        if time.monotonic() >= deadline:break
        try:
            result = page(month, customer_name, keyword, 50, cursor, metadata=metadata, period=period, resolve_names=False, progress=progress)
        except Exception:
            issues['分页请求失败'] += 1
            break
        if '合同' not in result:
            return {**result, '完整扫描':False, '业绩可确认':False, '说明':result.get('说明') or result.get('字段说明') or '未能完成订单扫描'}
        for record in result['合同']:
            key = record.get('合同ID')
            if not key:
                issues['缺少订单ID'] += 1
                continue
            if key in seen:
                issues['重复订单ID'] += 1
                continue
            seen.add(key)
            scanned += 1
            try:coverage[str(datetime.fromisoformat(record['创建时间']).astimezone(TZ).year)] += 1
            except (KeyError,ValueError,TypeError):pass
            else:
                raw_cid=scalar(record.get('客户ID'))
                if raw_cid:raw_customers[str(datetime.fromisoformat(record['创建时间']).astimezone(TZ).year)].add(raw_cid)
            approval = scalar(record.get('审批状态'))
            raw = scalar(record.get('审批状态原值', approval))
            status_samples[(raw,approval,scalar(record.get('订单状态原值',record.get('订单状态'))),scalar(record.get('订单状态')))] += 1
            if raw not in approved_codes and approval not in ('审批通过', '已审批', '已批准', '审核通过', '已通过', 'Approved', 'approved'):
                if approval in ('审批中','未提交','待审批','待提交','撤回','审批拒绝','审批不通过','驳回','已驳回','已取消','取消'):
                    excluded['未审批通过'] += 1
                else:issues['审批状态未知（需确认枚举映射）'] += 1
                continue
            status = scalar(record.get('订单状态'))
            status_raw = scalar(record.get('订单状态原值', status))
            if status_raw in cancelled_codes or (status not in ('未取消','未作废') and any(word in status for word in ('取消','作废','撤销'))):
                excluded['已取消或作废'] += 1
                continue
            if not (approved_active or status_raw in active_codes or status in ('正常','有效','已生效','执行中','已完成','已签约','生效','履行中','已履行','未生效','待生效','未取消','未作废')):
                issues['无法确认订单未取消'] += 1
                continue
            try:amount = money(record.get('合同金额'))
            except ValueError:
                issues['缺失或无效金额'] += 1
                continue
            currency = scalar(record.get('币种')) or 'CNY'
            if currency in ('人民币','RMB','人民币元'):currency='CNY'
            if currency != 'CNY':
                issues['币种与已确认CNY口径不符'] += 1
                continue
            try:year = str(datetime.fromisoformat(record['创建时间']).astimezone(TZ).year)
            except (KeyError, ValueError, TypeError):
                issues['无效创建时间'] += 1
                continue
            totals[currency][0] += 1
            totals[currency][1] += amount
            quantity = None
            try:
                quantity = money(record.get('机器数量'))
                if quantity < 0 or quantity != quantity.to_integral_value():quantity=None
            except ValueError:pass
            customer_id = scalar(record.get('客户ID'))
            entry={'订单ID':key,'订单编号':record.get('合同编号'),'客户ID':customer_id,'客户':scalar(record.get('客户')) or customer_id,'年度':year,'金额':str(amount),'币种':currency,'机器台数':str(quantity) if quantity is not None else None}
            if customer_id and (customer_id not in customer_max_orders or amount>Decimal(customer_max_orders[customer_id]['金额'])):customer_max_orders[customer_id]=entry
            max_orders.append(entry)
            max_orders=sorted(max_orders,key=lambda r:(-Decimal(r['金额']),r['订单ID']))[:30]
            if quantity is not None and quantity>0:
                unit_entry={**entry,'单台均价':str(amount/quantity)}
                if customer_id and (customer_id not in customer_max_units or amount/quantity>Decimal(customer_max_units[customer_id]['单台均价'])):customer_max_units[customer_id]=unit_entry
                max_units.append(unit_entry)
                max_units=sorted(max_units,key=lambda r:(-Decimal(r['单台均价']),r['订单ID']))[:30]
            else:unit_missing+=1
            if customer_id:
                customer_counts[(year, customer_id)] += 1
                names[customer_id]=scalar(record.get('客户')) or customer_id
            dimensions = {'年度':year,'月份':record['创建时间'][:7], '客户':customer_id, '机型':scalar(record.get('机型')), '业务员':scalar(record.get('业务员'))}
            for dimension, label in dimensions.items():
                if not label:
                    missing[dimension] += 1
                    continue
                group=groups[dimension][(year, currency, label)]
                group[0] += 1
                group[1] += amount
                if quantity is not None:group[2] += quantity
                else:group[3] += 1
        if progress:progress(scanned,f'已扫描 {scanned} 条订单，正在核验及跨年聚合')
        if result.get('还有下一页') is False:
            complete=True
            break
        next_id=result.get('下一页游标')
        if not next_id or (cursor and int(next_id)>=int(cursor)):
            issues['分页游标无效'] += 1
            break
        cursor=next_id
    if scanned==0:issues['未匹配原始订单，不能确认零业绩；需核对日期及查询范围']+=1
    cohort=[]
    for cid in {cid for _,cid in customer_counts}:
        purchases=[groups['客户'].get((str(y),'CNY',cid)) for y in range(start_year,end_year+1)]
        if not all(purchases):continue
        cohort.append({'客户ID':cid,'客户':names.get(cid,cid),'购买年份':list(range(start_year,end_year+1)),
                       '累计订单数':sum(v[0] for v in purchases),'累计金额':str(sum((v[1] for v in purchases),Decimal(0))),
                       '累计机器台数':str(sum((v[2] for v in purchases),Decimal(0))) if not any(v[3] for v in purchases) else None})
    cohort.sort(key=lambda r:(-Decimal(r['累计金额']),r['客户ID']))
    if resolver:
        priority=[r['客户ID'] for r in cohort[:30]+max_orders+max_units if r['客户ID']]
        priority.extend(cid for (_,cid),n in sorted(customer_counts.items(),key=lambda item:-item[1])[:60])
        names.update(resolver(list(dict.fromkeys(priority))))
        for r in cohort+max_orders+max_units+list(customer_max_orders.values())+list(customer_max_units.values()):r['客户']=names.get(r['客户ID'],r['客户ID'])
    output={}
    truncation={}
    for dimension, values in groups.items():
        ordered=sorted(values.items(), key=lambda item:(-item[1][1],item[0]))
        output[dimension]=[{'年度':y,'币种':c,'分组':label,'名称':names.get(label,label) if dimension=='客户' else label,'有效订单数':v[0],'金额':str(v[1]),
                            '机器台数':str(v[2]) if v[3]==0 else None,'缺少有效台数的订单数':v[3]}
                           for (y,c,label),v in (ordered[:120] if dimension in ('年度','月份') else ordered[:30])]
        truncation[dimension]=len(ordered)>(120 if dimension in ('年度','月份') else 30)
    repurchase=[]
    for year in range(start_year,end_year+1):
        counts=[count for (y,_),count in customer_counts.items() if y==str(year)]
        repeated=sum(count>=2 for count in counts)
        repurchase.append({'年度':str(year),'下单客户数':len(counts),'重复下单客户数':repeated,
                           '期内重复下单客户占比':str(Decimal(repeated)/Decimal(len(counts))) if counts else None})
    rankings=[{'年度':y,'客户ID':cid,'客户':names.get(cid,cid),'有效订单数':n} for (y,cid),n in sorted(customer_counts.items(),key=lambda item:(-item[1],item[0])) if n>=2]
    yearly=[]
    previous=None
    for year in range(start_year,end_year+1):
        value=groups['年度'].get((str(year),'CNY',str(year)),[0,Decimal(0)])[1]
        yearly.append({'年度':str(year),'币种':'CNY','已核实金额':str(value),'同比变化率':str((value-previous)/previous) if previous and complete and not issues else None})
        previous=value
    monthly=[]
    now=datetime.now(TZ)
    for year in range(start_year,end_year+1):
        for number in range(1,13):
            label=f'{year:04d}-{number:02d}'
            if month and label!=month:continue
            group=groups['月份'].get((str(year),'CNY',label),[0,Decimal(0)])
            future=(year,number)>(now.year,now.month)
            monthly.append({'月份':label,'币种':'CNY','有效订单数':group[0] if scanned and not future else None,'金额':str(group[1]) if scanned and not future else None,'状态':'尚未到月' if future else '未匹配原始数据，待核对' if not scanned else '已核实' if complete and not issues else '仅已核实小计，非完整业绩'})
    from aoi.crm.periods import monthly_growth
    monthly_growth(monthly,complete and not issues)
    return {'来源对象':'order','期间':month or f'{start_year}至{end_year}',
            '缓存状态':result.get('缓存状态',{}),'统计口径':'北京时间创建期间内、审批通过且未取消的订单/合同金额；非回款或会计收入。未标币种按用户确认的CNY。',
            '年度扫描覆盖':[{'年度':str(y),'已扫描原始订单数':coverage[str(y)],'原始下单客户数':len(raw_customers[str(y)]),'核实有效下单客户数':sum(1 for yy,cid in customer_counts if yy==str(y)),'无记录结论可确认':complete and scanned>0} for y in range(start_year,end_year+1)],
            '跨年连续购买客户':{'统计完整':complete and not issues and not missing['客户'],'满足每年购买的客户数':len(cohort),'连续购买客户单笔最大订单排名':sorted((customer_max_orders[r['客户ID']] for r in cohort),key=lambda r:-Decimal(r['金额']))[:30],'连续购买客户单台均价排名':sorted((customer_max_units[r['客户ID']] for r in cohort if r['客户ID'] in customer_max_units),key=lambda r:-Decimal(r['单台均价']))[:30],'按累计金额排名':cohort[:30],'按累计订单数排名':sorted(cohort,key=lambda r:(-r['累计订单数'],r['客户ID']))[:30],
                '按累计机器台数排名':sorted((r for r in cohort if r['累计机器台数'] is not None),key=lambda r:(-Decimal(r['累计机器台数']),r['客户ID']))[:30],'台数排名可确认':complete and not issues and all(r['累计机器台数'] is not None for r in cohort),'排名列表截断':len(cohort)>30,'口径':'先在完整客户年度聚合中求每年均有有效订单的交集，再按累计金额排名；订单数、金额、机器台数分别返回，不混用。'},
            '最大订单分析':{'单笔金额排名':max_orders,'单台均价排名':max_units,'单笔排名可确认':complete and not issues,'单台排名可确认':complete and not issues and not unit_missing,'缺少有效台数订单数':unit_missing,'范围':'全部核实订单；跨年连续客户的最大订单另见跨年连续购买客户'},
            '完整扫描':complete,'扫描订单数':scanned,'业绩可确认':complete and not issues,
            '已核实有效订单小计':[{ '币种':c,'有效订单数':v[0],'金额':str(v[1])} for c,v in totals.items()],
            '状态取值核对':[{'审批原值':a,'审批名称':b,'订单状态原值':c,'订单状态名称':d,'条数':n} for (a,b,c,d),n in status_samples.most_common(30)],'待核实订单原因':dict(issues),'已排除订单':dict(excluded),'分组统计':output,'分组列表截断':truncation,
            '缺失维度订单数':dict(missing),'年度重复下单':repurchase,'重复下单客户排行':rankings[:30],'复购排行截断':len(rankings)>30,'年度业绩变化':yearly,'月度业绩':monthly,
            '复购口径':'同一年度内同客户ID的有效订单至少2笔；不等同跨年留存率或新客户赢单率。缺失客户ID未进入分母。',
            '范围说明':'仅授权账号可见记录；待核实记录不计入小计，有待核实或扫描未完成时不能将小计作为完整业绩。分组最多返回各维度金额前30组，完整汇总不受列表截断影响。机型及业务员仅用对应明确字段；创建人不等同业务员，订单数不等同机器台数。'}
