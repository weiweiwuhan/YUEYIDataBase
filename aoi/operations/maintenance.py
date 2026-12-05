"""Admin-only, on-demand diagnostics. No repairs, deletes or data migrations."""
from collections import defaultdict
from datetime import datetime, timezone, timedelta
import copy
import hashlib
import ntpath
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
import uuid
from aoi.storage.schema import T


def stamp():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds')


def require_admin(user):
    if not isinstance(user, dict) or user.get('role') != 'admin':
        raise PermissionError('仅管理员可以使用系统维护')


class MaintenanceService:
    def __init__(self, data_root, project_root, connect, execute, mysql=False):
        self.root = Path(data_root).resolve()
        self.project = Path(project_root).resolve()
        self.connect, self.execute, self.mysql = connect, execute, mysql
        self.lock = threading.RLock()
        self.jobs = {}
        self.cached_status = None
        self.status_expires = 0

    def status(self, user):
        require_admin(user)
        with self.lock:
            if self.cached_status is not None and time.monotonic() < self.status_expires:
                return copy.deepcopy(self.cached_status)
        c = self.connect()
        try:
            counts = {t['name']: self.execute(c, 'SELECT COUNT(*) AS n FROM `'+t['name']+'`').fetchone()['n'] for t in T}
            counts['app_users'] = self.execute(c, 'SELECT COUNT(*) AS n FROM app_users').fetchone()['n']
        finally:
            c.close()
        tracked = None
        try:
            p = subprocess.run(['git', '-C', str(self.project), 'ls-files', '--', 'data/aoi.db'],
                               capture_output=True, timeout=2, check=True)
            tracked = bool(p.stdout.strip())
        except (OSError, subprocess.SubprocessError):
            pass
        disk = shutil.disk_usage(self.root)
        result = {'data_root': str(self.root), 'project_root': str(self.project),
                  'engine': 'MySQL' if self.mysql else 'SQLite',
                  'database_path': None if self.mysql else str(self.root/'aoi.db'),
                  'data_inside_project': self.root.is_relative_to(self.project),
                  'legacy_database_tracked': tracked, 'counts': counts, 'disk_free_bytes': disk.free,
                  'suggested_backup_dir': str(self.project.parent/'AOI_Backups'),
                  'checked_at': stamp(), 'backup_supported': not self.mysql,
                  'note': '实际运行路径取自当前服务器；状态缓存10秒。资料巡检仅点击后执行，不自动修复或删除。'}
        with self.lock:
            self.cached_status = result
            self.status_expires = time.monotonic()+10
        return copy.deepcopy(result)

    def _public(self, job):
        return copy.deepcopy({k: v for k, v in job.items() if k != 'owner'})

    def start(self, user, payload):
        require_admin(user)
        if not isinstance(payload, dict) or not isinstance(payload.get('verify_hashes', False), bool):
            raise ValueError('verify_hashes须为布尔值')
        with self.lock:
            active = next((j for j in self.jobs.values() if j['state'] in ('queued', 'running')), None)
            if active:
                if active['owner'] == user['id']:
                    return self._public(active)
                raise ValueError('已有管理员正在巡检，请稍后重试')
            while len(self.jobs) >= 10:
                del self.jobs[next(iter(self.jobs))]
            jid = uuid.uuid4().hex
            self.jobs[jid] = {'id': jid, 'owner': user['id'], 'state': 'queued', 'percent': 0,
                              'message': '等待检查', 'created_at': stamp(), 'result': None}
            threading.Thread(target=self._run, args=(jid, payload.get('verify_hashes', False)), daemon=True).start()
            return self._public(self.jobs[jid])

    def get(self, user, jid):
        require_admin(user)
        with self.lock:
            job = self.jobs.get(jid)
            if not job or job['owner'] != user['id']:
                raise ValueError('巡检任务不存在或不属于当前账号')
            return self._public(job)

    def _progress(self, jid, percent, message):
        with self.lock:
            self.jobs[jid].update(state='running', percent=percent, message=message)

    def _run(self, jid, verify_hashes):
        try:
            result = self.inspect(verify_hashes, lambda p, m: self._progress(jid, p, m))
            with self.lock:
                self.jobs[jid].update(state='done', percent=100, message='巡检完成', result=result)
        except Exception:
            with self.lock:
                self.jobs[jid].update(state='failed', message='巡检未完成，请检查磁盘权限及数据库连接；未修改原资料。')

    def inspect(self, verify_hashes=False, progress=lambda p, m: None):
        progress(5, '核对数据库与资料引用')
        c = self.connect()
        try:
            if not self.mysql:
                c.execute('BEGIN')
            assets = [dict(r) for r in self.execute(c, 'SELECT id,file_name,relative_path,storage_mode,file_size,sha256,status FROM assets ORDER BY id').fetchall()]
            checks = {'quick_check': None, 'foreign_key_issue_count': None}
            if not self.mysql:
                checks['quick_check'] = [r[0] for r in c.execute('PRAGMA quick_check(20)')]
                checks['foreign_key_issue_count'] = sum(1 for _ in c.execute('PRAGMA foreign_key_check'))
        finally:
            c.close()
        uploads = (self.root/'uploads').resolve()
        known, digests = set(), defaultdict(list)
        issues, issue_counts = [], defaultdict(int)
        def issue(kind, asset):
            issue_counts[kind] += 1
            if len(issues) < 100:
                issues.append({'kind': kind, 'asset_id': asset['id'], 'file_name': asset['file_name']})
        local = [a for a in assets if a['storage_mode'] == 'file']
        for index, asset in enumerate(local, 1):
            value = str(asset.get('sha256') or '').lower()
            if re.fullmatch('[0-9a-f]{64}', value):
                digests[value].append(asset['id'])
            rel = str(asset.get('relative_path') or '').replace('\\', '/')
            if not rel:
                issue('unregistered_path', asset)
                continue
            path = (uploads/rel).resolve()
            if ntpath.isabs(rel) or not path.is_relative_to(uploads):
                issue('unsafe_path', asset)
                continue
            known.add(os.path.normcase(str(path)))
            try:
                if not path.is_file():
                    issue('missing_file', asset)
                elif asset.get('file_size') is not None and asset['file_size'] > 0 and path.stat().st_size != asset['file_size']:
                    issue('size_mismatch', asset)
                elif verify_hashes and value:
                    if not re.fullmatch('[0-9a-f]{64}', value):
                        issue('invalid_registered_hash', asset)
                    else:
                        h = hashlib.sha256()
                        with path.open('rb') as stream:
                            for block in iter(lambda: stream.read(1024*1024), b''):
                                h.update(block)
                        if h.hexdigest() != value:
                            issue('hash_mismatch', asset)
            except OSError:
                issue('unreadable_file', asset)
            if index % 20 == 0 or index == len(local):
                progress(10+int(index/max(1,len(local))*75), f'已核对{index}/{len(local)}条本地资料')
        progress(90, '查找未引用文件与重复候选')
        orphans, orphan_count, walk_errors = [], 0, []
        for directory, children, names in os.walk(uploads, followlinks=False, onerror=lambda e: walk_errors.append(type(e).__name__)):
            children[:] = [n for n in children if not (Path(directory)/n).is_symlink()]
            for name in names:
                path = Path(directory)/name
                if not path.is_symlink() and os.path.normcase(str(path.resolve())) not in known:
                    orphan_count += 1
                    if len(orphans) < 50:
                        orphans.append(path.relative_to(uploads).as_posix())
        groups = [{'sha256': h, 'asset_ids': ids[:50], 'asset_count': len(ids)} for h, ids in sorted(digests.items()) if len(ids) > 1]
        return {'checked_at': stamp(), 'asset_count': len(assets), 'local_asset_count': len(local),
                'hashes_verified': verify_hashes, 'database_checks': checks,
                'issue_counts': dict(issue_counts), 'issues': issues,
                'issues_truncated': sum(issue_counts.values()) > len(issues),
                'duplicate_group_count': len(groups), 'duplicate_groups': groups[:50],
                'duplicate_groups_truncated': len(groups) > 50,
                'orphan_count': orphan_count, 'orphan_candidates': orphans, 'orphan_list_truncated': orphan_count > len(orphans),
                'unreadable_directory_count': len(walk_errors),
                'scope': '时点巡检，上传或重命名期间可能出现暂时差异。重复按登记SHA256分组，不是视觉近似；未引用文件仅供核对，不自动删除。无本地路径可为已登记工程路径。'}
