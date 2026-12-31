"""Offline only. From the repository root run python3 -m unittest discover -s tests."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'formfill' / 'scripts'))
try:
    import platform_prefill as app
finally:
    sys.path.pop(0)

# formKey -> ledger ID key, response field, ledger number key
FORMS = {
    't_bid_commission_apply_v2': ('auth', 'SN_', 'auth_sn'),
    't_project_create': ('proj', 'XMBH_', 'proj_no'),
    't_contract_review3': ('review', 'DOCUMENT_NUMBER_', 'review_no'),
    't_contract1': ('contract', 'SN1_', 'contract_no'),
}
COMPLETE = {k: v for step, _, key in FORMS.values()
            for k, v in ((step, 'id-' + step), (key, 'no-' + step))}


class ResumeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ledger = self.root / 'ledger.json'
        self.write('config', {
            'host': 'https://offline.invalid',
            'user': dict(uid='u', login_id='l', name='n', depart_uid='d',
                         sub_company_name='s', party_b_uid='b'),
            'auth': dict(apply_unit='s', apply_department='d', bid_proj_type='t',
                         supervisor_uid='v', supervisor_name='n'),
        })
        self.contract = dict(code='A', name='offline', file='unused.pdf', amount=1,
                             start='2026-01-01', end='2026-01-02', owner='o', sector='s',
                             region='r', fight=False, ftype='', funding='f', industry='i')
        self.write('contracts', [self.contract])
        self.replies = {}
        self.creates = []
        self.checkpoints = []
        self.saved = {}
        self.invisible = False
        self.pages = {}
        self.create_replies = {}
        self.upload_result = {'xtype': 'FILE'}

    def write(self, name, data):
        (self.root / (name + '.json')).write_text(json.dumps(data), encoding='utf-8')

    def record(self):
        return json.loads(self.ledger.read_text(encoding='utf-8'))['A']

    @staticmethod
    def page(rows, total):
        return {'status': 200, 'data': {'rows': rows, 'total': total}}

    def request(self, method, path, body=None):
        if method == 'GET' and path.endswith('/config'):
            return {'status': 200, 'data': {'id': 'form', 'forms': [{'id': 'info', 'apiConfig': {'id': 'api'}}]}}
        self.assertEqual(method, 'POST')
        step, field, _ = FORMS[body['formKey']]
        if path == '/api_v1/form/data_list':
            self.queries.append(step)
            self.assertEqual(body['id'], 'info')
            self.assertEqual(body['apiId'], 'api')
            self.assertEqual(body['searchParams'], [])
            self.assertEqual(body['queryParams'], [])
            self.assertGreater(body['pageSize'], 0)
            if step in self.pages:
                return self.pages[step][body['pageIndex'] - 1]
            self.assertEqual(body['pageIndex'], 1)
            rows = [self.saved[step]] if not self.invisible and step in self.saved else []
            return self.page(rows, len(rows))
        if path == '/api_v1/form/business':
            self.creates.append(step)
            ledger = json.loads(self.ledger.read_text(encoding='utf-8')) if self.ledger.exists() else {}
            self.checkpoints.append([v['_pending']['step'] for v in ledger.values() if '_pending' in v])
            if step in ('review', 'contract'):
                self.assertNotIn('PROJ_UID_', body['mainFormDataMap'])
            self.saved[step] = dict(body['mainFormDataMap'], ID_='id-' + step)
            self.calls.append('create ' + step)
            reply = self.create_replies.get(step, {'status': 200, 'data': {'id': 'id-' + step}})
            if isinstance(reply, BaseException):
                raise reply
            return reply
        self.assertEqual(path, '/api_v1/form/data')
        self.assertEqual(body['businessKey'], 'id-' + step)
        self.calls.append('read ' + step)
        detail = dict(self.saved.get(step, {}), **{field: 'no-' + step})
        reply = self.replies.get(step, {'status': 200, 'data': detail})
        if isinstance(reply, BaseException):
            raise reply
        return reply

    def invoke(self, *options):
        self.queries = []
        self.calls = []
        argv = ['platform_prefill.py', *options]
        for name in ('config', 'contracts', 'ledger'):
            argv.extend(['--' + name, str(self.root / (name + '.json'))])
        out = io.StringIO()
        with patch.object(sys, 'argv', argv), redirect_stdout(out), \
                patch.object(app, 'make_client', return_value=self.request), \
                patch.object(app, 'upload', return_value=self.upload_result) as upload, \
                patch.object(app.time, 'sleep'), \
                patch.object(app.urllib.request, 'urlopen', side_effect=AssertionError('network')) as net:
            self.exit_code = app.main()
            net.assert_not_called()
            self.uploads = upload.call_count
        return out.getvalue()

    def test_empty_then_retry_then_recover(self):
        self.replies['auth'] = {'status': 200, 'data': {'SN_': ''}}
        self.invoke()
        self.assertEqual(self.calls, ['create auth', 'read auth'])
        self.assertEqual(self.record(), {'auth': 'id-auth'})
        self.assertEqual(self.uploads, 1)

        self.invoke()
        self.assertEqual(self.calls, ['read auth'])
        self.assertEqual(self.uploads, 0)
        self.assertEqual(self.record(), {'auth': 'id-auth'})

        self.replies.clear()
        self.invoke()
        self.assertEqual(self.calls, ['read auth', 'create proj', 'read proj',
                                      'create review', 'read review', 'create contract', 'read contract'])
        self.assertEqual(self.uploads, 2)
        self.assertEqual(self.record(), COMPLETE)

    def test_all_ids_still_need_each_number(self):
        for step, _, key in FORMS.values():
            with self.subTest(step=step):
                rec = COMPLETE.copy()
                del rec[key]
                self.write('ledger', {'A': rec})
                self.replies = {step: {'status': 200, 'data': {}}}
                output = self.invoke()
                self.assertEqual(self.calls, ['read ' + step])
                self.assertNotIn('skip A', output)
                self.assertIn('ERROR', output)
                self.assertEqual(self.uploads, 0)
                self.assertEqual(self.record(), rec)
                self.replies.clear()
                self.invoke()
                self.assertEqual(self.calls, ['read ' + step])
                self.assertEqual(self.uploads, 0)
                self.assertEqual(self.record(), COMPLETE)

    def test_complete_skips(self):
        self.write('ledger', {'A': COMPLETE})
        self.assertIn('skip A', self.invoke())
        self.assertEqual(self.calls, [])
        self.assertEqual(self.uploads, 0)
        self.assertEqual(self.record(), COMPLETE)

    def test_bad_project_read_stops_before_review(self):
        rec = dict(auth='id-auth', auth_sn='no-auth', proj='id-proj')
        for reply in (None, {'status': 200, 'data': []}, {'status': 200, 'data': {'XMBH_': None}},
                      {'status': 200, 'data': {'XMBH_': '  '}}, {'status': 0},
                      {'status': 500, 'data': {'XMBH_': 'stale'}}):
            with self.subTest(reply=reply):
                self.write('ledger', {'A': rec})
                self.replies['proj'] = reply
                self.invoke()
                self.assertEqual(self.calls, ['read proj'])
                self.assertEqual(self.uploads, 0)
                self.assertEqual(self.record(), rec)

    def test_whitespace_in_cache_or_first_response(self):
        self.replies['auth'] = {'status': 200, 'data': {'SN_': '  '}}
        self.invoke()
        self.assertEqual(self.calls, ['create auth', 'read auth'])
        self.assertEqual(self.record(), {'auth': 'id-auth'})
        self.write('ledger', {'A': dict(COMPLETE, auth_sn='   ')})
        self.replies.clear()
        self.invoke()
        self.assertEqual(self.calls, ['read auth'])
        self.assertEqual(self.record(), COMPLETE)

    def test_interrupted_read_does_not_recreate(self):
        self.replies['review'] = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.invoke()
        interrupted = self.record()
        self.replies.clear()
        self.invoke()
        self.assertEqual(self.calls, ['read review', 'create contract', 'read contract'])
        self.assertEqual(interrupted.get('review'), 'id-review')
        self.assertNotIn('review_no', interrupted)
        self.assertEqual(self.uploads, 1)
        self.assertEqual(self.record(), COMPLETE)

    def test_recovered_number_persisted_before_next_upload(self):
        rec = dict(auth='id-auth', auth_sn='no-auth', proj='id-proj')
        self.write('ledger', {'A': rec})
        self.upload_result = None
        self.invoke()
        self.assertEqual(self.calls, ['read proj'])
        self.assertEqual(self.uploads, 1)
        self.assertEqual(self.record(), dict(rec, proj_no='no-proj'))
        self.invoke()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.uploads, 1)

    def test_stop_is_local_to_one_contract(self):
        self.write('contracts', [self.contract, dict(self.contract, code='B')])
        self.write('ledger', {'A': {'auth': 'id-auth'},
                              'B': {k: v for k, v in COMPLETE.items() if not k.startswith('contract')}})
        self.replies['auth'] = {'status': 503}
        self.invoke()
        self.assertEqual(self.calls, ['read auth', 'create contract', 'read contract'])
        self.assertEqual(self.record(), {'auth': 'id-auth'})
        self.assertEqual(json.loads(self.ledger.read_text(encoding='utf-8'))['B'], COMPLETE)


    def test_lost_reply_then_invisible_then_unique_in_all_four_steps(self):
        for step, _, key in FORMS.values():
            with self.subTest(step=step):
                self.write('ledger', {})
                self.saved.clear()
                self.creates.clear()
                self.checkpoints.clear()
                self.create_replies = {step: {'status': 0, 'errorMsg': 'timeout'}}
                self.invoke()
                pending = self.record()
                self.assertEqual(pending['_pending']['step'], step)
                self.assertNotIn(step, pending)
                self.assertNotIn(key, pending)
                self.assertEqual(self.calls[-1], 'create ' + step)
                self.assertEqual(self.creates.count(step), 1)
                self.create_replies.clear()
                self.invisible = True
                self.invoke()
                self.assertEqual(self.exit_code, 1)
                self.assertEqual(self.calls, [])
                self.assertEqual(self.queries, [step])
                self.assertEqual(self.uploads, 0)
                self.assertEqual(self.record(), pending)
                self.invisible = False
                self.invoke()
                self.assertEqual(self.exit_code, 0)
                self.assertEqual(self.calls[0], 'read ' + step)
                self.assertEqual(self.creates, ['auth', 'proj', 'review', 'contract'])
                self.assertEqual(self.checkpoints, [[s] for s in self.creates])
                self.assertEqual(self.record(), COMPLETE)
                self.assertEqual(self.uploads, dict(auth=2, proj=2, review=1, contract=0)[step])
                self.invoke()
                self.assertFalse(self.queries)
                self.assertFalse(self.calls)

    def test_crash_after_commit_before_reply(self):
        self.create_replies['auth'] = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            self.invoke()
        self.assertEqual(self.record()['_pending']['step'], 'auth')
        self.create_replies.clear()
        self.invoke()
        self.assertEqual(self.creates, ['auth', 'proj', 'review', 'contract'])
        self.assertEqual(self.record(), COMPLETE)

    def test_ambiguous_responses_never_resend(self):
        for reply in (None, {}, {'status': 200, 'data': {}}, {'status': 200, 'data': {'id': ' '}},
                      {'status': 200, 'data': []}, {'status': 503, 'data': {'id': 'wrong'}}):
            with self.subTest(reply=reply):
                self.write('ledger', {})
                self.creates.clear()
                self.saved.clear()
                self.invisible = True
                self.create_replies['auth'] = reply
                self.invoke()
                self.invoke()
                self.assertEqual(self.creates, ['auth'])
                self.assertEqual(self.record()['_pending']['step'], 'auth')
                self.assertEqual(self.uploads, 0)

    def test_legacy_lookup_paginated_and_reconcile_only(self):
        self.invoke()
        self.write('ledger', {})
        self.pages['auth'] = [
            self.page([{'ID_': 'other', 'PROJ_NAME2_': 'unrelated'}], 2),
            self.page([{'ID_': 'id-auth', 'PROJ_NAME2_': 'offline'}], 2)]
        self.saved['auth']['PRESETS_AMOUNT2_'] = '1.00'
        self.invoke('--reconcile-only')
        self.assertEqual(self.queries, ['auth', 'auth', 'proj', 'review', 'contract'])
        self.assertEqual(self.calls, ['read auth', 'read proj', 'read review', 'read contract'])
        self.assertEqual(self.uploads, 0)
        self.assertEqual(self.record(), COMPLETE)

    def test_reconcile_only_does_not_create_when_absent(self):
        self.invoke('--reconcile-only')
        self.assertFalse(self.calls)
        self.assertEqual(self.queries, ['auth'])
        self.assertEqual(self.uploads, 0)

    def test_legacy_candidate_disappears_after_failed_detail_or_next_page(self):
        row = {'ID_': 'id-auth', 'PROJ_NAME2_': 'offline'}
        for pages in ([self.page([row], 1)], [self.page([row], 2), {'status': 503}]):
            with self.subTest(pages=pages):
                self.write('ledger', {})
                self.pages['auth'] = pages
                self.replies['auth'] = {'status': 503}
                self.invoke('--reconcile-only')
                self.assertEqual(self.exit_code, 1)
                self.pages.clear()
                self.invoke()
                self.assertEqual(self.exit_code, 1)
                self.assertEqual(self.queries, ['auth'])
                self.assertEqual(self.record()['_pending']['step'], 'auth')
                self.assertFalse(self.creates)
                self.assertEqual(self.uploads, 0)

    def test_bad_pending_marker_never_counts_as_complete(self):
        for marker in (None, {}, {'step': 'unknown'}, {'step': 'auth'}):
            with self.subTest(marker=marker):
                self.write('ledger', {'A': dict(COMPLETE, _pending=marker)})
                self.invoke()
                self.assertEqual(self.exit_code, 1)
                self.assertFalse(self.queries)
                self.assertFalse(self.calls)

    def test_unconfirmed_number_after_adoption(self):
        self.create_replies['auth'] = {'status': 0}
        self.invoke()
        self.replies['auth'] = {'status': 200, 'data': dict(self.saved['auth'], SN_='')}
        self.invoke()
        self.assertEqual(self.calls, ['read auth'])
        self.assertEqual(self.record(), {'auth': 'id-auth'})
        self.assertEqual(self.uploads, 0)
        self.invoke()
        self.assertFalse(self.queries)
        self.assertEqual(self.calls, ['read auth'])
        self.assertEqual(self.uploads, 0)

    def test_same_title_cannot_override_identity(self):
        self.create_replies['auth'] = {'status': 0}
        self.invoke()
        original = self.record()
        for replacement in (dict(UNIT_NAME_='other'), dict(PRESETS_AMOUNT2_='1.01'),
                            dict(ID_='other'), dict(DEADLINE_DATE_='2027-01-02'),
                            dict(CREATE_NAME_=None), dict(APPLY_UNIT_='other')):
            with self.subTest(replacement=replacement):
                self.replies['auth'] = {'status': 200, 'data': dict(self.saved['auth'], **replacement)}
                self.invoke()
                self.assertEqual(self.record(), original)
                self.assertEqual(self.calls, ['read auth'])
                self.assertEqual(self.uploads, 0)

    def test_project_must_match_authorization(self):
        self.create_replies['proj'] = {'status': 0}
        self.invoke()
        self.saved['proj']['BID_RESULT_ID_'] = 'another'
        self.invoke()
        self.assertEqual(self.calls, ['read proj'])
        self.assertEqual(self.uploads, 0)
        self.assertNotIn('proj', self.record())

    def test_pending_changed_input_is_blocked(self):
        self.create_replies['auth'] = {'status': 0}
        self.invoke()
        original = self.record()
        self.write('contracts', [dict(self.contract, amount=2)])
        self.invoke()
        self.assertFalse(self.calls)
        self.assertFalse(self.queries)
        self.assertEqual(self.record(), original)

    def test_duplicate_candidates_and_unsafe_pages_stop_before_upload(self):
        row = {'ID_': 'one', 'PROJ_NAME2_': 'offline'}
        other = dict(row, ID_='two')
        for pages in ([self.page([row, other], 2)],
                      [self.page([row], 2), self.page([other], 2)],
                      [self.page([row], 2), self.page([row], 2)],
                      [self.page([row], 2), self.page([], 2)],
                      [self.page([row], 2), self.page([], 1)],
                      [self.page([row], 2), {'status': 503}],
                      [self.page([{'id': 'x'}], 1)],
                      [self.page([{'PROJ_NAME2_': 'offline'}], 1)],
                      [self.page([dict(row, PROJ_NAME2_='A renamed')], 1)],
                      [None], [{'status': 403}], [{'status': 200, 'data': []}],
                      [{'status': 200, 'data': {'total': 0, 'wrong': []}}]):
            with self.subTest(pages=pages):
                self.write('ledger', {})
                self.pages['auth'] = pages
                self.assertIn('ERROR', self.invoke())
                self.assertFalse(self.calls)
                self.assertEqual(self.uploads, 0)

    def test_ledger_id_owned_by_another_contract(self):
        self.write('ledger', {'B': {'auth': 'id-auth'}})
        self.pages['auth'] = [self.page([{'ID_': 'id-auth', 'PROJ_NAME2_': 'offline'}], 1)]
        self.assertIn('ERROR', self.invoke())
        self.assertFalse(self.calls)
        self.assertEqual(self.uploads, 0)

    def test_404_on_create_is_never_retried(self):
        req = app.make_client(dict(host='https://offline.invalid', access_token='dummy', user={'uid': 'u'}))
        error = app.urllib.error.HTTPError('offline', 404, 'offline', {}, None)
        with patch.object(app.urllib.request, 'urlopen', side_effect=error) as url, \
                patch.object(app.time, 'sleep') as sleep:
            self.assertEqual(req('POST', '/api_v1/form/business', {})['status'], 404)
            self.assertEqual(url.call_count, 1)
            sleep.assert_not_called()

    def test_checkpoint_failure_prevents_post_and_preserves_ledger(self):
        self.write('ledger', {'A': {}})
        with patch.object(app.os, 'replace', side_effect=OSError('disk')):
            with self.assertRaises(OSError):
                self.invoke()
        self.assertEqual(self.record(), {})
        self.assertFalse(self.creates)

    def test_concurrent_writer_stops_before_request(self):
        with app.ledger_lock(str(self.ledger)):
            with self.assertRaises(SystemExit):
                self.invoke()
        self.assertFalse(self.queries)
        self.assertFalse(self.creates)

    def test_id_checkpoint_failure_keeps_pending_on_disk(self):
        replace = app.os.replace
        def replace_once(src, dest):
            if self.creates:
                raise OSError('disk full after save')
            return replace(src, dest)

        with patch.object(app.os, 'replace', side_effect=replace_once):
            with self.assertRaises(OSError):
                self.invoke()
        self.assertEqual(self.record()['_pending']['step'], 'auth')
        self.invoke()
        self.assertEqual(self.creates, ['auth', 'proj', 'review', 'contract'])
        self.assertEqual(self.record(), COMPLETE)

    def test_legacy_orphan_number_or_downstream_id_blocks_creation(self):
        for rec in ({'auth_sn': 'no-auth'}, {'proj': 'id-proj'}, {'auth': '  '}):
            with self.subTest(rec=rec):
                self.write('ledger', {'A': rec})
                self.invoke()
                self.assertEqual(self.exit_code, 1)
                self.assertFalse(self.calls)
                self.assertEqual(self.uploads, 0)
                self.assertEqual(self.record(), rec)

    def test_unknown_page_or_detail_while_pending_keeps_marker(self):
        self.create_replies['auth'] = {'status': 0}
        self.invoke()
        pending = self.record()
        self.pages['auth'] = [{'status': 200, 'data': {'list': []}}]
        self.invoke()
        self.assertEqual(self.record(), pending)
        self.assertFalse(self.calls)
        self.pages.clear()
        self.replies['auth'] = {'status': 503}
        self.invoke()
        self.assertEqual(self.calls, ['read auth'])
        self.assertEqual(self.record(), pending)
        self.assertEqual(self.uploads, 0)
        self.assertEqual(self.creates, ['auth'])

    def test_list_shapes_without_optional_api_id(self):
        row = {'id': 'r'}
        for payload in ({'data': [row], 'total': 1}, {'data': {'records': [row], 'total': 1}},
                        {'data': {'list': [row]}, 'total': 1}, {'rows': [row], 'total': 1}):
            with self.subTest(payload=payload):
                def request(method, path, body):
                    self.assertNotIn('apiId', body)
                    return dict(payload, status=200)
                fm = dict(formInfoId='info', formId='form')
                self.assertEqual(list(app.list_rows(request, 'fk', fm)), [('r', row)])


if __name__ == '__main__':
    unittest.main()
