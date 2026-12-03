"""Keep financial coverage and all annual totals ahead of bounded ranking examples."""
from copy import deepcopy


def analytics_preview(data):
    result=deepcopy(data)
    trimmed=[]
    def cap(node,key,limit):
        rows=node.get(key)
        if isinstance(rows,list) and len(rows)>limit:
            node[key]=rows[:limit];trimmed.append(key)
    for key in ('按累计金额排名','按累计订单数排名','按累计机器台数排名','连续购买客户单笔最大订单排名','连续购买客户单台均价排名'):
        cap(result.get('跨年连续购买客户',{}),key,5)
    for key in ('单笔金额排名','单台均价排名'):cap(result.get('最大订单分析',{}),key,5)
    for key in list(result.get('分组统计',{})):
        cap(result['分组统计'],key,24 if key=='月份' else 10 if key=='年度' else 5)
    cap(result,'重复下单客户排行',5)
    cap(result,'状态取值核对',10)
    result['AI展示裁剪']=trimmed
    result['摘要规则']='年度扫描覆盖、年度业绩变化、年度重复下单、期间和核实标记均保留；AI展示裁剪只缩减排名示例，完整工具结果仍在页面原始依据中。不能因排名示例缺失而推断没有年度数据。'
    priority=('来源对象','期间','统计口径','完整扫描','业绩可确认','扫描订单数','缓存状态','年度扫描覆盖','月度业绩','年度业绩变化','年度重复下单','已核实有效订单小计','待核实订单原因','已排除订单','缺失维度订单数')
    return {**{key:result[key] for key in priority if key in result},**result}
