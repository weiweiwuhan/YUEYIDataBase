"""Private read-through cache for authorized account ID -> accountName lookups.

Names are positive-only, short-lived, isolated by administrator directory and
authorization fingerprint. Expired names are not returned after lookup failure.
The .sqlite extension separates this lookup cache from raw replayable .sqlite3
object snapshots. No credentials are stored in either table or file name.
"""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import re
import sqlite3
import time


def resolve(directory,token,ids,known,lookup):
    keys=list(dict.fromkeys(str(value).lstrip('0') for value in ids if re.fullmatch(r'[0-9]{1,40}',str(value)) and str(value).strip('0')))
    names={key:value.strip() for key,value in (known or {}).items() if key in keys and isinstance(value,str) and value.strip() and value.strip()!=key}
    try:ttl=int(os.environ.get('AOI_CRM_CACHE_TTL_SECONDS','300'))
    except ValueError:raise ValueError('AOI_CRM_CACHE_TTL_SECONDS须为0至3600的整数') from None
    if not 0<=ttl<=3600:raise ValueError('AOI_CRM_CACHE_TTL_SECONDS须为0至3600的整数')
    if not keys:return names
    refresh=any(os.environ.get(k)=='1' for k in ('AOI_CRM_CACHE_REFRESH','AOI_CRM_CACHE_FORCE_FULL'))
    path=Path(directory)/('account-names-'+hashlib.sha256(token.encode()).hexdigest()+'.sqlite')
    available=True;now=time.time()
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        path.touch(mode=0o600,exist_ok=True)
        try:path.parent.chmod(0o700);path.chmod(0o600)
        except OSError:pass
        with closing(sqlite3.connect(path,timeout=5)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS names (id TEXT PRIMARY KEY,name TEXT NOT NULL,checked_at REAL NOT NULL)');db.commit()
            if not refresh and ttl:
                for start in range(0,len(keys),100):
                    batch=keys[start:start+100]
                    for key,name in db.execute('SELECT id,name FROM names WHERE id IN ('+','.join('?' for _ in batch)+') AND checked_at > ? AND checked_at <= ?',(*batch,now-ttl,now)):
                        names.setdefault(key,name)
    except (OSError,sqlite3.Error):available=False
    missing=[key for key in keys if key not in names]
    if not missing:return names
    result=lookup(missing,names)
    fresh={key:value.strip() for key,value in result.items() if key in missing and isinstance(value,str) and value.strip() and value.strip()!=key}
    names.update(fresh)
    if available and fresh:
        try:
            with closing(sqlite3.connect(path,timeout=5)) as db:
                with db:db.executemany('INSERT OR REPLACE INTO names VALUES (?,?,?)',[(key,name,time.time()) for key,name in fresh.items()])
        except (OSError,sqlite3.Error):pass
    return names
