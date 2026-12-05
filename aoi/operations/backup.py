"""Portable full AOI_DATA backup. Originals are never opened by SQLite or changed."""
from contextlib import closing
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import tempfile
import zipfile

SQLITE_FILES = {'aoi.db', 'rag/qa.sqlite3', 'private_knowledge/vault.sqlite3'}
JOURNALS = ('-wal', '-shm', '-journal')
FORMAT = 'aoi-runtime-backup-v1'


def inventory(root):
    result = {}
    def failed(error):
        raise error
    for directory, children, names in os.walk(root, followlinks=False, onerror=failed):
        for name in children+names:
            if (Path(directory)/name).is_symlink():
                raise ValueError('数据目录含符号链接，请单独保全外部资源后再备份')
        for name in names:
            path = Path(directory)/name
            stat = path.stat()
            result[path.relative_to(root).as_posix()] = (stat.st_size, stat.st_mtime_ns)
    return result


def _hash(stream):
    hasher = hashlib.sha256()
    size = 0
    for block in iter(lambda: stream.read(1024*1024), b''):
        hasher.update(block);size += len(block)
    return hasher.hexdigest(), size


def _safe_name(name):
    p = PurePosixPath(name)
    return name.startswith('data/') and not p.is_absolute() and '\\' not in name and all(x not in ('.','..','') for x in name.split('/'))


def verify_backup(archive):
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        if len(entries) > 200002 or len({e.filename for e in entries}) != len(entries):
            raise ValueError('备份文件数量过多或包含重复路径')
        meta = z.getinfo('backup-manifest.json')
        if meta.file_size > 16*1024*1024:
            raise ValueError('备份清单过大')
        manifest = json.loads(z.read(meta))
        if not isinstance(manifest,dict):
            raise ValueError('备份清单须为对象')
        files = manifest.get('files')
        if manifest.get('format') != FORMAT or not isinstance(files,list) or len(files)>200000:
            raise ValueError('备份清单格式不兼容')
        expected = {'backup-manifest.json','RESTORE.md'}
        total = 0
        for item in files:
            if not isinstance(item,dict) or not isinstance(item.get('path'),str) or not _safe_name(item['path']):
                raise ValueError('备份清单包含不安全路径')
            name = item['path']
            if name in expected or not re.fullmatch('[0-9a-f]{64}',str(item.get('sha256',''))):
                raise ValueError('备份清单路径重复或指纹无效')
            expected.add(name)
            info = z.getinfo(name)
            if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                raise ValueError('备份包含符号链接')
            with z.open(info) as stream:
                hashed, size = _hash(stream)
            if hashed != item['sha256'] or size != item.get('size'):
                raise ValueError('备份文件校验失败：'+name)
            total += size
        if expected != {e.filename for e in entries}:
            raise ValueError('备份包含清单之外的文件或缺失文件')
        return {'verified':True,'file_count':len(files),'bytes':total,'created_at':manifest.get('created_at'),
                'sqlite_snapshots':manifest.get('sqlite_snapshots',[])}


def create_backup(data_dir, output, project_root, server_stopped=False, progress=lambda message: None):
    if server_stopped is not True:
        raise ValueError('请先停止网站及写入进程，再添加--server-stopped；工具不会自动停止服务')
    data_dir, output, project_root = (Path(p).expanduser().resolve() for p in (data_dir,output,project_root))
    if not (data_dir/'aoi.db').is_file():
        raise ValueError('所选数据目录没有aoi.db，请先核对实际AOI_DATA')
    if output.is_relative_to(data_dir) or output.is_relative_to(project_root):
        raise ValueError('备份目标必须位于运行数据和代码工程之外')
    if output.exists():
        raise FileExistsError('备份已存在，不会覆盖：'+str(output))
    before = inventory(data_dir)
    if len(before)>200000:
        raise ValueError('文件数量超过当前备份容量，请按模块另行保全')
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.aoi-backup-',dir=output.parent) as temporary:
        temporary = Path(temporary)
        snapshots, excluded = {}, set()
        for name in sorted(SQLITE_FILES.intersection(before)):
            progress('创建SQLite一致性副本：'+name)
            clone_dir = temporary/('db-'+str(len(snapshots)))
            clone_dir.mkdir()
            clone = clone_dir/'source.db'
            for suffix in ('',*JOURNALS):
                relative = name+suffix
                if relative in before:
                    shutil.copyfile(data_dir/relative, Path(str(clone)+suffix))
                    if suffix:
                        excluded.add(relative)
            destination = clone_dir/'snapshot.db'
            # Recovery/checkpoint operations take place only in the disposable clone.
            with closing(sqlite3.connect(clone)) as source, closing(sqlite3.connect(destination)) as target:
                if [r[0] for r in source.execute('PRAGMA quick_check')] != ['ok']:
                    raise ValueError('数据库完整性检查未通过：'+name)
                source.backup(target)
            snapshots[name] = destination
        archive = temporary/'complete.zip'
        files = []
        with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
            for index,name in enumerate(sorted(set(before)-excluded),1):
                source = snapshots.get(name,data_dir/name)
                target = 'data/'+name
                hasher = hashlib.sha256();size=0
                with source.open('rb') as incoming, z.open(target,'w',force_zip64=True) as outgoing:
                    for block in iter(lambda: incoming.read(1024*1024),b''):
                        outgoing.write(block);hasher.update(block);size+=len(block)
                files.append({'path':target,'size':size,'sha256':hasher.hexdigest()})
                if index%50==0:
                    progress('已归档'+str(index)+'个文件')
            version = json.loads((project_root/'version.json').read_text('utf-8')) if (project_root/'version.json').is_file() else {}
            manifest = {'format':FORMAT,'created_at':datetime.now(timezone(timedelta(hours=8))).isoformat(),
                        'application_version':version.get('version'), 'source_data_directory':str(data_dir),
                        'sqlite_snapshots':sorted(snapshots),'files':files,
                        'scope':'包含所选AOI_DATA内的文件与已登记SQLite库快照；不包含外部模型、NAS、MySQL服务或Windows凭据管理器。'}
            z.writestr('backup-manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2))
            z.writestr('RESTORE.md','# 恢复说明\n\n先停止服务，保留现有数据及本备份。将data目录解压到全新工程外目录，再以AOI_DATA指定它验证。不要覆盖原目录。\n\n备份包含账号哈希、私人资料及CRM缓存，勿提交Git或公开分享。外部模型、NAS与Windows授权需另外保全。\n')
        if inventory(data_dir) != before:
            raise ValueError('备份期间数据发生变化，未生成最终文件；请停止全部写入后重试')
        progress('逐文件核对备份清单、CRC和SHA256')
        checked = verify_backup(archive)
        created = False
        try:
            with output.open('xb') as target, archive.open('rb') as source:
                created=True
                shutil.copyfileobj(source,target,1024*1024)
                target.flush();os.fsync(target.fileno())
        except BaseException:
            if created:
                output.unlink(missing_ok=True)
            raise
    return {**checked,'path':str(output),'source_data_directory':str(data_dir)}
