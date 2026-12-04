"""Read service cases from Xiaoshouyi P05 over local MCP stdio."""
import argparse
import getpass
import json
import math
import os
import re
import secrets
import sys
from pathlib import Path
from aoi.paths import PROJECT_ROOT
import time
import threading
import webbrowser
from collections import Counter
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import parse_qs, quote, quote_plus, urlencode, urlsplit

import requests
from mcp.server.fastmcp import FastMCP, Context
from mcp.types import ToolAnnotations

MCP_SCRIPT_VERSION = "1.23.2"
CALLBACK_HOST = "127.0.0.1"
CALLBACK_PORT = 8765
CALLBACK_PATH = "/oauth/callback"
REDIRECT_URI = f"http://{CALLBACK_HOST}:{CALLBACK_PORT}{CALLBACK_PATH}"
AUTHORIZE_URL = "https://login.xiaoshouyi.com/auc/oauth2/auth"
TOKEN_URL = "https://login.xiaoshouyi.com/auc/oauth2/token"
API_BASE = "https://api-p05.xiaoshouyi.com"
TZ = timezone(timedelta(hours=8))
AFTERSALES_TYPE_IDS = ()
CREDENTIAL_SERVICE = "Xiaoshouyi-P05-readonly-MCP"
CREDENTIAL_ENTRY = "access-token"
CLIENT_CREDENTIAL_ENTRY = "oauth-client"
REQUEST_TIMEOUT = 20
CASE_FIELDS = ("id", "caseNo", "name", "caseAccountId", "caseStatus", "entityType", "createdAt")
SUMMARY_FIELDS = CASE_FIELDS + ("customItem22__c", "caseDescription")

mcp = FastMCP("xiaoshouyi-crm")
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False)
CUSTOMER_NAME_CONTEXT=threading.local()


def credential_store():
    if os.name != "nt":
        raise RuntimeError("此版本使用 Windows 凭据管理器，请在 Windows 下启动。")
    from keyring.backends.Windows import WinVaultKeyring

    return WinVaultKeyring()


def authorize(client_id):
    state = secrets.token_urlsafe(32)
    result = {}

    class OAuthCallback(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            url = urlsplit(self.path)
            params = parse_qs(url.query)
            if url.path != CALLBACK_PATH:
                self.send_error(404)
                return
            if params.get("state") != [state]:
                self.send_error(400, "Invalid OAuth state")
                return
            codes = params.get("code", [])
            if len(codes) != 1:
                result["error"] = True
                self.send_error(400, "No authorization code returned")
                return
            result["code"] = codes[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write("已收到销售易授权码。请返回 Python 终端查看换取 Token 的结果；本页面不代表授权已完成。".encode("utf-8"))

    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": REDIRECT_URI,
        "scope": "all",
        "oauthType": "standard",
        "state": state,
    }
    url = f"{AUTHORIZE_URL}?{urlencode(params)}"
    try:
        server = HTTPServer((CALLBACK_HOST, CALLBACK_PORT), OAuthCallback)
    except OSError:
        raise SystemExit(f"无法监听本地端口 {CALLBACK_PORT}，请检查端口是否被占用。")

    with server:
        server.timeout = 1
        print("正在打开销售易授权页面……")
        if not webbrowser.open(url):
            print("请在本机浏览器打开授权地址：")
            print(url)
        deadline = time.monotonic() + 180
        while not result and time.monotonic() < deadline:
            server.handle_request()

    if not result.get("code"):
        raise SystemExit("未收到有效授权码，请核对浏览器提示和回调地址。")
    print("已收到授权码，正在换取 Token……")
    return result["code"]



def saved_client(store):
    entry = store.get_password(CREDENTIAL_SERVICE, CLIENT_CREDENTIAL_ENTRY)
    if not entry:
        return None
    try:
        data = json.loads(entry)
        client_id, client_secret = data['client_id'], data['client_secret']
        if not isinstance(client_id, str) or not client_id.strip() or not isinstance(client_secret, str) or not client_secret.strip():
            raise ValueError()
    except (ValueError, KeyError, TypeError):
        raise RuntimeError('已保存的应用凭据无效，请用 --login --replace-client 重新输入。') from None
    return client_id, client_secret




def oauth_layers(payload):
    """Inspect only bounded, known OAuth envelopes; never interpret a raw string as a token."""
    if not isinstance(payload, dict):
        return []
    pending = [('', payload, [])]
    layers = []
    while pending:
        path, node, parents = pending.pop(0)
        layers.append((path, node, parents))
        if len(parents) >= 3:
            continue
        for key in ('result', 'data'):
            child = node.get(key)
            if isinstance(child, str) and len(child) <= 128000:
                try:
                    child = json.loads(child)
                except (ValueError, RecursionError):
                    continue
            if isinstance(child, dict):
                pending.append((path + key + '.', child, parents + [node]))
    return layers


def oauth_shape(payload, hidden=()):
    """Bounded field/type diagnostics. No scalar values or raw response text."""
    remaining = [80]
    def walk(value, depth=0):
        remaining[0] -= 1
        if remaining[0] < 0 or depth > 5:
            return {'type': 'truncated'}
        if isinstance(value, dict):
            fields = {}
            for key, child in list(value.items())[:20]:
                label = key if isinstance(key, str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,47}', key) else '[field]'
                if any(isinstance(secret, str) and secret and secret in label for secret in hidden):
                    label = '[hidden-field]'
                fields[label] = walk(child, depth + 1)
            return {'type': 'object', 'fields': fields}
        if isinstance(value, list):
            return {'type': 'array', 'items': [walk(child, depth + 1) for child in value[:2]]}
        if isinstance(value, str):
            result = {'type': 'string'}
            if len(value) <= 128000:
                try:
                    decoded = json.loads(value)
                except (ValueError, RecursionError):
                    decoded = None
                if isinstance(decoded, (dict, list)):
                    result['json'] = walk(decoded, depth + 1)
            return result
        return {'type': 'null' if value is None else 'boolean' if isinstance(value, bool) else 'number' if isinstance(value, (int,float)) else 'other'}
    return json.dumps(walk(payload), ensure_ascii=False, separators=(',', ':'))


def installation_info():
    return f'CRM MCP {MCP_SCRIPT_VERSION}\n入口：{PROJECT_ROOT / "crm_service_mcp.py"}\n实现：{Path(__file__).resolve()}\nPython：{sys.executable}'

def oauth_error(response, payload, hidden=()):
    """Only selected error fields are reported; never dump the OAuth payload."""
    secrets_to_hide = list(hidden)
    layers = oauth_layers(payload)
    for _, node, _ in layers:
        secrets_to_hide += [node.get(k) for k in ('access_token', 'refresh_token', 'client_secret', 'client_id', 'accessToken', 'refreshToken', 'clientSecret', 'clientId', 'token')]
    def redact(value):
        text = str(value)
        for secret in secrets_to_hide:
            if isinstance(secret, str) and secret:
                for variant in sorted({secret, quote(secret, safe=''), quote_plus(secret)}, key=len, reverse=True):
                    text = text.replace(variant, '[已隐藏]')
        text = re.sub(r'(?i)((?:access_token|refresh_token|client_secret|authorization|code)\s*[=:]\s*)[^\s,;&]+', r'\1[已隐藏]', text)
        return ''.join(c if c >= ' ' else ' ' for c in text)[:240]
    parts = [f'换 Token 失败，HTTP {response.status_code}。']
    if not isinstance(payload, dict):
        return ''.join(parts) + '响应不是JSON对象，未显示响应正文。请检查销售易接口或网络代理。'
    fields = ('error', 'error_description', 'errorCode', 'errcode', 'code', 'msg', 'message', 'error_code', 'error_msg', 'error_message', 'errorMessage', 'errorMsg')
    diagnostics = []
    known = []
    details = []
    for prefix, node, _ in layers:
        for key in fields:
            value = node.get(key)
            if isinstance(value, (str, int)) and not isinstance(value, bool):
                diagnostics.append(prefix + key + ': ' + redact(value))
                details.append(str(value).lower())
        known.extend(prefix + key for key in ('access_token','expires_in','token_type','instance_uri','data','result',*fields) if key in node)
    if diagnostics:
        parts.append('业务响应：' + '；'.join(diagnostics[:16]) + '。')
    else:
        parts.append('响应未提供唯一有效的access_token。')
    parts.append('已识别字段：' + (', '.join(known[:40]) or '无') + '。')
    parts.append('响应结构（仅字段与类型）：' + oauth_shape(payload, secrets_to_hide) + '。')
    details = ' '.join(details)
    if any(x in details for x in ('invalid_client','bad client','client authentication','client secret')):
        parts.append('请核对同一开放平台应用的Client ID和Secret；更换已保存凭据使用 --login --replace-client。')
    elif 'redirect' in details:
        parts.append('请核对开放平台登记的回调地址与本机REDIRECT_URI一致。')
    elif any(x in details for x in ('invalid_grant','authorization code','expired code')):
        parts.append('授权码可能无效、过期或已使用，请重新执行登录获取新授权码，不要复用旧码。')
    return ''.join(parts)


def exchange_token(session, client_id, client_secret, code):
    response = session.post(
        TOKEN_URL,
        data={'grant_type': 'authorization_code', 'client_id': client_id,
              'client_secret': client_secret, 'redirect_uri': REDIRECT_URI, 'code': code},
        timeout=REQUEST_TIMEOUT, allow_redirects=False,
    )
    try:
        payload = response.json()
    except ValueError:
        payload = None
    layers = oauth_layers(payload)
    candidates = [(node, parents) for _, node, parents in layers
                  if isinstance(node.get('access_token'), str) and node['access_token'].strip()]
    # A wrapper may carry the business error even when a child contains a token.
    failed = any(node.get('error') not in (None, '', False) or node.get('success') is False
                 for _, node, _ in layers)
    if not response.ok or failed or len(candidates) != 1:
        raise RuntimeError(oauth_error(response, payload, (client_id, client_secret, code)))
    node, parents = candidates[0]
    expiry_node = next((item for item in [node, *reversed(parents)] if 'expires_in' in item), {})
    try:
        lifetime = float(expiry_node['expires_in'])
    except (KeyError, TypeError, ValueError):
        raise RuntimeError('Token响应缺少有效expires_in；未保存Token，请核对销售易返回的过期时间字段。') from None
    if isinstance(expiry_node['expires_in'], bool) or not math.isfinite(lifetime) or lifetime <= 0:
        raise RuntimeError('Token过期时间无效；未保存Token。')
    return node['access_token'], lifetime


def login(save_client=False, replace_client=False, show_secret=False):
    store = credential_store()
    previous = None if replace_client else saved_client(store)
    if previous:
        client_id, client_secret = previous
        print('正在使用Windows凭据管理器中已保存的应用凭据；更换应用请用 --login --replace-client。')
    else:
        client_id = input("Client ID: ").strip()
        if show_secret:
            client_secret = input("Client Secret（本机终端输入可见）: ").strip()
        else:
            client_secret = getpass.getpass("Client Secret（输入时不显示）: ").strip()
    if not client_id or not client_secret:
        raise RuntimeError("Client ID 和 Client Secret 都需要填写。")
    code = authorize(client_id)
    # Match the verified standalone scripts: form-encoded OAuth exchange through
    # a requests.Session, with identical redirect URI and no redirects/retries.
    with requests.Session() as session:
        token, lifetime = exchange_token(session, client_id, client_secret, code)

    store.set_password(CREDENTIAL_SERVICE, CREDENTIAL_ENTRY, json.dumps({
        "token": token,
        "expires_at": time.time() + lifetime,
    }))
    if save_client or replace_client:
        try:
            store.set_password(CREDENTIAL_SERVICE, CLIENT_CREDENTIAL_ENTRY, json.dumps({
                'client_id': client_id, 'client_secret': client_secret,
            }))
        except Exception:
            raise RuntimeError('CRM已授权，但应用凭据未保存成功；请检查Windows凭据管理器后重试 --login --save-client。') from None
        print('应用凭据已保存到Windows凭据管理器，下次 --login 无需重复输入。')
    elif not previous:
        print('本次未保存应用凭据；如需下次免输入，请使用 --login --save-client。')
    print("CRM 授权成功，可以开始调用 MCP 工具。")


def load_token():
    entry = credential_store().get_password(CREDENTIAL_SERVICE, CREDENTIAL_ENTRY)
    if not entry:
        raise RuntimeError("CRM 尚未授权。请在本机运行 crm_service_mcp.py --login。")
    try:
        token_info = json.loads(entry)
        token = token_info["token"]
        expiry = float(token_info["expires_at"])
    except (KeyError, TypeError, ValueError):
        raise RuntimeError("本机 CRM 授权记录无效，请重新运行 --login。") from None
    if not isinstance(token, str) or not token or not math.isfinite(expiry) or time.time() >= expiry:
        raise RuntimeError("本机 CRM Token 已过期或无效，请重新运行 --login。")
    return token


def read_json(response, operation):
    try:
        payload = response.json()
    except ValueError:
        raise RuntimeError(f"{operation}返回非 JSON 响应，HTTP {response.status_code}。") from None
    if not isinstance(payload, dict):
        raise RuntimeError(f"{operation}返回的数据结构异常。")
    return payload


def crm_get(path, params=None):
    token = load_token()
    try:
        response = requests.get(
            API_BASE + path,
            params=params,
            headers={"Authorization": f"Bearer {token}"},
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"CRM 网络请求失败：{type(exc).__name__}。") from None
    if response.status_code == 401:
        raise RuntimeError("CRM 返回 HTTP 401，请在本机重新运行 --login。")
    payload = read_json(response, "CRM 查询")
    if not response.ok or str(payload.get("code")) != "200":
        code = str(payload.get("code", ""))
        safe_code = code if re.fullmatch(r"[0-9]{1,12}", code) else "未知"
        raise RuntimeError(f"CRM 查询失败，HTTP {response.status_code}，业务码 {safe_code}。")
    return payload


def numeric_id(value):
    if isinstance(value, dict):
        value = value.get("id")
    if type(value) in (int, str) and re.fullmatch(r"[0-9]{1,40}", str(value)):
        return str(value).lstrip("0") or "0"
    return None


def query(object_name, fields, conditions=(), limit=100):
    where = f" where {' and '.join(conditions)}" if conditions else ""
    statement = f"select {','.join(fields)} from {object_name}{where} order by id desc limit 0,{limit}"
    result = crm_get("/rest/data/v2/query", {"q": statement}).get("result")
    rows = result.get("records") if isinstance(result, dict) else None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise RuntimeError("CRM 查询响应中没有有效的 records 列表。")
    return rows


def option_names(value):
    """Read only explicit numeric option IDs and their supplied labels."""
    if isinstance(value, dict) and any(numeric_id(value.get(k)) is not None for k in ('id','value','entityTypeId')):
        entries = [value]
    elif isinstance(value, dict):
        entries = [({'id': key, 'name': label} if isinstance(label, str) else dict(label, id=label.get('id', key)))
                   for key, label in value.items() if isinstance(label, (str, dict))]
    else:
        entries = value if isinstance(value, list) else []
    result = {}
    for item in entries:
        if not isinstance(item, dict):
            continue
        key = next((numeric_id(item.get(k)) for k in ('id','value','entityTypeId','code') if numeric_id(item.get(k)) is not None), None)
        label = next((item.get(k) for k in ('label','name','displayName','text') if isinstance(item.get(k), str) and item[k].strip()), None)
        if key and label:
            result[key] = label.strip()
    return result


def case_metadata():
    payload = crm_get("/rest/data/v2.0/xobjects/serviceCase/description")
    containers = [payload]
    for _ in range(2):
        for container in list(containers):
            for key in ('data', 'result', 'schema', 'description'):
                child = container.get(key)
                if isinstance(child, dict) and not any(child is known for known in containers):
                    containers.append(child)
    schemas = [item for item in containers if isinstance(item.get('fields'), list)]
    if not schemas:
        raise RuntimeError("没有读到服务工单的字段定义。")
    types, statuses = {}, {}
    for container in containers:
        for key, value in container.items():
            if key.replace('_','').casefold() in ('entitytypes','businesstypes','recordtypes'):
                types.update(option_names(value))
    for schema in schemas:
        for field in schema['fields']:
            if not isinstance(field, dict):
                continue
            field_key = next((field.get(k) for k in ('propertyname','apiKey','apikey','apiName','name') if isinstance(field.get(k),str)), '')
            if field_key not in ('caseStatus','entityType'):
                continue
            target = types if field_key == 'entityType' else statuses
            for key, value in field.items():
                if key.replace('_','').casefold() in ('selectitem','selectitems','options','picklistvalues','enumvalues'):
                    target.update(option_names(value))
    if not types:
        # Some tenants omit enum metadata but return reference names in records.
        # This is a bounded discovery sample, never a full count or title-based guess.
        rows = query('serviceCase', ('id','entityType'), limit=50)
        for row in rows:
            value = row.get('entityType')
            key = numeric_id(value) or (numeric_id(value.get('value')) if isinstance(value, dict) else None)
            if not key:
                continue
            label = None
            if isinstance(value, dict):
                label = next((value.get(k) for k in ('name','label','displayName') if isinstance(value.get(k),str) and value[k].strip()), None)
            if label:
                types[key] = label.strip()
            else:
                types.setdefault(key, '未命名类型（ID:' + key + '）')
    return types, statuses


@mcp.tool(annotations=READ_ONLY)
def list_case_types(include_samples: bool = False) -> dict[str, Any]:
    """读取业务类型；可附少量工单供管理员核对，不根据样本主题推断类型。"""
    types, statuses = case_metadata()
    options = []
    deadline = time.monotonic() + 20
    for key, label in sorted(types.items(), key=lambda item:int(item[0])):
        item = {'id':key, 'name':label, '接口提供名称':not label.startswith('未命名类型（ID:')}
        if include_samples and len(options) < 10 and time.monotonic() < deadline:
            try:
                rows = query('serviceCase', CASE_FIELDS, [f'entityType = {key}'], limit=3)
                item['工单样本'] = [row_summary(row, types, statuses) for row in rows]
            except RuntimeError:
                item['样本说明'] = '样本暂未读取成功，请在CRM核对该类型ID。'
        options.append(item)
    return {'业务类型':options,
            '范围说明':'类型名称缺失时，候选来自最近50条工单；样本最多每类3条、前10类，可能不包含所有历史类型。样本不是统计依据，请管理员在CRM确认后配置售后类型。'}


def month_filters(month):
    if not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", month):
        raise ValueError("月份请用 YYYY-MM，例如 2026-11。")
    year, number = map(int, month.split("-"))
    start = datetime(year, number, 1, tzinfo=TZ)
    stop = datetime(year + (number == 12), number % 12 + 1, 1, tzinfo=TZ)
    return [f"createdAt >= {int(start.timestamp() * 1000)}",
            f"createdAt < {int(stop.timestamp() * 1000)}"]


def type_scope(case_type, type_names):
    conditions = []
    case_type = case_type.strip()
    if case_type.startswith('ID:'):
        key = numeric_id(case_type[3:])
        if not key or key == '0':
            raise ValueError('业务类型ID须为正整数')
        return conditions + [f'entityType in ({key})'], [type_names.get(key, '管理员指定类型ID ' + key)]
    if case_type == "全部服务工单":
        return conditions, ["全部服务工单"]
    if case_type == "售后" and AFTERSALES_TYPE_IDS:
        selected = {key: type_names[key] if type_names.get(key) and not type_names[key].startswith('未命名类型（ID:')
                    else f'售后（管理员配置类型ID {key}）' for key in AFTERSALES_TYPE_IDS}
    elif case_type == "售后":
        selected = {key: label for key, label in type_names.items() if "售后" in label}
    else:
        selected = {key: label for key, label in type_names.items() if case_type == label}
    if not selected:
        return None, sorted(set(type_names.values()))
    conditions.append(f"entityType in ({','.join(selected)})")
    return conditions, sorted(set(selected.values()))



def month_scope(month, case_type, type_names):
    dates = month_filters(month)
    conditions, labels = type_scope(case_type, type_names)
    return (dates + conditions if conditions is not None else None), labels


def resolve_customer(customer_name):
    name = customer_name.strip()
    if not 1 <= len(name) <= 100 or not all(c.isalnum() or c in " .-·()（）&" for c in name):
        raise ValueError("请输入客户名称或名称开头，使用文字、数字和常见名称分隔符。")
    from aoi.crm.accounts import schema,text
    from aoi.crm.dates import field_value
    key,_=schema(sys.modules[__name__])
    fields = ("id", key)
    rows = query("account", fields, [f"{key} = '{name}'"], limit=10)
    if len(rows) == 1:
        account_id = numeric_id(rows[0].get("id"))
        if not account_id:
            raise RuntimeError("客户记录没有返回有效的内部 ID。")
        return account_id, text(field_value(rows[0],key)) or name, []
    if not rows:
        rows = query("account", fields, [f"{key} like '{name}%'"], limit=10)
    choices = [
        {"客户名称": text(field_value(row,key)), "客户ID": numeric_id(field_value(row,'id'))}
        for row in rows
    ]
    return None, name, choices


def enum_label(value, mapping):
    key = numeric_id(value)
    if isinstance(value, dict):
        return mapping.get(key) or str(value.get("name") or value.get("label") or key or "未填写")
    if value is None or value == "":
        return "未填写"
    return mapping.get(key, str(value))


def case_date(value):
    if value is None:return None
    from aoi.crm.dates import date_iso
    try:return date_iso(value)
    except ValueError:return str(value)



def customer_names(ids, known=None,progress=None):
    """Resolve distinct, validated customer IDs without guessing names."""
    ids=[key for value in ids if (key:=numeric_id(value)) and key!='0']
    CUSTOMER_NAME_CONTEXT.status={'模式':'缓存或引用已有名称','请求客户数':len(set(ids))}
    directory=os.environ.get('AOI_CRM_CACHE_DIR')
    lookup=lambda values,existing:lookup_customer_names(values,existing,progress=progress)
    if directory:
        from aoi.crm.customer_cache import resolve
        names=resolve(directory,load_token(),ids,known,lookup)
    else:names=lookup_customer_names(ids,known,progress=progress)
    CUSTOMER_NAME_CONTEXT.status.update(已解析客户数=sum(key in names for key in set(ids)),未解析客户数=sum(key not in names for key in set(ids)))
    return names


def customer_name_status():
    return dict(getattr(CUSTOMER_NAME_CONTEXT,'status',{}))


def lookup_customer_names(ids,known=None,progress=None):
    """Batch account API reads; a missing/inaccessible name stays unresolved."""
    from aoi.crm.accounts import lookup
    names,status=lookup(sys.modules[__name__],ids,known,progress=progress)
    CUSTOMER_NAME_CONTEXT.status={**getattr(CUSTOMER_NAME_CONTEXT,'status',{}),'模式':'读取客户API',**status}
    return names

def row_summary(row, type_names, statuses, names=None):
    return {
        "工单编号": row.get("caseNo"),
        "主题": row.get("name"),
        "客户ID": numeric_id(row.get("caseAccountId")),
        "客户名称": (names or {}).get(numeric_id(row.get('caseAccountId'))) or
                    (row.get('caseAccountId', {}).get('name') if isinstance(row.get('caseAccountId'), dict) else None),
        "业务类型": enum_label(row.get("entityType"), type_names),
        "状态": enum_label(row.get("caseStatus"), statuses),
        "创建时间": case_date(row.get("createdAt")),
    }


def page_conditions(conditions, before_id):
    if before_id is None:
        return conditions
    key = numeric_id(before_id)
    if key is None or key == "0":
        raise ValueError("分页参数须使用上次响应里的下一页游标。")
    return [*conditions, f"id < {key}"]


def case_page(conditions, before_id, page_size, type_names, statuses, known_customers=None):
    if type(page_size) is not int or not 1 <= page_size <= 50:
        raise ValueError("每页条数必须为 1 到 50。")
    rows = query("serviceCase", CASE_FIELDS, page_conditions(conditions, before_id), page_size + 1)
    page = rows[:page_size]
    cursor = next_cursor(page, before_id) if len(rows) > page_size else None
    names = customer_names([row.get('caseAccountId') for row in page],known_customers)
    return {
        "本页条数": len(page),
        "还有下一页": cursor is not None,
        "下一页游标": cursor,
        "工单": [row_summary(row, type_names, statuses, names) for row in page],
    }


def next_cursor(rows, previous):
    cursor = numeric_id(rows[-1].get("id"))
    if cursor is None or cursor == "0" or (previous is not None and int(cursor) >= int(previous)):
        raise RuntimeError("CRM 返回的分页 ID 异常，已停止翻页。")
    return cursor


@mcp.tool(annotations=READ_ONLY)
def list_customer_cases(
    customer_name: str, month: str | None = None, page_size: int = 20, before_id: str | None = None, case_type: str = "全部服务工单"
) -> dict[str, Any]:
    """按客户名称查询服务工单。可按创建月份筛选；不填月份时查全部历史。继续翻页须传上一页游标。"""
    account_id, name, choices = resolve_customer(customer_name)
    if not account_id:
        return {"需要确认客户": True, "候选客户": choices,
                "说明": "请使用 CRM 客户全称；若候选重名，请在 CRM 核对客户主档。"}
    types, statuses = case_metadata()
    type_conditions, labels = type_scope(case_type, types)
    if type_conditions is None:
        return {"需要确认业务类型":True,"可选业务类型":labels,"说明":"请确认售后类型后再查询该客户的售后工单。"}
    conditions = [f"caseAccountId = {account_id}", *type_conditions]
    if month is not None:
        conditions.extend(month_filters(month))
    result = case_page(conditions, before_id, page_size, types, statuses, {account_id:name})
    return {"客户名称": name, "月份": month, "业务类型口径":labels, **result}


@mcp.tool(annotations=READ_ONLY)
def list_monthly_cases(
    month: str, case_type: str = "售后", page_size: int = 20, before_id: str | None = None
) -> dict[str, Any]:
    """按创建月份查询售后工单。case_type 可指定 CRM 的业务类型全称，或明确传入“全部服务工单”。"""
    types, statuses = case_metadata()
    conditions, labels = month_scope(month, case_type, types)
    if conditions is None:
        return {"需要确认业务类型": True, "可选业务类型": labels,
                "说明": "未找到符合口径的业务类型。请确认 CRM 里的业务类型全称；可在网页点击读取业务类型，选择在CRM中确认的类型ID；也可用 --aftersales-type-ids 配置管理员确认的ID。"}
    result = case_page(conditions, before_id, page_size, types, statuses)
    return {"月份": month, "业务类型口径": labels, **result}


@mcp.tool(annotations=READ_ONLY)
def list_recent_cases(case_type: str = "全部服务工单", page_size: int = 20, before_id: str | None = None) -> dict[str, Any]:
    """不限定月份查询工单，按内部ID降序分页。只代表返回的记录，不是全历史汇总。"""
    types, statuses = case_metadata()
    conditions, labels = type_scope(case_type, types)
    if conditions is None:
        return {"需要确认业务类型": True, "可选业务类型": labels,
                "说明": "请选择CRM业务类型全称或管理员已确认的ID。"}
    result = case_page(conditions, before_id, page_size, types, statuses)
    return {"业务类型口径": labels, "日期口径": "不限定创建时间，按内部ID降序分页", "样本说明": "仅针对本次返回记录，不是全历史统计", **result}


@mcp.tool(annotations=READ_ONLY)
def summarize_monthly_cases(month: str, case_type: str = "售后") -> dict[str, Any]:
    """分页汇总一个月的工单，返回总量、状态、业务类型、高频主题及最多 8 条样本。仅在完整扫描时视为月度全量统计。"""
    types, statuses = case_metadata()
    conditions, labels = month_scope(month, case_type, types)
    if conditions is None:
        return {"需要确认业务类型": True, "可选业务类型": labels,
                "说明": "未找到符合口径的业务类型。请确认 CRM 里的业务类型全称；可在网页点击读取业务类型，选择在CRM中确认的类型ID；也可用 --aftersales-type-ids 配置管理员确认的ID。"}

    counts_by_type, counts_by_status, counts_by_title = Counter(), Counter(), Counter()
    counts_by_customer = Counter()
    known_customer_names = {}
    unlinked_customers = 0
    samples = []
    count, cursor, complete = 0, None, False
    deadline = time.monotonic() + 30
    for _ in range(100):
        if count and time.monotonic() >= deadline:
            break
        rows = query("serviceCase", SUMMARY_FIELDS, page_conditions(conditions, cursor))
        for row in rows:
            account = row.get('caseAccountId')
            account_id = numeric_id(account)
            if account_id:
                counts_by_customer[account_id] += 1
                if isinstance(account, dict):
                    label = account.get('name') or account.get('label')
                    if isinstance(label, str) and label.strip():known_customer_names[account_id] = label.strip()
            else:
                unlinked_customers += 1
            counts_by_type[enum_label(row.get("entityType"), types)] += 1
            counts_by_status[enum_label(row.get("caseStatus"), statuses)] += 1
            title = str(row.get("name") or "").strip()
            if title:
                counts_by_title[title] += 1
            if len(samples) < 8:
                sample = row_summary(row, types, statuses)
                description = row.get("caseDescription") or row.get("customItem22__c")
                if isinstance(description, str) and description.strip():
                    sample["描述片段"] = description.strip()[:180]
                samples.append(sample)
        count += len(rows)
        if len(rows) < 100:
            complete = True
            break
        cursor = next_cursor(rows, cursor)

    names = customer_names(counts_by_customer, known_customer_names)
    for sample in samples:
        sample['客户名称'] = names.get(sample['客户ID']) or sample.get('客户名称')
    by_customer = [{'客户ID':key,'客户名称':names.get(key),'工单数':value}
                   for key,value in counts_by_customer.most_common(1000)]
    return {
        "月份": month,
        "日期口径": "北京时间，按工单创建时间",
        "业务类型口径": labels,
        "完整扫描": complete,
        "已统计条数": count,
        "月度总量": count if complete else None,
        "按业务类型": dict(counts_by_type.most_common()),
        "按状态": dict(counts_by_status.most_common()),
        "按客户": by_customer,
        "已识别客户数": len(counts_by_customer),
        "月度客户总数": len(counts_by_customer) if complete and not unlinked_customers else None,
        "客户名称完整": all(key in names for key in counts_by_customer),
        "客户列表完整": complete and not unlinked_customers and len(counts_by_customer)<=1000,
        "客户列表已截断": len(counts_by_customer)>1000,
        "未关联客户工单数": unlinked_customers,
        "高频原始工单主题": dict(counts_by_title.most_common(10)),
        "样本说明": "按内部 ID 降序取前 8 条，用于举例",
        "工单样本": samples,
        "扫描说明": "统计范围为授权账号可见的记录。" if complete else
                    "已达到耗时或页数限制，分组是已扫描部分的统计。",
    }



def contract_page(month: str | None = None, customer_name: str = '', keyword: str = '', page_size: int = 20, before_id: str | None = None, metadata=None, period=None, resolve_names=True, progress=None) -> dict[str, Any]:
    """检索交易管理的order合同对象，按创建月份、客户和文本关键词筛选，游标分页。"""
    if type(page_size) is not int or not 1<=page_size<=50:raise ValueError('每页条数必须为1到50')
    payload=metadata if metadata is not None else crm_get('/rest/data/v2.0/xobjects/order/description')
    containers=[payload,payload.get('data'),payload.get('result')]
    schema=next((node for node in containers if isinstance(node,dict) and isinstance(node.get('fields'),list)),None)
    if schema is None:raise RuntimeError('未读到合同order的字段定义，请检查账号的合同对象权限')
    fields={}
    aliases={'合同编号':('合同编号','订单编号','编号'),'合同名称':('合同名称','订单名称','名称','主题'),
             '客户':('客户名称','客户'),'创建时间':('创建时间','创建日期'),'合同金额':('合同金额','订单金额','总金额'),
             '合同类型':('合同类型','订单类型','业务类型'),'审批状态':('审批状态','审批结果'),
             '创建人':('创建人','创建者'),'负责人':('负责人','所有者'),'签约主体':('签约主体','签约方'),
             '币种':('币种','货币'),'订单状态':('订单状态','合同状态'),'业务员':('业务员','销售员','销售人员'),
             '机型':('机型','设备型号','机器型号'),'机器数量':('机器数量','设备数量','机器台数'),
             '售前项目':('售前项目',),'修改时间':('最新修改日期','修改时间','最后修改时间','修改日期')}
    by_label={}
    available=set()
    for field in schema['fields']:
        if not isinstance(field,dict) or field.get('enabled') is False or field.get('queryable') is False:continue
        key=next((field.get(k) for k in ('propertyname','apiKey','apiName','name') if isinstance(field.get(k),str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',field[k])),None)
        if key:
            available.add(key)
            if isinstance(field.get('label'),str):by_label.setdefault(field['label'].strip(),set()).add(key)
    for display, labels in aliases.items():
        for label in labels:
            candidates=by_label.get(label,set())
            if len(candidates)==1:fields[display]=next(iter(candidates));break
    if 'createdAt' in available:fields['创建时间']='createdAt'
    if not any(k in fields for k in ('合同编号','合同名称')):
        return {'需要确认合同字段':True,'字段说明':'未唯一识别合同编号/名称字段，未执行合同查询','可用字段标签':list(by_label)[:60]}
    conditions=[]
    if period:
        if fields.get('创建时间')!='createdAt':return {'需要确认合同字段':True,'字段说明':'缺少标准创建时间，未执行年度查询'}
        conditions.extend([f'createdAt >= {period[0]}',f'createdAt < {period[1]}'])
    if month:
        if fields.get('创建时间')!='createdAt':
            return {'需要确认合同字段':True,'字段说明':'未识别标准创建时间createdAt，不能可靠执行月份筛选，未查询数据'}
        conditions.extend(month_filters(month))
    if customer_name:
        if '客户' not in fields:return {'需要确认合同字段':True,'字段说明':'未唯一识别合同客户字段'}
        account_id,name,choices=resolve_customer(customer_name)
        if not account_id:return {'需要确认客户':True,'候选客户':choices}
        customer_field=next((field for field in schema['fields'] if isinstance(field,dict) and fields['客户'] in [field.get(k) for k in ('propertyname','apiKey','apiName','name')]),{})
        reference=fields['客户'].lower().endswith('id') or any('ref' in str(customer_field.get(k,'')).lower() or 'lookup' in str(customer_field.get(k,'')).lower() for k in ('type','dataType'))
        if not reference:return {'需要确认合同字段':True,'字段说明':'合同客户字段未确认是客户引用ID，未执行可能不准确的客户筛选','已识别字段':fields}
        conditions.append(fields['客户']+' = '+account_id)
    if keyword:
        if not isinstance(keyword,str) or not 1<=len(keyword)<=100 or not all(c.isalnum() or c in ' .-·()（）&#' for c in keyword):raise ValueError('合同关键词格式无效')
        keys=[fields[k] for k in ('合同编号','合同名称') if k in fields]
        conditions.append('('+' or '.join(key+" like '%"+keyword+"%'" for key in keys)+')')
    conditions=page_conditions(conditions,before_id)
    projection=tuple(dict.fromkeys(('id',*fields.values())))
    cache_info={}
    if os.environ.get('AOI_CRM_CACHE_DIR'):
        from aoi.crm.order_cache import read
        try:rows,cache_info=read(os.environ['AOI_CRM_CACHE_DIR'],load_token(),projection,fields.get('修改时间'),query,conditions,page_size+1,progress=progress,metadata=payload)
        except ValueError as exc:return {'日期校验失败':True,'完整扫描':False,'说明':str(exc)}
    else:rows=query('order',projection,conditions,page_size+1)
    page=rows[:page_size]
    cursor=next_cursor(page,before_id) if len(rows)>page_size else None
    names=customer_names([row.get(fields.get('客户')) for row in page]) if '客户' in fields and resolve_names else {}
    records=[]
    dates=month_filters(month) if month else None
    from datetime import datetime as _dt
    for raw_row in page:
        from aoi.crm.dates import field_value
        row={**raw_row,**{key:field_value(raw_row,key) for key in projection}}
        if period:
            try:
                from aoi.crm.dates import date_ms
                valid=period[0]<=date_ms(row.get('createdAt'))<period[1]
            except (ValueError,TypeError):valid=False
            if not valid:return {'日期校验失败':True,'完整扫描':False,'说明':'返回记录超出指定期间，已停止统计'}
        if dates:
            start=_dt.strptime(month,'%Y-%m').replace(tzinfo=TZ)
            end=start.replace(year=start.year+1,month=1) if start.month==12 else start.replace(month=start.month+1)
            try:
                from aoi.crm.dates import date_ms
                valid=start.timestamp()*1000<=date_ms(row.get('createdAt'))<end.timestamp()*1000
            except (ValueError,TypeError):valid=False
            if not valid:return {'日期校验失败':True,'完整扫描':False,'月份':month,'说明':'合同API返回了月份范围之外或无有效创建时间的记录，已停止展示，不把其他月份数据混入。'}
        record={'合同ID':numeric_id(row.get('id'))}
        for display,key in fields.items():
            value=row.get(key)
            if display=='创建时间':value=case_date(value)
            if display=='客户':
                customer_id=numeric_id(value)
                record['客户ID']=customer_id
                value=names.get(customer_id) or (value.get('name') if isinstance(value,dict) else value)
            if display in ('审批状态','订单状态','币种'):
                definition=next((f for f in schema['fields'] if isinstance(f,dict) and key in [f.get(k) for k in ('propertyname','apiKey','apiName','name')]),{})
                options={}
                for option_key,option_value in definition.items():
                    if option_key.replace('_','').casefold() in ('selectitem','selectitems','options','picklistvalues','enumvalues','values'):options.update(option_names(option_value))
                record[display+'原值']=value
                value=options.get(str(value),value)
            record[display]=value
        records.append(record)
    return {'缓存状态':cache_info,'来源对象':'order','月份':month,'日期口径':'合同创建时间，北京时间' if month else '未限定月份，按内部ID降序分页',
            '本页条数':len(records),'还有下一页':cursor is not None,'下一页游标':cursor,'合同':records,
            '范围说明':'本页合同记录；有下一页时并非全量。金额仅按接口原值展示，不作为销售收入或跨币种合计。'}

def progress_reporter(ctx):
    def report(count,message):
        if ctx is None:return
        import anyio
        try:anyio.from_thread.run(ctx.report_progress,float(count),None,message)
        except Exception:pass  # Display progress must never invalidate a CRM query.
    return report

def list_contracts(month: str | None = None, customer_name: str = '', keyword: str = '', page_size: int = 20, before_id: str | None = None, ctx: Context = None) -> dict[str, Any]:
    """按创建月份、客户、关键词分页检索order订单/合同主表。"""
    return contract_page(month,customer_name,keyword,page_size,before_id,progress=progress_reporter(ctx))

@mcp.tool(name='list_contracts',annotations=READ_ONLY)
async def list_contracts_tool(month: str | None = None, customer_name: str = '', keyword: str = '', page_size: int = 20, before_id: str | None = None, ctx: Context = None) -> dict[str, Any]:
    """自动分页任务的订单清单读取步骤；缓存同步进度实时返回调用方。"""
    import anyio
    from functools import partial
    return await anyio.to_thread.run_sync(partial(list_contracts,month,customer_name,keyword,page_size,before_id,ctx))

@mcp.tool(annotations=READ_ONLY)
async def analyze_orders(start_year: int, end_year: int, month: str | None = None, customer_name: str = '', keyword: str = '', ctx: Context = None) -> dict[str, Any]:
    """跨页扫描order主表，按审批通过且未取消口径，统计人民币业绩及客户/年度/机型/业务员。"""
    from aoi.crm.order_analytics import analyze
    import anyio
    from functools import partial
    return await anyio.to_thread.run_sync(partial(analyze,contract_page,crm_get,start_year,end_year,month,customer_name,keyword,resolver=customer_names,progress=progress_reporter(ctx)))


@mcp.tool(annotations=READ_ONLY)
async def analyze_service_cases(month: str | None = None, status: str = '', employee: str = '', time_basis: str = 'created', case_type: str = '全部服务工单', customer_name: str = '', months: list[str] | None = None, analysis_kind: str = 'cases', problem_categories: list[str] | None = None, list_all: bool = False, ctx: Context = None) -> dict[str, Any]:
    """售后工单状态队列、客户排名和员工月度完成量；字段从元数据核验。"""
    import anyio
    from functools import partial
    from aoi.crm.case_analytics import analyze
    return await anyio.to_thread.run_sync(partial(analyze,sys.modules[__name__],month,status,employee,time_basis,case_type,customer_name,progress_reporter(ctx),months=months,analysis_kind=analysis_kind,problem_categories=problem_categories,list_all=list_all))


@mcp.tool(annotations=READ_ONLY)
async def analyze_activity_records(months: list[str] | None = None, period: str = '', customer_name: str = '', project_name: str = '', customer_id: str = '', project_id: str = '', ctx: Context = None) -> dict[str, Any]:
    """读取activityrecord，按明确客户/售前项目关联汇总和时间线检索，不根据名称猜关联。"""
    import anyio
    from functools import partial
    from aoi.crm.activity import analyze
    return await anyio.to_thread.run_sync(partial(analyze,sys.modules[__name__],months,period,customer_name,project_name,progress_reporter(ctx),customer_id=customer_id,project_id=project_id))


def main():
    global AFTERSALES_TYPE_IDS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=installation_info())
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--login", action="store_true", help="浏览器授权并保存短期 Token")
    mode.add_argument("--clear-client", action="store_true", help="删除保存的Client ID/Secret，不删除有效Token")
    mode.add_argument("--clear-token", action="store_true", help="删除本机保存的 Token")
    remember = parser.add_mutually_exclusive_group()
    remember.add_argument('--save-client', action='store_true', help='授权成功后将应用ID和Secret保存到Windows凭据管理器')
    remember.add_argument('--replace-client', action='store_true', help='重新输入应用ID和Secret，授权成功后替换保存项')
    parser.add_argument("--aftersales-type-ids", help="管理员确认的售后业务类型 ID，以逗号分隔")
    parser.add_argument('--show-secret', action='store_true', help='仅本机终端可见地输入Client Secret；核对新输入请同时使用--replace-client')
    args = parser.parse_args()
    if (args.save_client or args.replace_client or args.show_secret) and not args.login:
        parser.error('--save-client/--replace-client/--show-secret 需要与 --login 一起使用')
    if args.aftersales_type_ids:
        keys = [numeric_id(item.strip()) for item in args.aftersales_type_ids.split(",")]
        if not all(key and key != "0" for key in keys):
            parser.error("--aftersales-type-ids 只接受用逗号分隔的正整数。")
        AFTERSALES_TYPE_IDS = tuple(dict.fromkeys(keys))
    try:
        if args.login:
            print(installation_info())
            login(save_client=args.save_client, replace_client=args.replace_client, show_secret=args.show_secret)
        elif args.clear_client:
            store = credential_store()
            if store.get_password(CREDENTIAL_SERVICE, CLIENT_CREDENTIAL_ENTRY) is not None:
                store.delete_password(CREDENTIAL_SERVICE, CLIENT_CREDENTIAL_ENTRY)
            print('已删除保存的应用凭据；现有Token保留。')
        elif args.clear_token:
            store = credential_store()
            if store.get_password(CREDENTIAL_SERVICE, CREDENTIAL_ENTRY) is not None:
                store.delete_password(CREDENTIAL_SERVICE, CREDENTIAL_ENTRY)
            print("本机已无保存的 CRM Token。")
        else:
            mcp.run(transport="stdio")
    except requests.RequestException as exc:
        raise SystemExit(f"CRM 网络请求失败：{type(exc).__name__}。") from None
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
