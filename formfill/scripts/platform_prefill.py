#!/usr/bin/env python3
"""项目/合同一体化平台批量预填脚本（直签、无审批流版）。

用法:
  python3 platform_prefill.py --config config.json --contracts contracts.json --ledger ledger.json [--only CODE] [--pilot]

config.json 需填: host, app_id, access_token, user{uid,name,login_id,depart_uid,sub_company_name},
  auth{supervisor_uid,supervisor_name,apply_unit,apply_department,bid_proj_type}, defaults{tax_note,loci}
contracts.json: [{code,name,owner,amount,start,end,sector,region,fight,ftype,funding,industry,file}]
name 建议直接填文件名主干（含编码）。
"""
import argparse, datetime, json, mimetypes, os, sys, time, urllib.error, urllib.request, uuid

def make_post(cfg):
    headers = {
        'Authorization': cfg['access_token'],
        'access_secure': '%s,0,%s' % (cfg.get('company_uid', '01'), cfg['user']['uid']),
        'Content-Type': 'application/json',
    }
    base = cfg['host'].rstrip('/') + '/api_v1/form/business?_n=%d&app_id=%s'

    def post(body):
        data = json.dumps(body, ensure_ascii=False).encode()
        for i in range(4):
            req = urllib.request.Request(base % (int(time.time() * 1000), cfg.get('app_id', '01')), data=data, headers=headers, method='POST')
            try:
                return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    print('  gateway 404, wait 20s ...', flush=True); time.sleep(20); continue
                return {'status': e.code, 'errorMsg': 'http'}
        return {'status': 404, 'errorMsg': 'retry exhausted'}
    return post

def upload(cfg, path):
    boundary = '----wb' + uuid.uuid4().hex
    ctype = mimetypes.guess_type(path)[0] or 'application/octet-stream'
    body = b''
    body += ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: %s\r\n\r\n' % (boundary, os.path.basename(path), ctype)).encode('utf-8')
    body += open(path, 'rb').read()
    body += ('\r\n--%s--\r\n' % boundary).encode()
    url = cfg['host'].rstrip('/') + '/api_v1/files/temp?access_token=' + cfg['access_token']
    req = urllib.request.Request(url, data=body, headers={'Authorization': cfg['access_token'], 'Content-Type': 'multipart/form-data; boundary=' + boundary}, method='POST')
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=60).read().decode())
        d = r.get('data'); d['xtype'] = 'FILE'; return d
    except Exception as e:
        print('  upload failed:', e); return None

def payloads(cfg, c, up):
    u = cfg['user']; a = cfg['auth']; d = cfg.get('defaults', {})
    n = c['name']; amt = c['amount']
    m1 = {'IS_SELECT_': '否', 'PROJ_NAME2_': n, 'BID_METHOD_': '直签（无需投标）', 'APPLY_UNIT_': a['apply_unit'],
          'BID_PROJ_TYPE_': a['bid_proj_type'], 'APPLY_DEPARTMENT_': a['apply_department'], 'DEADLINE_DATE_': c['end'],
          'CREATE_NAME_': u['name'], 'APPLY_DATE_': c['start'], 'AUTHORIZEDD_ID_': a['supervisor_uid'],
          'AUTHORIZEDD_ID_LABEL_': a['supervisor_name'], 'IS_OVERSEAS_PROJECTS_': '0', 'PRESETS_AMOUNT2_': amt,
          'CURRENCY_': '人民币', 'CATEGORY_': c['sector'], 'PERFORMANCE_BOND_': '无', 'BID_BOND_': 0,
          'UNIT_NAME_': c['owner'], 'PRESETS_START_DATE_': c['start'], 'LOCATION_SSQ_': c['region'].replace(',', '/')}
    m3 = {'PRINCIPAL_ID_': u['uid'], 'PRINCIPAL_NAME_': u['name'], 'CREATE_NAME_': u['name'], 'DEPART_UID_': u['depart_uid'],
          'SUB_COMPANY_NAME_': u['sub_company_name'], 'XMMC_': n, 'PROJ_CATEGORY_': '技术服务项目', 'BID_RESULT_': n,
          'PROJ_TYPE_': c['sector'], 'COST_': amt, 'OWNER_': c['owner'], 'IS_ABROAD_': '否', 'INCOME_CONFIRM_METHOD_': '时点法',
          'PROJECT_TYPE_': 'projectType0', 'PLAN_START_DATE_': c['start'], 'PLAN_END_DATE_': c['end'], 'IS_WELFARE_PROJ_': '否',
          'IS_BUILD_PROJ_': '否', 'IS_FIGHT_AGAINST_': '是' if c['fight'] else '否', 'FIGHT_AGAINS_TYPE_': c['ftype'],
          'IS_INVESTMENT_': '否', 'IS_RESEARCH_': '否', 'IS_BUSSINESS_INVESTMENT_': '否', 'IS_PRODUCT_SCHEDULE_': '否',
          'PROGRESS_': 0, 'NATURE_CONTRACT_FUNDS_': c['funding']}
    m4 = {'MAIN_CONTRACT_SORT_': '主合同', 'MAIN_CONTRACT_NAME_': n, 'SUBJECT_': n, 'PROJ_NAME_': n, 'PRICE_CONTRACT_TYPE_': '1',
          'CONTRACT_AMOUNT_': amt, 'GUARANTEE_METHOD_': '无', 'CURRENCY_': '人民币', 'CURRENCY_AMOUNT_': amt,
          'AMOUNT_LYJ_PERCENT_': 0, 'AMOUNT_LYJ_': 0, 'RETENTION_MONEY_PERCENT_': 0, 'RETENTION_MONEY_': 0,
          'CONTRACT_TYPE_': '新签合同', 'HTTYPE_': '技术服务', 'IS_ABROAD_': '否', 'ADDR_NAME_': c['region'],
          'TAX_RATE_INSTRUCTIONS': d.get('tax_note', '按合同约定开具发票'), 'PARTY_A_': c['owner'],
          'PARTY_A_RESP_': c.get('party_a_resp', '测试联系人'), 'PARTY_A_TEL_': c.get('party_a_tel', '13800000000'),
          'EMAIL1_': c.get('email1', 'test@example.com'), 'PARTY_B_': a['apply_unit'], 'PARTY_B_RESP_': u['name'],
          'PARTY_B_TEL_': c.get('party_b_tel', '13800000000'), 'EMAIL2_': c.get('email2', 'test@example.com'),
          'START_DATE_': c['start'], 'END_DATE_': c['end'], 'PROJ_TYPE_': c['sector'], 'NATURE_CONTRACT_FUNDS_': c['funding'],
          'INDUSTRY_CLASSIFICATION_': c['industry'], 'IS_FIGHT_AGAINST_': '是' if c['fight'] else '否'}
    days = (datetime.date.fromisoformat(c['end']) - datetime.date.fromisoformat(c['start'])).days
    m5 = {'MAIN_CONTRACT_SORT_': '主合同', 'MAIN_CONTRACT_NAME_': n, 'SUBJECT_': n, 'PROJ_NAME_': n, 'PRICE_CONTRACT_TYPE_': '1',
          'CONTRACT_AMOUNT_': amt, 'GUARANTEE_METHOD_': '无', 'CURRENCY_': '人民币', 'CURRENCY_AMOUNT_': amt,
          'AMOUNT_LYJ_PERCENT_': 0, 'AMOUNT_LYJ_': 0, 'RETENTION_MONEY_PERCENT_': 0, 'RETENTION_MONEY_': 0,
          'EXECUTABLE_AMOUNT_': amt, 'PERFORMANCE_STATUS_': '正常履约', 'CONTRACT_TYPE_': '新签合同', 'HTTYPE_': '技术服务',
          'IS_ABROAD_': '否', 'ADDR_NAME_': c['region'], 'TAX_RATE_INSTRUCTIONS': d.get('tax_note', '按合同约定开具发票'),
          'PARTY_A_': c['owner'], 'PARTY_A_RESP_': c.get('party_a_resp', '测试联系人'), 'PARTY_A_TEL_': c.get('party_a_tel', '13800000000'),
          'EMAIL1_': c.get('email1', 'test@example.com'), 'PARTY_B_': a['apply_unit'], 'PARTY_B_RESP_': u['name'],
          'PARTY_B_TEL_': c.get('party_b_tel', '13800000000'), 'EMAIL2_': c.get('email2', 'test@example.com'),
          'CONTRACT_SUBJECT_MATTER_': n, 'SIGN_DATE_': c['start'], 'START_DATE_': c['start'], 'END_DATE_': c['end'],
          'CONTRACT_SCHEDULE_': days, 'PROJ_TYPE_': c['sector'], 'NATURE_CONTRACT_FUNDS_': c['funding'],
          'INDUSTRY_CLASSIFICATION_': c['industry'], 'IS_FIGHT_AGAINST__': '是' if c['fight'] else '否',
          'IS_COONRDINATION_ISSUES_': '否', 'SUB_COMPANY_NAME_': u['sub_company_name'], 'LOCI_SOLUTIONIS_': d.get('loci', '')}
    sub = [{'subFormTable': 't_contract_plan', 'subFormForeignKey': 'PARENT_UID_',
            'data': json.dumps([{'NAME_': '进度款', 'PROPORTION_': 100, 'PLAN_DATE_': c['end'], 'AMOUNT_': amt, 'CONTENT_': '测试预填，一次性收款'}], ensure_ascii=False)}]
    return m1, m3, m4, m5, json.dumps(sub, ensure_ascii=False)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True); ap.add_argument('--contracts', required=True)
    ap.add_argument('--ledger', default='ledger.json'); ap.add_argument('--only'); ap.add_argument('--pilot', action='store_true')
    args = ap.parse_args()
    cfg = json.load(open(args.config, encoding='utf-8'))
    contracts = json.load(open(args.contracts, encoding='utf-8'))
    ledger = json.load(open(args.ledger, encoding='utf-8')) if os.path.exists(args.ledger) else {}
    post = make_post(cfg)
    u = cfg['user']

    def save(form_key, table, m, sub='[]', files=None):
        body = {'id': '', 'businessKey': '', 'currentUserUid': u['uid'], 'currentUserName': u['name'], 'currentUserId': u['login_id'],
                'formKey': form_key, 'sqlTableName': table, 'ifSaveWorkflow': False, 'mainFormDataMap': m, 'subFormData': sub,
                'filesList': files or [], 'deleteFilesList': []}
        r = post(body)
        ok = r.get('status') == 200 and isinstance(r.get('data'), dict) and r['data'].get('id')
        return (r['data']['id'] if ok else None), r

    for c in contracts:
        code = c['code']
        if args.only and code != args.only: continue
        if args.pilot and code != contracts[0]['code']: continue
        ledger.setdefault(code, {})
        if all(ledger[code].get(k) for k in ('auth', 'proj', 'review', 'contract')):
            print('skip', code); continue
        print('===', code, c['name'], flush=True)
        up = upload(cfg, c['file'])
        if not up: print('  skip: upload failed'); continue
        m1, m3, m4, m5, sub = payloads(cfg, c, up)
        for step, fk, tbl, m, s in [('auth', 't_bid_commission_apply_v2', 't_bid_commission_apply', m1, '[]'),
                                     ('proj', 't_project_create', 'wx_project', m3, '[]'),
                                     ('review', 't_contract_review3', 't_contract_review', m4, '[]'),
                                     ('contract', 't_contract1', 't_contract', m5, sub)]:
            if ledger[code].get(step): continue
            files = [] if step == 'proj' else [up]
            if step == 'contract':
                up2 = upload(cfg, c['file']); files = [up2] if up2 else []
                if not up2: print('  contract: re-upload failed'); continue
            rid, r = save(fk, tbl, m, s, files)
            print(' ', step, rid or 'FAILED', r.get('errorMsg', ''), flush=True)
            if rid:
                ledger[code][step] = rid; json.dump(ledger, open(args.ledger, 'w', encoding='utf-8'), ensure_ascii=False)
            time.sleep(2)
    print('done')

if __name__ == '__main__':
    main()
