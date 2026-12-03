"""Bounded clarification forms. Answers refine the original query, never select SQL."""
METRIC={'order_max':'单笔订单总金额最大（不是单台均价）','unit_price_max':'订单金额除以设备台数，单台均价最大'}

def form(question):
    return {'intent':'clarify','answer':'请选择“单台订单最大”的统计口径，选择后自动沿用原问题查询；当年统计截至本次查询时已创建的订单。',
            'steps':[],'clarifications':[{'id':'metric','title':'你要比较哪一种最大金额？','options':[{'value':k,'label':v} for k,v in METRIC.items()]}]}

def validate(value):
    if value is None:return {}
    import re
    if not isinstance(value,dict) or set(value)-{'metric','month','domain'}:raise ValueError('确认选项无效，请重新选择')
    if 'domain' in value and value['domain'] not in ('contracts','service'):raise ValueError('业务对象确认无效')
    if 'metric' in value and value['metric'] not in METRIC:raise ValueError('金额口径无效')
    if 'month' in value and (not isinstance(value['month'],str) or not re.fullmatch(r'20\d{2}-(0[1-9]|1[0-2])',value['month'])):raise ValueError('月份确认无效')
    return value

def options(value):
    """Accept only a bounded display schema; no tool names or executable fields."""
    import re
    if not isinstance(value,list) or not 1<=len(value)<=3:return []
    result=[]
    for item in value:
        if not isinstance(item,dict) or not re.fullmatch('[a-z][a-z0-9_]{0,31}',str(item.get('id',''))):return []
        title=item.get('title');choices=item.get('options')
        if not isinstance(title,str) or not 1<=len(title)<=300 or not isinstance(choices,list) or not 2<=len(choices)<=4:return []
        if any(not isinstance(c,dict) or any(not isinstance(c.get(k),str) or not 1<=len(c[k])<=300 for k in ('label','value')) for c in choices):return []
        result.append({'id':item['id'],'title':title,'options':[{'label':c['label'],'value':c['value']} for c in choices]})
    return result
