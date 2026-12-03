"""One explicit Beijing-time date decoder for CRM cache, validation and grouping.

Understands ISO/local dates and epoch seconds/milliseconds/microseconds, including
numeric strings. Unrecognised values raise instead of silently filtering to zero.
"""
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
import re

TZ=timezone(timedelta(hours=8))


def field_value(row,key):
    if key in row:return row[key]
    matches=[value for name,value in row.items() if isinstance(name,str) and isinstance(key,str) and name.casefold()==key.casefold()]
    if len(matches)>1:raise ValueError('CRM字段大小写匹配不唯一')
    return matches[0] if matches else None


def date_ms(value):
    if isinstance(value,bool) or value is None:raise ValueError('CRM日期为空或类型无效')
    if isinstance(value,dict):
        candidates=[value[k] for k in ('value','timestamp','$date') if k in value]
        if not candidates:raise ValueError('CRM日期包装格式未识别')
        parsed={date_ms(v) for v in candidates}
        if len(parsed)!=1:raise ValueError('CRM日期包装值冲突')
        return parsed.pop()
    text=str(value).strip()
    wrapped=re.fullmatch(r'/Date\((-?\d+)(?:[+-]\d{4})?\)/',text)
    if wrapped:text=wrapped[1]
    if isinstance(value,str) and re.fullmatch(r'(?:19|20)\d{6}',text):
        try:return int(datetime.strptime(text,'%Y%m%d').replace(tzinfo=TZ).timestamp()*1000)
        except ValueError:pass
    if re.fullmatch(r'[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?',text):
        try:number=Decimal(text)
        except InvalidOperation:raise ValueError('CRM日期数值无效') from None
        if not number.is_finite():raise ValueError('CRM日期数值无效')
        magnitude=abs(number)
        if magnitude>=Decimal('1e14'):number/=1000  # epoch microseconds
        elif magnitude<Decimal('1e11'):number*=1000  # epoch seconds
        result=int(number)
    else:
        text=text.replace('年','-').replace('月','-').replace('日','').replace('/','-')
        try:
            date=datetime.fromisoformat(text)
            if date.tzinfo is None:date=date.replace(tzinfo=TZ)
            result=int(date.timestamp()*1000)
        except (ValueError,OverflowError,OSError):raise ValueError('CRM日期格式未识别') from None
    try:year=datetime.fromtimestamp(result/1000,TZ).year
    except (ValueError,OverflowError,OSError):raise ValueError('CRM日期超出范围') from None
    if not 1970<=year<=2100:raise ValueError('CRM日期超出支持范围')
    return result


def date_iso(value):
    return datetime.fromtimestamp(date_ms(value)/1000,TZ).isoformat(timespec='seconds')


def date_summary(rows,field):
    """Safe aggregate diagnostics: no IDs, dates, names, amounts or credentials."""
    from collections import Counter
    types=Counter();years=Counter();encodings=Counter();missing=invalid=0
    for row in rows:
        value=field_value(row,field)
        if value is None or value=='':missing+=1;continue
        types[type(value).__name__]+=1
        try:
            years[str(datetime.fromtimestamp(date_ms(value)/1000,TZ).year)]+=1
            raw=value
            if isinstance(raw,dict):encodings['包装日期']+=1
            elif re.fullmatch(r'[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?',str(raw).strip()):
                size=abs(Decimal(str(raw)))
                encodings['微秒时间戳' if size>=Decimal('1e14') else '秒时间戳' if size<Decimal('1e11') else '毫秒时间戳']+=1
            else:encodings['日期字符串']+=1
        except ValueError:invalid+=1
    return {'字段':field,'记录数':len(rows),'缺失数':missing,'无法解析数':invalid,'值类型':dict(types),'日期编码':dict(encodings),'年份分布':dict(sorted(years.items()))}
