#!/usr/bin/env python3
"""项目/合同一体化平台批量预填脚本（直签、无审批流版）。

用法:
  python3 platform_prefill.py --config config.json --contracts contracts.json --ledger ledger.json [--only CODE] [--pilot]

config.json 需填: host, app_id, access_token,
  user{uid,name,login_id,depart_uid,sub_company_name[,sub_company_uid,party_b_uid]},
  auth{supervisor_uid,supervisor_name,apply_unit,apply_department,bid_proj_type},
  defaults{tax_note,loci}
contracts.json: [{code,name,owner,amount,start,end,sector,region,fight,ftype,funding,industry,file}]
name 建议直接填文件名主干（含编码）。
"""
import argparse
import datetime
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
import uuid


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
                if e.code == 404:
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True)
    ap.add_argument('--contracts', required=True)
    ap.add_argument('--ledger', default='ledger.json')
    ap.add_argument('--only')
    ap.add_argument('--pilot', action='store_true')
    args = ap.parse_args()

    cfg = json.load(open(args.config, encoding='utf-8'))
    contracts = json.load(open(args.contracts, encoding='utf-8'))
    ledger = json.load(open(args.ledger, encoding='utf-8')) if os.path.exists(args.ledger) else {}
    req = make_client(cfg)
    u = cfg['user']

    form_keys = [
        't_bid_commission_apply_v2',
        't_project_create',
        't_contract_review3',
        't_contract1',
    ]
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
        ok = r.get('status') == 200 and isinstance(r.get('data'), dict) and r['data'].get('id')
        return (r['data']['id'] if ok else None), r

    def readback(form_key, rid):
        fm = form_meta[form_key]
        r = req('POST', '/api_v1/form/data', {
            'formKey': form_key,
            'formId': fm['formId'],
            'id': fm['formInfoId'],
            'businessKey': rid,
            'tableName': fm['tableName'],
        })
        return r.get('data') if isinstance(r, dict) and isinstance(r.get('data'), dict) else {}

    def save_ledger():
        with open(args.ledger, 'w', encoding='utf-8') as fp:
            json.dump(ledger, fp, ensure_ascii=False, indent=2)

    steps_spec = [
        ('auth', 't_bid_commission_apply_v2', 'SN_', 'auth_sn', True),
        ('proj', 't_project_create', 'XMBH_', 'proj_no', False),
        ('review', 't_contract_review3', 'DOCUMENT_NUMBER_', 'review_no', True),
        ('contract', 't_contract1', 'SN1_', 'contract_no', True),
    ]

    for c in contracts:
        code = c['code']
        if args.only and code != args.only:
            continue
        if args.pilot and code != contracts[0]['code']:
            continue
        rec = ledger.setdefault(code, {})
        if all(rec.get(k) for k in ('auth', 'proj', 'review', 'contract')):
            print('skip', code)
            continue
        print('===', code, c['name'], flush=True)

        for step, fk, code_field, ledger_code_key, need_file in steps_spec:
            if rec.get(step):
                # If already saved in a prior run without cached code, read it back for downstream linkage
                if not rec.get(ledger_code_key):
                    rb = readback(fk, rec[step])
                    if rb.get(code_field):
                        rec[ledger_code_key] = rb[code_field]
                        save_ledger()
                continue

            files = []
            if need_file:
                up = upload(cfg, c['file'])
                if not up:
                    print(' ', step, 'STOP: upload failed', flush=True)
                    break
                files = [up]

            sub = '[]'
            if step == 'auth':
                m = build_m1(cfg, c)
            elif step == 'proj':
                m = build_m3(cfg, c, auth_id=rec.get('auth', ''))
            elif step == 'review':
                m = build_m4(cfg, c, party_b_uid=party_b_uid)
            else:
                m, sub = build_m5(cfg, c, party_b_uid=party_b_uid)

            rid, r = save(fk, m, sub, files)
            if not rid:
                print(' ', step, 'FAILED', r.get('errorMsg', ''), flush=True)
                break

            rec[step] = rid
            time.sleep(0.6)
            rb = readback(fk, rid)
            gen_code = rb.get(code_field) or ''
            if gen_code:
                rec[ledger_code_key] = gen_code
            save_ledger()

            print(' ', step, rid, '%s=%s' % (code_field, gen_code or 'MISSING!'), flush=True)
            if not gen_code:
                print('  ERROR: %s 未生成编号 %s，已停止后续步骤（请核查 formId/formInfoId 与事件 SQL）' % (step, code_field), flush=True)
                break
            time.sleep(2)
    print('done')


if __name__ == '__main__':
    main()
