"""Private SQLite order mirror; atomic sync, token/field isolation, modified-time deltas.

A daily full rebuild reconciles deletions/visibility changes. Failed sync rolls back;
no stale snapshot is silently presented as fresh. Credentials are never stored.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from crm_dates import date_ms,date_summary,field_value

_MEMO={}


def matches(row, conditions):
    for condition in conditions:
        match=re.fullmatch(r'(\w+) (>=|<|=) (\d+)',condition)
        if match:
            field,op,value=match.groups()
            actual=field_value(row,field)
            # Epoch bounds identify date predicates. IDs must retain full integer precision.
            if op in ('>=','<') and 100_000_000_000<=int(value)<=5_000_000_000_000 and field!='id':

                if actual is None or actual=='':return False
                actual=date_ms(actual);value=int(value)
            else:
                if isinstance(actual,dict):actual=actual.get('id')
                try:actual=int(actual);value=int(value)
                except (ValueError,TypeError):return False
            if not {'>=':actual>=value,'<':actual<value,'=':actual==value}[op]:return False
        elif (membership:=re.fullmatch(r'(\w+) in \(([0-9,]+)\)',condition)):
            actual=field_value(row,membership[1]);actual=actual.get('id',actual.get('value')) if isinstance(actual,dict) else actual
            if str(actual) not in membership[2].split(','):return False
        elif condition.startswith('(') and condition.endswith(')'):
            parts=condition[1:-1].split(' or ')
            checks=[re.fullmatch(r"(\w+) like '%([^']*)%'",part) for part in parts]
            if not all(checks):raise ValueError('不支持的缓存筛选条件')
            if not any(m[2].casefold() in str(row.get(m[1],'')).casefold() for m in checks):return False
        else:raise ValueError('不支持的缓存筛选条件')
    return True


def read(directory,token,fields,modified,fetch,conditions,limit,progress=None,object_name='order',metadata=None):
    if object_name not in ('order','serviceCase'):raise ValueError('未开放的缓存对象')
    fingerprint=hashlib.sha256(token.encode()).hexdigest()
    signature=hashlib.sha256(json.dumps(['exhaust-until-empty-v2',object_name,fields,modified]).encode()).hexdigest()
    memo_key=(str(directory),fingerprint,signature)
    if memo_key not in _MEMO:
        root=Path(directory);root.mkdir(parents=True,exist_ok=True)
        try:root.chmod(0o700)
        except OSError:pass
        path=root/((object_name+'-' if object_name!='order' else '')+fingerprint+'.sqlite3')
        with sqlite3.connect(path,timeout=1320) as db:
            db.execute('CREATE TABLE IF NOT EXISTS rows (id TEXT PRIMARY KEY, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY, body TEXT NOT NULL)')
            db.commit()
            db.execute('BEGIN IMMEDIATE')
            stored=db.execute('SELECT body FROM state WHERE id=1').fetchone()
            state=json.loads(stored[0]) if stored else {}
            run=os.environ.get('AOI_CRM_CACHE_RUN','')
            if not run or state.get('run')!=run or state.get('signature')!=signature:
                now=time.time()
                full=not state or state.get('signature')!=signature or now-state.get('full',0)>=86400 or not modified or os.environ.get('AOI_CRM_CACHE_FORCE_FULL')=='1'
                if full:db.execute('DELETE FROM rows')
                filters=[] if full else [f"{modified} >= {max(0,int((state['sync']-300)*1000))}"]
                cursor=None
                for page_number in range(20000):
                    if time.time()-now>1200:raise RuntimeError('CRM缓存同步超时；本次未更新缓存，请重试')
                    batch=fetch(object_name,fields,filters+([f'id < {cursor}'] if cursor else []),100)
                    if not batch:break
                    for row in batch:
                        key=str(row.get('id',''))
                        if not re.fullmatch('[1-9][0-9]*',key):raise RuntimeError('CRM缓存同步缺少有效ID')
                        if cursor and int(key)>=int(cursor):raise RuntimeError('CRM同步游标未推进')
                        db.execute('INSERT OR REPLACE INTO rows VALUES (?,?)',(key,json.dumps(row,ensure_ascii=False)))
                    if progress:progress((page_number+1)*100,f'正在同步CRM缓存：已读取第{page_number+1}页（'+('首次/定期全量' if full else '增量更新')+'）')
                    next_id=min(int(row['id']) for row in batch)
                    if cursor and next_id>=int(cursor):raise RuntimeError('CRM同步分页异常')
                    cursor=str(next_id)
                else:raise RuntimeError('CRM缓存同步达到分页上限，未提交不完整缓存')
                state={'signature':signature,'sync':now,'full':now if full else state['full'],'mode':'full' if full else 'incremental','run':run}
                db.execute('INSERT OR REPLACE INTO state VALUES (1,?)',(json.dumps(state),))
            if metadata is not None:
                from crm_replay import metadata_snapshot
                state['metadata']=metadata_snapshot(metadata,fields)
                state['object']=object_name
                db.execute('INSERT OR REPLACE INTO state VALUES (1,?)',(json.dumps(state),))
            rows=[json.loads(body) for body, in db.execute('SELECT body FROM rows')]
        try:path.chmod(0o600)
        except OSError:pass
        _MEMO[memo_key]=(rows,state)
    rows,state=_MEMO[memo_key]
    date_fields=set()
    for condition in conditions:
        match=re.fullmatch(r'(\w+) (>=|<) (\d+)',condition)
        if match and match[1]!='id' and 100_000_000_000<=int(match[3])<=5_000_000_000_000:date_fields.add(match[1])
    diagnostics=[date_summary(rows,key) for key in sorted(date_fields)]
    if any(d['无法解析数'] or (d['缺失数'] and object_name=='order') for d in diagnostics):
        raise ValueError('缓存日期校验失败，不能把筛选失败当作零业绩。请运行 python diagnose_crm_data.py 查看安全的日期格式与年份分布。')
    selected=sorted((r for r in rows if matches(r,conditions)),key=lambda r:int(r['id']),reverse=True)
    return selected[:limit],{'同步方式':state['mode'],'同步时间戳':state['sync'],'缓存记录数':len(rows),'日期校验':diagnostics,'筛选后记录数':len(selected),'删除及权限变更核对':'每24小时全量重建；当前授权变更会使用独立缓存'}
