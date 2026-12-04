"""Read-only cache diagnostics; prints only schema/type/year aggregates, no records.

Run with the same AOI_DATA as the web service. No CRM API access or login required.
Never prints cache file fingerprints, customer names, IDs, amounts or credentials.
"""
from aoi.paths import PROJECT_ROOT
import argparse
import json
import os
from pathlib import Path
import sqlite3
from aoi.crm.dates import date_summary


def inspect_cache(path):
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as db:
        rows=[json.loads(body) for body, in db.execute('SELECT body FROM rows')]
    keys=set().union(*(row.keys() for row in rows)) if rows else set()
    date_keys=sorted(k for k in keys if any(term in k.casefold() for term in ('created','modified','updated','finished','completed','closed','日期','时间')))
    if 'createdAt' not in date_keys:date_keys.insert(0,'createdAt')
    return {'对象':'serviceCase' if path.name.startswith('serviceCase-') else 'order','缓存记录数':len(rows),'缓存字段名称':sorted(keys),'日期字段诊断':[date_summary(rows,key) for key in date_keys[:30]]}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',type=Path,default=Path(os.environ.get('AOI_DATA',PROJECT_ROOT/'data')),help='与网页服务相同的AOI_DATA目录')
    args=parser.parse_args(argv)
    root=args.data_dir/'private_crm'/'cache'
    print('只读诊断：不访问CRM API；不输出客户、订单ID、金额、Token或Secret。')
    files=sorted(root.rglob('*.sqlite3')) if root.is_dir() else []
    if not files:
        print('未发现CRM缓存，请确认AOI_DATA或用 --data-dir 指定网页实际数据目录。');return 1
    results=[]
    for index,path in enumerate(files,1):
        try:results.append({'缓存序号':index,**inspect_cache(path)})
        except (sqlite3.Error,ValueError,TypeError,OSError):results.append({'缓存序号':index,'错误':'缓存结构无法读取；未输出原始内容'})
    print(json.dumps(results,ensure_ascii=False,indent=2));return 0


if __name__=='__main__':raise SystemExit(main())
