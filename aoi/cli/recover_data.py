"""Standalone recovery: inspect originals read-only, or prepare a new external copy."""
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
import sys
import re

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


def verify_prepared_data(database, data_root):
    """Inspect only the new copy. Existence/size checks do not imply file hashes."""
    report = inspect_database(database)
    if not report['可读取']:
        raise ValueError('复制后的数据库无法读取；原库和备份未改变')
    connection = sqlite3.connect(Path(database).resolve().as_uri()+'?mode=ro', uri=True)
    connection.row_factory = sqlite3.Row
    try:
        check = [r[0] for r in connection.execute('PRAGMA quick_check')]
        if check != ['ok']:
            raise ValueError('复制后的数据库完整性检查未通过；请保留输出目录继续排查')
        violations = list(connection.execute('PRAGMA foreign_key_check'))
        report['数据库快速检查'] = 'ok'
        report['外键异常数'] = len(violations)
        # Returning IDs only avoids disclosing names or business content in reports.
        uploads = (Path(data_root)/'uploads').resolve()
        checked, missing, mismatched, uncheckable = 0, [], [], []
        tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'assets' in tables:
            fields = {r[1] for r in connection.execute('PRAGMA table_info(assets)')}
            if {'id', 'relative_path', 'storage_mode'} <= fields:
                for row in connection.execute("SELECT * FROM assets WHERE storage_mode='file'"):
                    rel = str(row['relative_path'] or '').replace('\\', '/')
                    if not rel:
                        uncheckable.append(row['id'])
                        continue
                    path = (uploads/rel).resolve()
                    checked += 1
                    if not path.is_relative_to(uploads) or not path.is_file():
                        missing.append(row['id'])
                    elif 'file_size' in fields and row['file_size'] is not None and row['file_size'] > 0 and path.stat().st_size != row['file_size']:
                        mismatched.append(row['id'])
        report['上传资料核对'] = {'已核对本地路径数': checked, '缺失文件资源ID': missing,
                                '大小不一致资源ID': mismatched, '无本地相对路径资源ID': uncheckable,
                                '说明': '仅核对assets本地文件存在性与已登记大小；不等于文件内容或所有外部链接均已验证'}
        return report
    finally:
        connection.close()


def prepare_data(database, source_data, output_data, repo, expected_sha256, python=None):
    """Assemble an EXTERNAL, NEW directory. Never writes to originals or Git.

    The exported stash DB is combined with a preserved full data directory.
    Root DB journals from the old worktree must not be paired with this DB.
    Copying happens only in a newly reserved output; failed output is retained.
    """
    database = Path(database).resolve()
    source_data = Path(source_data).resolve()
    output_data = Path(output_data).resolve()
    repo = Path(repo).resolve()
    if not database.is_file() or not source_data.is_dir() or not (repo/'app.py').is_file():
        raise ValueError('数据库、备份目录或网站入口不存在；未创建恢复目录')
    if not re.fullmatch('[0-9a-fA-F]{64}', expected_sha256):
        raise ValueError('需要诊断报告中的64位主库SHA256')
    if digest(database) != expected_sha256.lower():
        raise ValueError('数据库指纹与报告不符，未复制或切换')
    for protected in (repo, source_data, database.parent):
        if output_data.is_relative_to(protected) or protected.is_relative_to(output_data):
            raise ValueError('恢复目录必须与工程、备份和导出库目录彼此独立')
    if output_data.exists():
        raise FileExistsError('恢复目录已存在，不会覆盖：'+str(output_data))
    # A launcher is generated for a local Windows user; reject batch expansion.
    python = str(python or sys.executable)
    for value in (str(output_data), str(repo), python):
        if any(c in value for c in ('%', '\r', '\n', '"')):
            raise ValueError('路径含有启动脚本不支持的字符；请选普通目录名')
    output_data.mkdir(parents=True, exist_ok=False)
    ready = output_data/'recovery-ready.json'
    root_db_files = {'aoi.db', 'aoi.db-wal', 'aoi.db-shm', 'aoi.db-journal'}
    def exclude(directory, names):
        return [name for name in names if name in root_db_files] if Path(directory).resolve() == source_data else []
    try:
        print('正在复制备份中的附件、配置及其他模块数据；原目录保持不变……', flush=True)
        shutil.copytree(source_data, output_data, ignore=exclude, dirs_exist_ok=True)
        # Never trust an earlier ready marker/launcher copied from another backup.
        ready.unlink(missing_ok=True)
        (output_data/'start-recovered.bat').unlink(missing_ok=True)
        shutil.copyfile(database, output_data/'aoi.db')
        if digest(output_data/'aoi.db') != expected_sha256.lower() or digest(database) != expected_sha256.lower():
            raise ValueError('复制期间数据库发生变化；请保持停服并保留原文件')
        report = verify_prepared_data(output_data/'aoi.db', output_data)
        report.update(来源主库=str(database), 附件备份目录=str(source_data),
                      说明='已创建独立恢复副本。尚未启动网站或验证登录；账号ID和密码哈希未修改。原库、备份及stash未修改。')
        # Reports have no passwords, account names or business text.
        (output_data/'recovery-verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        if report['外键异常数'] or report['上传资料核对']['缺失文件资源ID'] or report['上传资料核对']['大小不一致资源ID']:
            raise ValueError('副本已保存，但外键或上传文件核对有异常；先查看recovery-verification.json，未生成启动入口')
        script = ('@echo off\nsetlocal DisableDelayedExpansion\nchcp 65001 >nul\n'
                  'cd /d "'+str(repo)+'"\nif errorlevel 1 exit /b 1\n'
                  'if not exist "'+str(ready)+'" exit /b 1\n'
                  'set "AOI_DATA='+str(output_data)+'"\nset "DB_ENGINE=sqlite"\n'
                  'echo AOI_DATA="%AOI_DATA%"\n'
                  '"'+python+'" "'+str(repo/'app.py')+'" --no-browser\npause\n')
        # CRLF ASCII commands plus UTF-8 filesystem paths, consistent with existing launchers.
        (output_data/'start-recovered.bat').write_bytes(script.replace('\n','\r\n').encode('utf-8'))
        ready.write_text(json.dumps({'database_sha256_before_start': expected_sha256.lower(),
                                    'data_directory': str(output_data), 'website_validated': False}, indent=2)+'\n', encoding='utf-8')
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
        print('恢复副本已就绪，尚未启动网站。启动入口：'+str(output_data/'start-recovered.bat'), flush=True)
        return report
    except Exception:
        ready.unlink(missing_ok=True)
        (output_data/'start-recovered.bat').unlink(missing_ok=True)
        (output_data/'RECOVERY_INCOMPLETE.txt').write_text('复制或核对未完成。不要从此目录启动；原库与备份未改变。保留此目录继续排查。\n', encoding='utf-8')
        raise


def prepare_main(argv):
    parser = argparse.ArgumentParser(description='从已验证的stash主库及完整data备份，创建独立恢复目录')
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--source-data', type=Path, required=True)
    parser.add_argument('--output-data', type=Path, required=True)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--expected-sha256', required=True)
    args = parser.parse_args(argv)
    try:
        prepare_data(args.database, args.source_data, args.output_data, args.repo, args.expected_sha256)
    except (OSError, ValueError, sqlite3.Error) as exc:
        print('未切换网站数据：'+str(exc), file=sys.stderr)
        return 2
    return 0


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] == 'prepare':
        return prepare_main(arguments[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', action='append', default=[], help='待扫描目录或盘符，可以重复传入')
    parser.add_argument('--report', required=True, type=Path, help='新建诊断JSON；已有报告不覆盖')
    parser.add_argument('--repo', type=Path, help='只读检查工程Git跟踪及stash')
    parser.add_argument('--export-stashes', type=Path, help='将stash中的数据库导出到全新外部目录，绝不应用stash')
    args = parser.parse_args(arguments)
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
