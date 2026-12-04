"""Standalone, read-only AOI database discovery. No application imports or restore."""
import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import shutil
import subprocess

TABLES = ('app_users', 'projects', 'products', 'assets', 'images', 'engineering_projects',
          'technical_agreements', 'after_sales', 'model_tests', 'technical_experiences',
          'presales_plans', 'audit_events')
BASELINE_COUNTS = {'projects': 4, 'products': 3, 'assets': 12, 'images': 6}
SKIP = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', 'anaconda3',
        'miniconda3', 'windows', 'program files', 'program files (x86)'}
DB_SUFFIXES = ('.db', '.sqlite', '.sqlite3', '.db.bak', '.db.old', '.db.backup')


def digest(path):
    hasher = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            hasher.update(block)
    return hasher.hexdigest()


def stamp(path):
    stat = path.stat()
    return (stat.st_size, stat.st_mtime_ns)


def inspect_database(path):
    """Copy DB plus WAL/SHM/journal before reading; never open the original in SQLite.

    Stop all writers first. If a file changes while copying, results are unverified.
    Do not use immutable=1: that ignores WAL and can hide the newest records.
    """
    path = Path(path).resolve()
    result = {'路径': str(path), '可读取': False}
    try:
        with path.open('rb') as stream:
            if stream.read(16) != b'SQLite format 3\x00':
                return {**result, '说明': '不是可直接读取的SQLite文件；未尝试修复'}
        family = [p for p in (path, *(Path(str(path)+s) for s in ('-wal', '-shm', '-journal'))) if p.is_file()]
        before = {str(p): stamp(p) for p in family}
        result.update(字节数=before[str(path)][0],
                      文件修改时间=datetime.fromtimestamp(path.stat().st_mtime, timezone(timedelta(hours=8))).isoformat(),
                      伴随文件=[{'文件': p.name, '字节数': p.stat().st_size} for p in family[1:]])
        with tempfile.TemporaryDirectory(prefix='aoi-recovery-read-') as temporary:
            copied = Path(temporary) / 'candidate.db'
            for source in family:
                suffix = str(source)[len(str(path)):]
                shutil.copyfile(source, Path(str(copied)+suffix))
            after = {str(p): stamp(p) for p in family}
            # Detect a new journal/WAL appearing during the copy as well.
            same = before == after and all(Path(str(path)+s).is_file() == (str(path)+s in before)
                                           for s in ('-wal', '-shm', '-journal'))
            result['复制期间文件稳定'] = same
            result['主库SHA256'] = digest(copied)
            connection = sqlite3.connect(copied.as_uri()+'?mode=ro', uri=True, timeout=2)
            try:
                connection.execute('PRAGMA query_only=ON')
                tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                counts = {}
                dates = {}
                for table in TABLES:
                    if table not in tables:
                        counts[table] = None
                        continue
                    counts[table] = connection.execute('SELECT COUNT(*) FROM "'+table+'"').fetchone()[0]
                    columns = {r[1] for r in connection.execute('PRAGMA table_info("'+table+'")')}
                    dates[table] = {}
                    for field in ('created_at', 'updated_at'):
                        if field in columns:
                            dates[table][field] = connection.execute('SELECT MAX("'+field+'") FROM "'+table+'"').fetchone()[0]
                result.update(可读取=True, 记录数量=counts, 最晚记录时间=dates,
                              与11月4日仓库旧库主要表数量一致=all(counts.get(t) == n for t, n in BASELINE_COUNTS.items()))
            finally:
                connection.close()
    except (OSError, sqlite3.Error) as exc:
        result.update(错误类型=type(exc).__name__, 说明='未修改原文件；请保留整套数据库及伴随文件进一步检查')
    return result


def discover(roots, on_progress=None):
    """Find candidates without following directory links; backups are listed only."""
    seen = set()
    databases, archives, errors = [], [], []
    directories = 0
    for root in roots:
        root = Path(root).expanduser().absolute()
        if not root.is_dir():
            errors.append({'路径': str(root), '说明': '目录不存在或无法读取'})
            continue
        def failed(exc):
            errors.append({'路径': str(exc.filename), '说明': type(exc).__name__})
        for directory, children, names in os.walk(root, followlinks=False, onerror=failed):
            key = os.path.normcase(os.path.abspath(directory))
            if key in seen:
                children[:] = []
                continue
            seen.add(key)
            children[:] = [n for n in children if n.lower() not in SKIP and not (Path(directory)/n).is_symlink()]
            directories += 1
            if on_progress and directories % 250 == 0:
                on_progress('已检查目录：'+str(directories))
            for name in names:
                p = Path(directory)/name
                if p.is_symlink():
                    continue
                lower = name.lower()
                if lower.endswith(DB_SUFFIXES) or lower.startswith('aoi.db.'):
                    databases.append(p)
                elif lower.endswith(('.zip', '.7z', '.rar', '.sql', '.sql.gz')) and any(k in lower for k in ('backup', '备份', 'aoi', 'data', '数据库')):
                    archives.append(str(p))
    return databases, archives, errors


def inspect_stashes(repo, export_dir=None):
    """Read Git stash commits without applying, popping, dropping or restoring them.

    Export raw blobs with binary streams, avoiding Windows text redirection.
    Only new external directories may receive exports. Originals stay untouched.
    """
    repo = Path(repo).resolve()
    def git(*arguments):
        return subprocess.check_output(['git', '-C', str(repo), *arguments], stderr=subprocess.PIPE)
    tracked = bool(git('ls-files', '--', 'data/aoi.db').strip())
    commits = git('stash', 'list', '--format=%H').decode('ascii').splitlines()
    result = {'仓库': str(repo), '业务数据库仍被Git跟踪': tracked, 'stash数量': len(commits), 'stash数据库': []}
    if export_dir is not None:
        export_dir = Path(export_dir).resolve()
        if export_dir.is_relative_to(repo):
            raise ValueError('stash导出目录必须在工程目录之外')
        export_dir.mkdir(parents=True, exist_ok=False)
    for index, commit in enumerate(commits):
        spec = commit+':data/aoi.db'
        try:
            git('cat-file', '-e', spec)
        except subprocess.CalledProcessError:
            continue
        row = {'stash序号': index, '提交标识': commit, '包含业务数据库': True}
        if export_dir is not None:
            destination = export_dir / (str(index).zfill(2)+'_'+commit[:12])
            destination.mkdir()
            output = destination/'aoi.db'
            with output.open('xb') as stream:
                subprocess.run(['git', '-C', str(repo), 'show', spec], stdout=stream,
                               stderr=subprocess.PIPE, check=True)
            row['导出检查'] = inspect_database(output)
        result['stash数据库'].append(row)
    result['说明'] = '只提取数据库主文件，未应用stash。WAL通常未进入默认stash；必须保留当前data及其伴随文件，导出结果不保证包含所有最近写入。'
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', action='append', default=[], help='待扫描目录或盘符，可以重复传入')
    parser.add_argument('--report', required=True, type=Path, help='新建诊断JSON；已有报告不覆盖')
    parser.add_argument('--repo', type=Path, help='只读检查工程Git跟踪及stash')
    parser.add_argument('--export-stashes', type=Path, help='将stash中的数据库导出到全新外部目录，绝不应用stash')
    args = parser.parse_args(argv)
    if not args.root and not args.repo:
        parser.error('至少指定--root或--repo')
    if args.export_stashes and not args.repo:
        parser.error('--export-stashes需要--repo')
    # Reserve only the report. No application initialization, database creation or migration.
    with args.report.open('x', encoding='utf-8') as output:
        print('只读检查；请确保网站及数据库写入进程已停止。不会自动恢复或合并。', flush=True)
        git_report = inspect_stashes(args.repo, args.export_stashes) if args.repo else None
        if git_report:
            print(json.dumps(git_report, ensure_ascii=False, indent=2), flush=True)
        candidates, archives, errors = discover(args.root, lambda s: print(s, flush=True))
        records = []
        for index, path in enumerate(candidates, 1):
            print(f'检查候选 {index}/{len(candidates)}：{path}', flush=True)
            row = inspect_database(path)
            # Internal RAG/cache SQLite files are excluded unless unreadable or explicitly AOI-named.
            if not row['可读取'] or any(row['记录数量'].get(t) is not None for t in ('projects', 'products', 'app_users')):
                records.append(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)
        report = {'检查时间': datetime.now(timezone(timedelta(hours=8))).isoformat(),
                  '当前环境': {'AOI_DATA': os.environ.get('AOI_DATA'), 'DB_ENGINE': os.environ.get('DB_ENGINE', 'sqlite')},
                  'Git检查': git_report, '数据库候选': records, '可能的备份文件': archives, '无法扫描目录': errors,
                  '说明': '仅路径、数量、文件指纹和时间；不含账号名称、密码、客户或业务正文。扫描不含MySQL、历史版本和已删除文件；未自动恢复。'}
        json.dump(report, output, ensure_ascii=False, indent=2)
    print('诊断报告：'+str(args.report.resolve()), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
