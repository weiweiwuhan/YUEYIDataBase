"""Create or verify a portable, full SQLite AOI_DATA backup without importing app."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import zipfile
from aoi.paths import PROJECT_ROOT
from aoi.operations.backup import create_backup, verify_backup


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',type=Path,default=os.environ.get('AOI_DATA'),help='实际AOI_DATA；未配置环境变量时必须显式提供')
    parser.add_argument('--output',type=Path,help='全新ZIP文件，必须位于工程和运行数据之外')
    parser.add_argument('--server-stopped',action='store_true',help='确认已停止网站和其他写入进程；工具不能代替停服')
    parser.add_argument('--verify',type=Path,help='只读取已有ZIP，按清单核对CRC、大小及SHA256，不解压')
    args=parser.parse_args(argv)
    try:
        if args.verify:
            result=verify_backup(args.verify)
        else:
            if not args.data_dir or not args.output:
                parser.error('备份需要实际--data-dir（或AOI_DATA）及--output')
            if os.environ.get('DB_ENGINE','sqlite')=='mysql':
                raise ValueError('当前为MySQL模式；需独立备份MySQL服务，本工具不能声称包含MySQL业务库')
            result=create_backup(args.data_dir,args.output,PROJECT_ROOT,args.server_stopped,lambda m:print(m,flush=True))
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except (OSError,ValueError,KeyError,sqlite3.Error,zipfile.BadZipFile) as exc:
        print('备份未完成：'+str(exc));return 2


if __name__=='__main__':raise SystemExit(main())
