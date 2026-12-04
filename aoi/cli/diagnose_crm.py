"""Local CRM diagnostics. Never prints tokens, app secrets, or customer records."""
from aoi.paths import PROJECT_ROOT
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from aoi.crm.service import configuration, explain_failure

PROBE = r'''
import contextlib,io,json,platform,importlib.util,sys
from importlib.util import find_spec
result={'platform':platform.system(),'python':sys.executable,'dependencies':{},'authorization':'not_checked','api':'not_checked'}
for name in ('mcp','requests','keyring'):
    result['dependencies'][name]=find_spec(name) is not None
try:
    with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
        sys.path.insert(0,sys.argv[3])
        spec=importlib.util.spec_from_file_location('crm_diagnostic_probe',sys.argv[1])
        module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
        server=vars(sys.modules[spec.name])
        result['script_version']=server.get('MCP_SCRIPT_VERSION','未标注')
        server['load_token']()
        result['authorization']='valid'
        if sys.argv[2]=='1':
            server['case_metadata']()
            result['api']='reachable'
except Exception as exc:
    result['failure']=str(exc)
print(json.dumps(result,ensure_ascii=False))
'''


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-api',action='store_true',help='检查销售易工单元数据API，不读取客户工单')
    args=parser.parse_args(argv)
    try:
        script,python,_=configuration()
    except ValueError as exc:
        print(str(exc));return 1
    print('网页Python：'+sys.executable)
    print('MCP Python：'+python)
    print('MCP脚本：'+script)
    try:
        result=subprocess.run([python,'-c',PROBE,script,'1' if args.check_api else '0',str(PROJECT_ROOT)],
                              capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=50,
                              env={**{k:v for k,v in os.environ.items() if not k.startswith('AOI_RAG_')},'PYTHONIOENCODING':'utf-8','PYTHONUTF8':'1'})
        data=json.loads(result.stdout.strip().splitlines()[-1])
    except (OSError,subprocess.TimeoutExpired) as exc:
        print(explain_failure(exc));return 1
    except (ValueError,IndexError):
        print('MCP Python无法完成诊断，请检查解释器及依赖；未输出子进程原始内容以避免泄露凭据。');return 1
    print('MCP脚本版本：'+str(data.get('script_version','未标注')))
    print('MCP运行平台：'+str(data['platform']))
    for name,present in data['dependencies'].items():
        print(name+'：'+('已安装' if present else '缺失，请用MCP Python安装 requirements/crm.txt'))
    if data.get('failure'):
        print(explain_failure(detail=data['failure']));return 1
    print('Windows授权：有效（未显示Token）')
    print('销售易API：'+('已连通（只检查字段元数据）' if data['api']=='reachable' else '未测试；可加 --check-api 验证连接'))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
