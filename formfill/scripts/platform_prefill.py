#!/usr/bin/env python3
"""项目/合同一体化平台批量预填脚本（直签、无审批流版 · 全程草稿，绝不提交）。

硬性规则（不可让步）：
  * 所有写入一律 ifSaveWorkflow:false（草稿/保存模式），脚本不提供任何提交开关。
  * 不调用 /wf/execution，不点最终提交，不启动审批流。填好的记录由人工复核后手动提交。
  * 令牌、Cookie、证件号等敏感值只放临时文件，不回显到对话。

流程（每份合同）：
  0. [新增] 客户信息：按甲方名称在「客商管理-客户管理-客户信息」搜索。
     - 命中：记录该客户 ID，投标登记时选中该甲方；
     - 未命中：用天眼查资料新建【客户草稿】，不提交（资料来自 contracts[].customer_info，
       由 Agent 通过天眼查连接器查询后写入；也可用 --dry-run 先导出待填字段）。
  1. [新增] 财务项目判定：按合同名称在「系统对接列表监控-财务数据-财务项目信息」搜索。
     - 命中：跳过投标授权，改走【项目补录】草稿——项目名称=财务项目名称、
       财务项目编号=项目编号，其余字段与项目创建一致；不提交。
     - 未命中：走原流程 投标授权 → 项目创建。
  2. 收入合同评审、收入合同录入（草稿，附件各传一次）。

用法:
  python3 platform_prefill.py --config config.json --contracts contracts.json \
      --ledger ledger.json [--only CODE] [--pilot] [--dry-run]

config.json 新增可选段（占位值需先用接口侦察 / form config 核对后替换）：
  endpoints.customer_search        客户信息搜索接口路径
  endpoints.finance_project_search 财务项目信息搜索接口路径
  forms.customer                   {formKey, table, nameField, searchParam, fieldMap}
  forms.financialProject           {nameField, codeField, searchParam}
  forms.projectSupplement          {formKey, table, nameField, financeNameField, financeCodeField}
  forms.auth.customerIdField       投标登记中“选中甲方”的客户 ID 字段
customer_info（合同对象内，由天眼查查询填入，缺省会提示占位）:
  {credit_code, legal_representative, registered_capital, establish_date,
   registered_address, enterprise_type, business_status}
"""
import argparse, datetime, json, mimetypes, os, sys, time, urllib.error, urllib.parse, urllib.request, uuid

# 投标授权「被授权人」姓名：试行阶段所有合同统一填写该姓名。
# 对应的 UID 从 config.auth.supervisor_uid 读取（请配置为甘钰文的 UID，保证 ID 与姓名一致）。
AUTHORIZED_NAME = '甘钰文'

# 默认字段映射：目标平台字段 -> customer_info 键。按实际表单 config 覆盖。
DEFAULT_CUSTOMER_MAP = {
    'CREDIT_CODE_': 'credit_code',
    'LEGAL_PERSON_': 'legal_representative',
    'REG_CAPITAL_': 'registered_capital',
    'ESTABLISH_DATE_': 'establish_date',
    'REG_ADDRESS_': 'registered_address',
    'ENTERPRISE_TYPE_': 'enterprise_type',
    'BUSINESS_STATUS_': 'business_status',
}
CUSTOMER_INFO_PLACEHOLDER = '待天眼查核实'


def _headers(cfg):
    return {
        'Authorization': cfg['access_token'],
        'access_secure': '%s,0,%s' % (cfg.get('company_uid', '01'), cfg['user']['uid']),
        'Content-Type': 'application/json',
    }


def request(cfg, path, body=None, method='GET', params=None, timeout=30):
    """统一 REST 调用；网关 HTML 404 视为限流，等待后重试（不密集循环）。"""
    url = cfg['host'].rstrip('/') + path
    if params:
        url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params)
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    for i in range(4):
        req = urllib.request.Request(url, data=data, headers=_headers(cfg), method=method)
        try:
            return json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                print('  gateway 404, wait 20s ...', flush=True); time.sleep(20); continue
            return {'status': e.code, 'errorMsg': 'http'}
        except Exception as e:
            return {'status': 0, 'errorMsg': str(e)}
    return {'status': 404, 'errorMsg': 'retry exhausted'}


def make_post(cfg):
    """表单保存：POST /api/v1/form/business（草稿）。"""
    def post(body):
        path = '/api/v1/form/business?_n=%d&app_id=%s' % (
            int(time.time() * 1000), cfg.get('app_id', '01'))
        return request(cfg, path, body, 'POST')
    return post


def rows_of(r):
    """从各种返回形态里取出记录列表。"""
    if not isinstance(r, dict):
        return []
    for container in (r.get('data'), r):
        if isinstance(container, list):
            return container
        if isinstance(container, dict):
            for k in ('list', 'records', 'rows', 'dataList', 'items', 'content'):
                if isinstance(container.get(k), list):
                    return container[k]
    return []


def upload(cfg, path):
    boundary = '----wb' + uuid.uuid4().hex
    ctype = mimetypes.guess_type(path)[0] or 'application/octet-stream'
    body = b''
    body += ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: %s\r\n\r\n'
             % (boundary, os.path.basename(path), ctype)).encode('utf-8')
    body += open(path, 'rb').read()
    body += ('\r\n--%s--\r\n' % boundary).encode()
    url = cfg['host'].rstrip('/') + '/api/v1/files/temp?access_token=' + cfg['access_token']
    req = urllib.request.Request(url, data=body, headers={
        'Authorization': cfg['access_token'],
        'Content-Type': 'multipart/form-data; boundary=' + boundary}, method='POST')
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=60).read().decode())
        d = r.get('data'); d['xtype'] = 'FILE'; return d
    except Exception as e:
        print('  upload failed:', e); return None


# ---------------- 新增：客户信息 ----------------

def search_customer(cfg, name):
    """在平台客户信息中按甲方名称搜索。返回 (状态, 记录).
    状态: 'found' / 'missing' / 'unconfigured' / 'error'。"""
    fc = cfg.get('forms', {}).get('customer', {})
    ep = (cfg.get('endpoints') or {}).get('customer_search')
    if not ep:
        return 'unconfigured', None
    param = fc.get('searchParam', 'name')
    r = request(cfg, ep, params={param: name})
    if r.get('status') not in (None, 200):
        return 'error', None
    rows = rows_of(r)
    if not rows:
        return 'missing', None
    # 优先精确匹配名称，否则取第一条
    name_field = fc.get('nameField', 'CUSTOMER_NAME_')
    for row in rows:
        if str(row.get(name_field, '')).strip() == str(name).strip():
            return 'found', row
    return 'found', rows[0]


def customer_payload(cfg, c, info):
    """把天眼查资料映射为客户信息表单草稿字段。"""
    fc = cfg.get('forms', {}).get('customer', {})
    name_field = fc.get('nameField', 'CUSTOMER_NAME_')
    fmap = fc.get('fieldMap') or DEFAULT_CUSTOMER_MAP
    m = {name_field: c['owner']}
    info = info or {}
    for target, src in fmap.items():
        m[target] = info.get(src) or CUSTOMER_INFO_PLACEHOLDER
    return m


# ---------------- 新增：财务项目 / 项目补录 ----------------

def search_finance_project(cfg, contract_name):
    """在财务项目信息中按合同名称搜索。返回 (状态, {name, code, raw})."""
    fp = cfg.get('forms', {}).get('financialProject', {})
    ep = (cfg.get('endpoints') or {}).get('finance_project_search')
    if not ep:
        return 'unconfigured', None
    param = fp.get('searchParam', 'name')
    r = request(cfg, ep, params={param: contract_name})
    if r.get('status') not in (None, 200):
        return 'error', None
    rows = rows_of(r)
    if not rows:
        return 'missing', None
    name_field = fp.get('nameField', 'FIN_PROJ_NAME_')
    code_field = fp.get('codeField', 'PROJ_CODE_')
    for row in rows:
        if str(row.get(name_field, '')).strip() == str(contract_name).strip():
            return 'found', {'name': row.get(name_field), 'code': row.get(code_field), 'raw': row}
    row = rows[0]
    return 'found', {'name': row.get(name_field), 'code': row.get(code_field), 'raw': row}


def supplement_payload(cfg, c, fin, m3):
    """项目补录字段：其余同项目创建，项目名称=财务项目名称，财务项目编号=项目编号。"""
    fs = cfg.get('forms', {}).get('projectSupplement', {})
    m = dict(m3)
    m[fs.get('nameField', 'XMMC_')] = fin['name']          # 项目名称 = 财务项目名称
    m[fs.get('financeNameField', 'FIN_PROJ_NAME_')] = fin['name']
    m[fs.get('financeCodeField', 'FIN_PROJ_CODE_')] = fin.get('code')  # 财务项目编号 = 项目编号
    return m


# ---------------- 原有四张表单字段映射 ----------------

def payloads(cfg, c, up, customer=None):
    u = cfg['user']; a = cfg['auth']; d = cfg.get('defaults', {})
    n = c['name']; amt = c['amount']
    m1 = {'IS_SELECT_': '否', 'PROJ_NAME2_': n, 'BID_METHOD_': '直签（无需投标）', 'APPLY_UNIT_': a['apply_unit'],
          'BID_PROJ_TYPE_': a['bid_proj_type'], 'APPLY_DEPARTMENT_': a['apply_department'], 'DEADLINE_DATE_': c['end'],
          'CREATE_NAME_': u['name'], 'APPLY_DATE_': c['start'], 'AUTHORIZEDD_ID_': a['supervisor_uid'],
          'AUTHORIZEDD_ID_LABEL_': AUTHORIZED_NAME, 'IS_OVERSEAS_PROJECTS_': '0', 'PRESETS_AMOUNT2_': amt,
          'CURRENCY_': '人民币', 'CATEGORY_': c['sector'], 'PERFORMANCE_BOND_': '无', 'BID_BOND_': 0,
          'UNIT_NAME_': c['owner'], 'PRESETS_START_DATE_': c['start'],
          'LOCATION_SSQ_': c['region'].replace(',', '/')}
    if customer and customer.get('id'):
        id_field = cfg.get('forms', {}).get('auth', {}).get('customerIdField', 'UNIT_UID_')
        m1[id_field] = customer['id']                      # 投标登记：选中已有甲方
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
            'data': json.dumps([{'NAME_': '进度款', 'PROPORTION_': 100, 'PLAN_DATE_': c['end'],
                                 'AMOUNT_': amt, 'CONTENT_': '测试预填，一次性收款'}], ensure_ascii=False)}]
    return m1, m3, m4, m5, json.dumps(sub, ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True); ap.add_argument('--contracts', required=True)
    ap.add_argument('--ledger', default='ledger.json'); ap.add_argument('--only'); ap.add_argument('--pilot', action='store_true')
    ap.add_argument('--dry-run', action='store_true', help='只导出待填草稿字段，不写平台')
    args = ap.parse_args()
    cfg = json.load(open(args.config, encoding='utf-8'))
    contracts = json.load(open(args.contracts, encoding='utf-8'))
    ledger = json.load(open(args.ledger, encoding='utf-8')) if os.path.exists(args.ledger) else {}
    post = make_post(cfg)
    u = cfg['user']

    def save(form_key, table, m, sub='[]', files=None):
        body = {'id': '', 'businessKey': '', 'currentUserUid': u['uid'], 'currentUserName': u['name'],
                'currentUserId': u['login_id'], 'formKey': form_key, 'sqlTableName': table,
                'ifSaveWorkflow': False, 'mainFormDataMap': m, 'subFormData': sub,  # 草稿，绝不提交
                'filesList': files or [], 'deleteFilesList': []}
        if args.dry_run:
            return 'DRYRUN', body
        r = post(body)
        ok = r.get('status') == 200 and isinstance(r.get('data'), dict) and r['data'].get('id')
        return (r['data']['id'] if ok else None), r

    def dump():
        json.dump(ledger, open(args.ledger, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    def is_done(L, path):
        keys = ('customer', 'supplement', 'review', 'contract') if path == 'supplement' else \
               ('customer', 'auth', 'proj', 'review', 'contract')
        return all(L.get(k) for k in keys)

    for c in contracts:
        code = c['code']
        if args.only and code != args.only: continue
        if args.pilot and code != contracts[0]['code']: continue
        L = ledger.setdefault(code, {})
        print('===', code, c['name'], flush=True)

        # --- 0. 客户信息：先搜索甲方 ---
        if not L.get('customer'):
            state, found = search_customer(cfg, c['owner'])
            if state == 'found':
                fc = cfg.get('forms', {}).get('customer', {})
                L['customer'] = found.get(fc.get('idField', 'ID_')) or found.get('id') or 'EXISTS'
                L['customer_name'] = found.get(fc.get('nameField', 'CUSTOMER_NAME_')) or c['owner']
                print('  customer: found existing ->', L['customer_name'], flush=True)
            elif state == 'unconfigured':
                L['customer'] = 'SKIP:customer_search_not_configured'
                print('  customer: 未配置 endpoints.customer_search，已跳过（需在 config 补接口）', flush=True)
            elif state == 'missing':
                if args.dry_run:
                    m = customer_payload(cfg, c, c.get('customer_info'))
                    print('  customer: 未命中，待新增草稿字段 ->', json.dumps(m, ensure_ascii=False), flush=True)
                else:
                    cid, r = save(cfg.get('forms', {}).get('customer', {}).get('formKey', 't_customer'),
                                  cfg.get('forms', {}).get('customer', {}).get('table', 't_customer'),
                                  customer_payload(cfg, c, c.get('customer_info')))
                    print('  customer: new draft', cid or 'FAILED', r.get('errorMsg', '') if isinstance(r, dict) else '', flush=True)
                    if cid: L['customer'] = cid
                time.sleep(2)
            else:
                print('  customer: search error, leave for retry', flush=True)
            if not args.dry_run: dump()

        customer = None
        if L.get('customer') and not str(L['customer']).startswith('SKIP:') and L['customer'] != 'EXISTS':
            customer = {'id': L['customer'], 'name': L.get('customer_name', c['owner'])}
        elif L.get('customer') == 'EXISTS':
            customer = {'id': None, 'name': L.get('customer_name', c['owner'])}

        # --- 1. 财务项目判定：决定走补录还是原流程 ---
        state, fin = search_finance_project(cfg, c['name'])
        if state == 'found':
            path = 'supplement'
            print('  finance project: found -> 项目补录（跳过投标授权）', fin['name'], fin['code'], flush=True)
        elif state == 'unconfigured':
            path = 'normal'
            print('  finance project: 未配置 endpoints.finance_project_search，按原流程处理', flush=True)
        else:
            path = 'normal'
            print('  finance project: not found -> 原流程（投标授权）', flush=True)
        L.setdefault('path', path)
        path = L['path']
        if is_done(L, path):
            print('skip', code); continue

        up = upload(cfg, c['file']) if not args.dry_run else None
        if not up and not args.dry_run:
            print('  skip: upload failed'); continue
        m1, m3, m4, m5, sub = payloads(cfg, c, up, customer=customer)

        steps = []
        if path == 'supplement':
            fs = cfg.get('forms', {}).get('projectSupplement', {})
            steps.append(('supplement', fs.get('formKey', 't_project_supplement'),
                          fs.get('table', 'wx_project'), supplement_payload(cfg, c, fin, m3), '[]', False))
        else:
            steps.append(('auth', 't_bid_commission_apply_v2', 't_bid_commission_apply', m1, '[]', True))
            steps.append(('proj', 't_project_create', 'wx_project', m3, '[]', False))
        steps.append(('review', 't_contract_review3', 't_contract_review', m4, '[]', True))
        steps.append(('contract', 't_contract1', 't_contract', m5, sub, True))

        for step, fk, tbl, m, s, need_file in steps:
            if L.get(step): continue
            files = []
            if need_file:
                if args.dry_run:
                    files = [{'xtype': 'FILE', 'fileName': os.path.basename(c['file'])}]
                else:
                    f = up if step != 'contract' else upload(cfg, c['file'])
                    if not f: print('  %s: upload failed' % step); continue
                    files = [f]
            rid, r = save(fk, tbl, m, s, files)
            if args.dry_run:
                print('  [dry-run]', step, '->', json.dumps(r, ensure_ascii=False)[:1200], flush=True)
            else:
                print(' ', step, rid or 'FAILED', r.get('errorMsg', '') if isinstance(r, dict) else '', flush=True)
                if rid:
                    L[step] = rid; dump()
                time.sleep(2)

    print('done — 全部为草稿，请在平台复核后手动提交')


if __name__ == '__main__':
    main()
