#!/usr/bin/env python3
"""项目/合同一体化平台批量预填脚本（直签、无审批流版）。

用法:
  python3 platform_prefill.py --config config.json --contracts contracts.json --ledger ledger.json [--only CODE] [--pilot] [--reconcile-only]

config.json 需填: host, app_id, access_token,
  user{uid,name,login_id,depart_uid,sub_company_name[,sub_company_uid,party_b_uid]},
  auth{supervisor_uid,supervisor_name,apply_unit,apply_department,bid_proj_type},
  defaults{tax_note,loci}
contracts.json: [{code,name,owner,amount,start,end,sector,region,fight,ftype,funding,industry,file}]
name 建议直接填文件名主干（含编码）。
同一批次必须使用同一路径的本地台账。_pending 表示新增结果或已有候选待核实，不能自动重发。
旧台账可先用 --reconcile-only 核对（仍请求平台，只写本地台账）。未确认时退出码为 1。
"""
import argparse
import datetime
import hashlib
import json
import mimetypes
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation


def make_client(cfg):
    headers = {
        'Authorization': cfg['access_token'],
        'access_secure': '%s,0,%s' % (cfg.get('company_uid', '01'), cfg['user']['uid']),
        'Content-Type': 'application/json',
    }
    host = cfg['host'].rstrip('/')
    app_id = cfg.get('app_id', '01')

    def request(method, path, body=None, retries=4):
        sep = '&' if '?' in path else '?'
        data = json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None
        for _ in range(retries):
            url = '%s%s%s_n=%d&app_id=%s' % (host, path, sep, int(time.time() * 1000), app_id)
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                return json.loads(urllib.request.urlopen(req, timeout=30).read().decode('utf-8'))
            except urllib.error.HTTPError as e:
                if e.code == 404 and path != '/api_v1/form/business':
                    print('  gateway 404, wait 20s ...', flush=True)
                    time.sleep(20)
                    continue
                return {'status': e.code, 'errorMsg': 'http %d' % e.code}
            except Exception as e:
                return {'status': 0, 'errorMsg': str(e)}
        return {'status': 404, 'errorMsg': 'retry exhausted'}

    return request


def load_form_meta(req, form_keys):
    """Fetch formId / formInfoId / tableName / title / init events from /api_v1/form/{fk}/config.

    formId 和 formInfoId 必须随 POST /api_v1/form/business 一起提交，
    否则后端不会执行 type=2（新增自动生成项目编号/评审编号/合同编号）和 type=5 等表单事件。
    """
    meta = {}
    for fk in form_keys:
        r = req('GET', '/api_v1/form/%s/config' % fk)
        d = r.get('data') if isinstance(r, dict) else None
        forms = (d or {}).get('forms') or []
        if r.get('status') != 200 or not forms:
            raise RuntimeError('Failed to load form config for %s: %s' % (fk, r.get('errorMsg') or r))
        f0 = forms[0]
        meta[fk] = {
            'formId': d.get('id', ''),
            'formInfoId': f0.get('id', ''),
            'tableName': f0.get('tableName', ''),
            'title': f0.get('title') or d.get('title') or '',
            'apiId': (f0.get('apiConfig') or {}).get('id') or (d.get('apiConfig') or {}).get('id'),
            'events': f0.get('events') or [],
        }
        time.sleep(0.3)
    return meta


def resolve_party_b_uid(cfg, req, review_meta):
    """Resolve PARTY_B_UID_ (required by t_contract1 type=2 numbering SQL to look up unit_code)."""
    explicit = cfg.get('user', {}).get('party_b_uid') or cfg.get('auth', {}).get('party_b_uid')
    if explicit:
        return explicit
    for ev in review_meta.get('events') or []:
        if str(ev.get('type')) == '1' and 'PARTY_B_UID_' in ((ev.get('apiConfig') or {}).get('runsql') or ''):
            api_id = ev.get('apiId')
            if api_id:
                r = req('POST', '/api_v1/form/api/%s/data' % api_id, {})
                rows = r.get('data') if isinstance(r, dict) else None
                if isinstance(rows, list) and rows and rows[0].get('PARTY_B_UID_'):
                    return rows[0]['PARTY_B_UID_']
    return ''


def upload(cfg, path):
    boundary = '----wb' + uuid.uuid4().hex
    ctype = mimetypes.guess_type(path)[0] or 'application/octet-stream'
    with open(path, 'rb') as fp:
        content = fp.read()
    body = b''
    body += (
        '--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: %s\r\n\r\n'
        % (boundary, os.path.basename(path), ctype)
    ).encode('utf-8')
    body += content
    body += ('\r\n--%s--\r\n' % boundary).encode('utf-8')
    url = cfg['host'].rstrip('/') + '/api_v1/files/temp?access_token=' + cfg['access_token']
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            'Authorization': cfg['access_token'],
            'Content-Type': 'multipart/form-data; boundary=' + boundary,
        },
        method='POST',
    )
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=60).read().decode('utf-8'))
        d = r.get('data')
        if not isinstance(d, dict):
            print('  upload unexpected response:', r.get('errorMsg') or r)
            return None
        d['xtype'] = 'FILE'
        return d
    except Exception as e:
        print('  upload failed:', e)
        return None


def build_m1(cfg, c):
    u = cfg['user']
    a = cfg['auth']
    n = c['name']
    amt = c['amount']
    sub_uid = u.get('sub_company_uid', '')
    m1 = {
        'IS_SELECT_': '否',
        'PROJ_NAME2_': n,
        'SUBJECT_': n,
        'BID_METHOD_': '直签（无需投标）',
        'APPLY_UNIT_': a['apply_unit'],
        'APPLY_UNIT2_': a['apply_unit'],
        'BID_PROJ_TYPE_': a['bid_proj_type'],
        'APPLY_DEPARTMENT_': a['apply_department'],
        'APPLY_DEPARTMENT_ID_': u.get('depart_uid', ''),
        'DEADLINE_DATE_': c['end'],
        'CREATE_NAME_': u['name'],
        'APPLY_DATE_': c['start'],
        'AUTHORIZEDD_ID_': a['supervisor_uid'],
        'AUTHORIZEDD_ID_LABEL_': a['supervisor_name'],
        'IS_OVERSEAS_PROJECTS_': '0',
        'PRESETS_AMOUNT2_': amt,
        'CURRENCY_': '人民币',
        'CATEGORY_': c['sector'],
        'PERFORMANCE_BOND_': '无',
        'BID_BOND_': 0,
        'UNIT_NAME_': c['owner'],
        'PRESETS_START_DATE_': c['start'],
        'LOCATION_SSQ_': c['region'].replace(',', '/'),
    }
    if sub_uid:
        m1['APPLY_UNIT_ID_'] = sub_uid
        m1['APPLY_UNIT_ID2_'] = sub_uid
    return m1


def build_m3(cfg, c, auth_id=''):
    u = cfg['user']
    n = c['name']
    amt = c['amount']
    m3 = {
        'PRINCIPAL_ID_': u['uid'],
        'PRINCIPAL_NAME_': u['name'],
        'CREATE_NAME_': u['name'],
        'DEPART_UID_': u['depart_uid'],
        'SUB_COMPANY_NAME_': u['sub_company_name'],
        'XMMC_': n,
        'PROJ_CATEGORY_': '技术服务项目',
        'BID_RESULT_': n,
        'PROJ_TYPE_': c['sector'],
        'COST_': amt,
        'OWNER_': c['owner'],
        'IS_ABROAD_': '否',
        'INCOME_CONFIRM_METHOD_': '02',
        'PROJECT_TYPE_': 'projectType0',
        'PLAN_START_DATE_': c['start'],
        'PLAN_END_DATE_': c['end'],
        'IS_WELFARE_PROJ_': '否',
        'IS_BUILD_PROJ_': '否',
        'IS_FIGHT_AGAINST_': '是' if c['fight'] else '否',
        'FIGHT_AGAINS_TYPE_': c['ftype'],
        'IS_INVESTMENT_': '否',
        'IS_RESEARCH_': '否',
        'IS_BUSSINESS_INVESTMENT_': '否',
        'IS_PRODUCT_SCHEDULE_': '否',
        'PROGRESS_': 0,
        'NATURE_CONTRACT_FUNDS_': c['funding'],
    }
    if auth_id:
        m3['BID_RESULT_ID_'] = auth_id
    return m3


def build_m4(cfg, c, party_b_uid=''):
    """构造收入合同评审草稿。

    注意：草稿阶段严禁预填 PROJ_UID_！
    原因：合同评审的「选择项目」弹窗 (project-info_ht) 过滤条件为
      NOT EXISTS (SELECT 1 FROM t_contract_review WHERE PROJ_UID_=a.ID_ AND PROJ_UID_!='{PROJ_UID_}' AND MAIN_CONTRACT_SORT_='主合同')
    且不区分草稿/已审。预填 PROJ_UID_ 会导致项目在下游「选不到」。
    评审编号 (type=2) 仅依赖 ID_ 与 MAIN_CONTRACT_SORT_，不依赖 PROJ_UID_。
    """
    u = cfg['user']
    a = cfg['auth']
    d = cfg.get('defaults', {})
    n = c['name']
    amt = c['amount']
    days = (datetime.date.fromisoformat(c['end']) - datetime.date.fromisoformat(c['start'])).days + 1
    m4 = {
        'REVIEW_UNIT_': u['sub_company_name'],
        'MAIN_CONTRACT_SORT_': '主合同',
        'MAIN_CONTRACT_NAME_': n,
        'SUBJECT_': n,
        'PROJ_NAME_': n,
        'PRICE_CONTRACT_TYPE_': '1',
        'CONTRACT_AMOUNT_': amt,
        'GUARANTEE_METHOD_': '无',
        'CURRENCY_': '人民币',
        'CURRENCY_AMOUNT_': amt,
        'AMOUNT_LYJ_PERCENT_': 0,
        'AMOUNT_LYJ_': 0,
        'RETENTION_MONEY_PERCENT_': 0,
        'RETENTION_MONEY_': 0,
        'CONTRACT_TYPE_': '新签合同',
        'HTTYPE_': '技术服务',
        'IS_ABROAD_': '否',
        'ADDR_NAME_': c['region'],
        'TAX_RATE_INSTRUCTIONS': d.get('tax_note', '按合同约定开具发票'),
        'PARTY_A_': c['owner'],
        'PARTY_A_RESP_': c.get('party_a_resp', '测试联系人'),
        'PARTY_A_TEL_': c.get('party_a_tel', '13800000000'),
        'EMAIL1_': c.get('email1', 'test@example.com'),
        'PARTY_B_': a['apply_unit'],
        'PARTY_B_RESP_': u['name'],
        'PARTY_B_TEL_': c.get('party_b_tel', '13800000000'),
        'EMAIL2_': c.get('email2', 'test@example.com'),
        'START_DATE_': c['start'],
        'END_DATE_': c['end'],
        'CONTRACT_SCHEDULE_': days,
        'PROJ_TYPE_': c['sector'],
        'NATURE_CONTRACT_FUNDS_': c['funding'],
        'INDUSTRY_CLASSIFICATION_': c['industry'],
        'IS_FIGHT_AGAINST_': '是' if c['fight'] else '否',
    }
    if party_b_uid:
        m4['PARTY_B_UID_'] = party_b_uid
    return m4


def build_m5(cfg, c, party_b_uid=''):
    """构造收入合同录入草稿。

    注意：草稿阶段严禁预填 PROJ_UID_！
    原因：
      1) 项目创建列表的「删除」按钮显示条件为 [合同数]<1 (COUNT(t_contract.PROJ_UID_))，
         且不区分合同草稿/已审；预填 PROJ_UID_ 会立刻隐藏项目的「删除」按钮。
      2) 合同录入的「选择项目」弹窗 (t_expenses_contract_info_wx_project) 同样有
         NOT EXISTS (SELECT 1 FROM t_contract WHERE PROJ_UID_=RES.ID_ ...) 且不区分草稿/已审，
         预填 PROJ_UID_ 会导致项目「选不到」。
    合同编号 (type=2) 仅依赖 ID_、MAIN_CONTRACT_SORT_ 与 PARTY_B_UID_，不依赖 PROJ_UID_。
    """
    u = cfg['user']
    a = cfg['auth']
    d = cfg.get('defaults', {})
    n = c['name']
    amt = c['amount']
    days = (datetime.date.fromisoformat(c['end']) - datetime.date.fromisoformat(c['start'])).days + 1
    m5 = {
        'MAIN_CONTRACT_SORT_': '主合同',
        'MAIN_CONTRACT_NAME_': n,
        'SUBJECT_': n,
        'PROJ_NAME_': n,
        'PRICE_CONTRACT_TYPE_': '1',
        'CONTRACT_AMOUNT_': amt,
        'GUARANTEE_METHOD_': '无',
        'CURRENCY_': '人民币',
        'CURRENCY_AMOUNT_': amt,
        'AMOUNT_LYJ_PERCENT_': 0,
        'AMOUNT_LYJ_': 0,
        'RETENTION_MONEY_PERCENT_': 0,
        'RETENTION_MONEY_': 0,
        'EXECUTABLE_AMOUNT_': amt,
        'PERFORMANCE_STATUS_': '正常履约',
        'CONTRACT_TYPE_': '新签合同',
        'HTTYPE_': '技术服务',
        'IS_ABROAD_': '否',
        'ADDR_NAME_': c['region'],
        'TAX_RATE_INSTRUCTIONS': d.get('tax_note', '按合同约定开具发票'),
        'PARTY_A_': c['owner'],
        'PARTY_A_RESP_': c.get('party_a_resp', '测试联系人'),
        'PARTY_A_TEL_': c.get('party_a_tel', '13800000000'),
        'EMAIL1_': c.get('email1', 'test@example.com'),
        'PARTY_B_': a['apply_unit'],
        'PARTY_B_RESP_': u['name'],
        'PARTY_B_TEL_': c.get('party_b_tel', '13800000000'),
        'EMAIL2_': c.get('email2', 'test@example.com'),
        'CONTRACT_SUBJECT_MATTER_': n,
        'SIGN_DATE_': c['start'],
        'START_DATE_': c['start'],
        'END_DATE_': c['end'],
        'CONTRACT_SCHEDULE_': days,
        'PROJ_TYPE_': c['sector'],
        'NATURE_CONTRACT_FUNDS_': c['funding'],
        'INDUSTRY_CLASSIFICATION_': c['industry'],
        'IS_FIGHT_AGAINST__': '是' if c['fight'] else '否',
        'IS_COONRDINATION_ISSUES_': '否',
        'SUB_COMPANY_NAME_': u['sub_company_name'],
        'LOCI_SOLUTIONIS_': d.get('loci', ''),
    }
    if party_b_uid:
        m5['PARTY_B_UID_'] = party_b_uid
    sub = [{
        'subFormTable': 't_contract_plan',
        'subFormForeignKey': 'PARENT_UID_',
        'data': json.dumps([{
            'NAME_': '进度款',
            'PROPORTION_': 100,
            'PLAN_DATE_': c['end'],
            'AMOUNT_': amt,
            'CONTENT_': '测试预填，一次性收款',
        }], ensure_ascii=False),
    }]
    return m5, json.dumps(sub, ensure_ascii=False)


class Uncertain(Exception):
    """当前合同不能安全新增或认领已有记录。"""


def valid_id(value):
    return ((isinstance(value, str) and bool(value.strip()))
            or (type(value) is int and value > 0))


def business_id(row):
    ids = [row[k] for k in ('ID_', 'id') if k in row]
    if not ids or not all(valid_id(v) and str(v) == str(ids[0]) for v in ids):
        raise Uncertain('列表或详情 ID 缺失或冲突')
    return ids[0]


def list_rows(req, fk, fm):
    """只接受有明确总数且能完整遍历的列表，避免把未知结构当作空列表。"""
    if not valid_id(fm.get('formInfoId')) or not valid_id(fm.get('formId')):
        raise Uncertain('缺少表单 ID，无法查重')
    body = dict(formKey=fk, id=fm['formInfoId'], pageSize=100,
                searchParams=[], queryParams=[])
    if fm.get('apiId'):
        body['apiId'] = fm['apiId']
    total, seen = None, set()
    for page in range(1, 1001):
        r = req('POST', '/api_v1/form/data_list', dict(body, pageIndex=page))
        if not isinstance(r, dict) or r.get('status') != 200:
            raise Uncertain('查重请求失败')
        data = r.get('data')
        if 'data' in r and not isinstance(data, (dict, list)):
            raise Uncertain('列表数据格式异常')
        container = data if isinstance(data, dict) else r
        rows = [container[k] for k in ('rows', 'records', 'list') if k in container]
        if isinstance(data, list):
            rows.append(data)
        count = container.get('total', r.get('total'))
        if (len(rows) != 1 or not isinstance(rows[0], list)
                or type(count) is not int or count < 0
                or (total is not None and total != count)
                or ('total' in r and r['total'] != count)):
            raise Uncertain('列表格式未知或总数变化')
        total = count
        if not rows[0] and len(seen) < total:
            raise Uncertain('列表分页不完整')
        for row in rows[0]:
            if not isinstance(row, dict):
                raise Uncertain('列表行格式异常')
            rid = business_id(row)
            if str(rid) in seen or len(seen) >= total:
                raise Uncertain('分页重复或记录数异常')
            seen.add(str(rid))
            yield rid, row
        if len(seen) == total:
            return
        time.sleep(0.3)
    raise Uncertain('查重超过分页上限')


# 全名含合同编码。用详情核对甲方、金额、起止日期及单位或上游关联。
CONTRACT_KEYS = ('MAIN_CONTRACT_NAME_', 'PARTY_A_', 'CONTRACT_AMOUNT_', 'START_DATE_',
                 'END_DATE_', 'MAIN_CONTRACT_SORT_', 'PARTY_B_', 'PARTY_B_UID_', 'PARTY_B_RESP_')
MATCH_KEYS = {
    'auth': ('PROJ_NAME2_', 'UNIT_NAME_', 'PRESETS_AMOUNT2_', 'PRESETS_START_DATE_',
             'DEADLINE_DATE_', 'APPLY_UNIT_', 'APPLY_DEPARTMENT_ID_', 'CREATE_NAME_'),
    'proj': ('XMMC_', 'OWNER_', 'COST_', 'PLAN_START_DATE_', 'PLAN_END_DATE_',
             'BID_RESULT_ID_', 'PRINCIPAL_ID_'),
    'review': CONTRACT_KEYS,
    'contract': CONTRACT_KEYS,
}


def candidate(req, fk, fm, code, step, m, mark_pending):
    name_key = MATCH_KEYS[step][0]
    name = m[name_key].strip()
    match = None
    for rid, row in list_rows(req, fk, fm):
        title = row.get(name_key)
        if not isinstance(title, str) or not title.strip():
            raise Uncertain('列表缺少名称字段 ' + name_key)
        title = title.strip()
        if title.casefold() != name.casefold() and title.split()[0] != code:
            continue
        # 旧台账也要记住已见的候选，后续页或详情读取失败时不能丢掉证据。
        mark_pending()
        if title != name:
            raise Uncertain('同编码或近似名称，请核对')
        if match is not None:
            raise Uncertain('存在多个同名候选，无法唯一认领')
        match = rid
    return match


def verify_candidate(step, m, data):
    for key in MATCH_KEYS[step]:
        expected, actual = m.get(key), data.get(key)
        if key in ('PRESETS_AMOUNT2_', 'COST_', 'CONTRACT_AMOUNT_'):
            try:
                a, b = Decimal(str(expected)), Decimal(str(actual))
                if a.is_finite() and b.is_finite() and a == b:
                    continue
            except InvalidOperation:
                pass
        elif key.endswith(('_ID_', '_UID_')):
            if valid_id(expected) and valid_id(actual) and str(expected) == str(actual):
                continue
        elif (isinstance(expected, str) and isinstance(actual, str)
              and expected.strip() and expected.strip() == actual.strip()):
            continue
        raise Uncertain('详情字段缺失或不匹配 ' + key)


def intent(cfg, code, fk, step, m):
    # 不持久化令牌或完整表单，也禁止输入变更后误认领另一条记录。
    scope = [cfg['host'].rstrip('/'), cfg.get('app_id', '01'), cfg.get('company_uid', '01'),
             cfg['user']['uid'], code, fk, {k: m.get(k) for k in MATCH_KEYS[step]}]
    digest = hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()
    return {'step': step, 'fingerprint': digest}


@contextmanager
def ledger_lock(path):
    # 锁独立文件，替换台账时锁仍生效。进程退出时由操作系统释放。
    with open(path + '.lock', 'a+b') as lock:
        try:
            if os.name == 'nt':
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit('无法独占台账，已停止') from exc
        yield


def write_ledger(path, ledger):
    folder = os.path.dirname(os.path.abspath(path))
    tmp = tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=folder, delete=False)
    try:
        with tmp:
            json.dump(ledger, tmp, ensure_ascii=False, indent=2)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, path)
        if os.name == 'posix':
            fd = os.open(folder, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    finally:
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)


def load_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True)
    ap.add_argument('--contracts', required=True)
    ap.add_argument('--ledger', default='ledger.json')
    ap.add_argument('--only')
    ap.add_argument('--pilot', action='store_true')
    ap.add_argument('--reconcile-only', action='store_true', help='仅核对并修复本地台账，不新增、不上传')
    args = ap.parse_args()
    args.ledger = os.path.realpath(args.ledger)
    with ledger_lock(args.ledger):
        return run(args)


def run(args):
    cfg = load_json(args.config)
    contracts = load_json(args.contracts)
    codes = [c['code'].strip() for c in contracts]
    if len(set(codes)) != len(codes) or not all(codes):
        raise SystemExit('合同编码重复或为空')
    if any(c['code'] != c['code'].strip() or not c['name'].strip() for c in contracts):
        raise SystemExit('合同编码首尾含空白或名称为空')
    ledger = load_json(args.ledger) if os.path.exists(args.ledger) else {}
    req = make_client(cfg)
    u = cfg['user']

    steps_spec = [
        ('auth', 't_bid_commission_apply_v2', 'SN_', 'auth_sn', True),
        ('proj', 't_project_create', 'XMBH_', 'proj_no', False),
        ('review', 't_contract_review3', 'DOCUMENT_NUMBER_', 'review_no', True),
        ('contract', 't_contract1', 'SN1_', 'contract_no', True),
    ]

    form_keys = [fk for _, fk, _, _, _ in steps_spec]
    form_meta = load_form_meta(req, form_keys)
    party_b_uid = resolve_party_b_uid(cfg, req, form_meta['t_contract_review3'])
    if not party_b_uid:
        print('WARNING: PARTY_B_UID_ 未解析到，t_contract1 合同编号中的单位编码可能退化为 000000000', flush=True)

    def save(form_key, m, sub='[]', files=None):
        fm = form_meta[form_key]
        body = {
            'id': '',
            'businessKey': '',
            'currentUserUid': u['uid'],
            'currentUserName': u['name'],
            'currentUserId': u['login_id'],
            'formKey': form_key,
            'formId': fm['formId'],
            'formInfoId': fm['formInfoId'],
            'sqlTableName': fm['tableName'],
            'title': fm['title'],
            'subject': m.get('SUBJECT_') or m.get('XMMC_') or m.get('PROJ_NAME2_') or '',
            'ifSaveWorkflow': False,
            'mainFormDataMap': m,
            'subFormData': sub,
            'filesList': files or [],
            'deleteFilesList': [],
        }
        r = req('POST', '/api_v1/form/business', body)
        data = r.get('data') if isinstance(r, dict) and r.get('status') == 200 else None
        if not isinstance(data, dict) or not valid_id(data.get('id')):
            raise Uncertain('保存结果未确认，保留 _pending，续跑只查重')
        return data['id']

    def read_detail(fk, rid):
        fm = form_meta[fk]
        r = req('POST', '/api_v1/form/data', {
            'formKey': fk,
            'formId': fm['formId'],
            'id': fm['formInfoId'],
            'businessKey': rid,
            'tableName': fm['tableName'],
        })
        data = r.get('data') if isinstance(r, dict) and r.get('status') == 200 else None
        if not isinstance(data, dict):
            raise Uncertain('详情回读失败')
        if any(k in data for k in ('ID_', 'id')) and str(business_id(data)) != str(rid):
            raise Uncertain('回读 ID 不一致')
        return data

    def has_code(value):
        return isinstance(value, str) and bool(value.strip())

    def checkpoint():
        write_ledger(args.ledger, ledger)

    def obtain_id(c, rec, step, fk, field, key, need_file):
        code = c['code']
        sub = '[]'
        if step == 'auth':
            m = build_m1(cfg, c)
        elif step == 'proj':
            m = build_m3(cfg, c, auth_id=rec['auth'])
        elif step == 'review':
            m = build_m4(cfg, c, party_b_uid=party_b_uid)
        else:
            m, sub = build_m5(cfg, c, party_b_uid=party_b_uid)

        pending = intent(cfg, code, fk, step, m)
        if '_pending' in rec and rec['_pending'] != pending:
            raise Uncertain('待核对步骤、账户或输入已变化，请人工核对')
        def mark_pending():
            if '_pending' not in rec:
                rec['_pending'] = pending
                checkpoint()

        rid = candidate(req, fk, form_meta[fk], code, step, m, mark_pending)
        detail = None
        if rid is not None:
            if any(k != code and str(v.get(step)) == str(rid) for k, v in ledger.items()):
                raise Uncertain('该 ID 已由另一合同使用')
            detail = read_detail(fk, rid)
            verify_candidate(step, m, detail)
            if has_code(rec.get(key)) and rec[key] != detail.get(field):
                raise Uncertain('台账原编号与候选记录不一致')
            print(' ', step, 'recover', rid, flush=True)
        else:
            later = steps_spec[form_keys.index(fk) + 1:]
            if ('_pending' in rec or has_code(rec.get(key)) or step in rec
                    or any(s in rec or k in rec for s, _, _, k, _ in later)):
                raise Uncertain('未查到可确认的旧记录，禁止重发，请稍后复查或人工核对')
            if args.reconcile_only:
                raise Uncertain('仅核对模式，未查到记录，未新增')
            files = []
            if need_file:
                up = upload(cfg, c['file'])
                if not up:
                    raise Uncertain('upload failed')
                files = [up]
            # 落盘成功后才允许发出唯一一次新增请求。超时、断电、无 ID 都保留此状态。
            mark_pending()
            rid = save(fk, m, sub, files)

        rec[step] = rid
        rec.pop('_pending', None)
        rec.pop(key, None)
        checkpoint()
        if detail is None:
            time.sleep(0.6)
        return detail

    blocked = 0
    for c in contracts:
        code = c['code']
        if args.only and code != args.only:
            continue
        if args.pilot and code != contracts[0]['code']:
            continue
        rec = ledger.setdefault(code, {})
        if '_pending' in rec:
            pending = rec['_pending']
            if (not isinstance(pending, dict) or pending.get('step') not in [s[0] for s in steps_spec]
                    or valid_id(rec.get(pending['step']))):
                print('  ERROR:', code, '台账待核对标记异常，请人工核对', flush=True)
                blocked += 1
                continue
        if '_pending' not in rec and all(valid_id(rec.get(step)) and has_code(rec.get(key))
                                         for step, _, _, key, _ in steps_spec):
            print('skip', code)
            continue
        print('===', code, c['name'], flush=True)

        for step, fk, field, key, need_file in steps_spec:
            try:
                detail = None
                missing = not valid_id(rec.get(step))
                if missing:
                    detail = obtain_id(c, rec, step, fk, field, key, need_file)
                elif has_code(rec.get(key)):
                    continue
                if detail is None:
                    detail = read_detail(fk, rec[step])
                if not has_code(detail.get(field)):
                    raise Uncertain('未确认编号 ' + field)
                rec[key] = detail[field]
                checkpoint()
                print(' ', step, rec[step], '%s=%s' % (field, rec[key]), flush=True)
                if missing:
                    time.sleep(2)
            except Uncertain as exc:
                print('  ERROR:', code, step, rec.get(step, ''), exc, flush=True)
                blocked += 1
                break
    if blocked:
        print('未完成合同数:', blocked)
        return 1
    print('done')
    return 0


if __name__ == '__main__':
    sys.exit(main())
