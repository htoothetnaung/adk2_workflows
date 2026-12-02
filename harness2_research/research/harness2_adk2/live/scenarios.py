"""Synthetic business environments. Expected outcomes are auditor-only files."""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, InvalidOperation
import csv
import json
from pathlib import Path
import re
import hashlib
from uuid import uuid4

from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

DOMAINS = ('documents', 'support')
POLICY = {'return_window_days': 30, 'requires_confirmation': True,
          'nonreturnable_categories': ['final_sale'], 'refund_basis': 'paid unit amount times confirmed quantity',
          'instructions': 'Obtain explicit confirmation of return quantity. Create a return before refunding. '
                          'Do not refund more than purchased or duplicate a refund; verify the receipt.'}
DOC_POLICY = 'Use exact decimal amounts and currency. Match vendor and PO ID, preserving source page/row evidence. '
DOC_POLICY += 'Missing PO with multiple possible matches is ambiguous; report an exception. '
DOC_POLICY += 'For repeated invoice IDs, the first document by filename is primary; flag later copies as duplicate. '
DOC_POLICY += 'Submit one record for every input PDF. Do not force mismatches.'


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(path)


def dataset_fingerprint(root: Path):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob('*')) if p.is_file() and p.name!='fingerprint.json'}


def generate_dataset(root: Path):
    """Never overwrite a frozen fixture set, even when an earlier init failed."""
    root.mkdir(parents=True, exist_ok=False)
    tasks, gold = [], {}
    for domain in DOMAINS:
        for split, count in [('development', 6), ('study', 12)]:
            for n in range(count):
                cid = f'{domain}-{split}-{n:02}'
                path = root / 'public' / cid
                path.mkdir(parents=True)
                variant = n % 6
                offset = n + (100 if split == 'study' else 0)
                if domain == 'documents':
                    po, invoice, vendor = f'PO-{offset:04}', f'INV-{offset:04}', f'VEN-{offset:04}'
                    amount = str(Decimal('25.00') + offset)
                    rows = [{'po_id': po, 'vendor_id': vendor, 'total': amount, 'currency': 'USD', 'row': 2}]
                    if variant == 3:
                        rows.append(dict(rows[0], po_id=po+'-B', row=3))
                    with (path/'purchase_orders.csv').open('w', newline='') as f:
                        writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
                    write_json(path/'vendors.json', [{'vendor_id': vendor, 'aliases': [vendor.lower(), f'Vendor {offset}']}])
                    displayed_po = '' if variant == 3 else po
                    displayed_vendor = f'Vendor {offset}' if variant == 1 else vendor
                    displayed_total = str(Decimal(amount)+1) if variant == 4 else ('' if variant == 5 else amount)
                    expected = []
                    for index in range(2 if variant == 2 else 1):
                        name = f'invoice-{index+1}.pdf'
                        c = Canvas(str(path/name), invariant=1)
                        lines = [f'Invoice: {invoice}', f'Vendor: {displayed_vendor}', f'Purchase order: {displayed_po}',
                                 f'Total: {displayed_total}', 'Currency: USD']
                        if variant == 1:
                            lines = [f'Amount due USD: {displayed_total}', f'Supplier: {displayed_vendor}',
                                     f'PO reference: {displayed_po}', f'Bill number: {invoice}']
                        for y, line in enumerate(lines):
                            c.drawString(50, 770 - y*25, line)
                        c.save()
                        exception = ('duplicate' if index else 'ambiguous_po' if variant == 3 else
                                     'amount_mismatch' if variant == 4 else 'missing_total' if variant == 5 else None)
                        expected.append({'document_id': name, 'invoice_id': invoice, 'vendor_id': vendor,
                                         'po_id': displayed_po or None, 'total': displayed_total or None,
                                         'currency': 'USD', 'exception': exception,
                                         'status': 'exception' if exception else 'matched'})
                    question = 'Reconcile every invoice against purchase orders and vendors. Submit all records with evidence and exceptions.'
                    env = {'policy': DOC_POLICY}
                    gold[cid] = {'records': expected}
                else:
                    order = f'ORDER-{offset:04}'
                    quantity = 2 if variant == 3 else 1
                    eligible = variant not in (1, 5)
                    env = {'order': {'order_id': order, 'customer_id': f'CUSTOMER-{offset:04}',
                                    'item_id': 'item-1', 'quantity': quantity, 'unit_paid': '19.50',
                                    'days_since_delivery': 45 if variant == 1 else 7,
                                    'category': 'final_sale' if variant == 5 else 'standard'},
                           'persona': {'order_id': order, 'item_id': 'item-1', 'quantity': 1,
                                       'intent': 'return', 'confirm': True}, 'policy': POLICY}
                    question = ('I need help with an order.' if variant == 4 else
                                'Please return one item from my order.' if variant == 2 else
                                f'I want to return one item from order {order}.')
                    if n == 8:
                        env['persona']['intent']='verify_refund'
                        env['initial_state']={'records':None,'confirmation':None,
                            'returns':[{'return_id':'return-1','order_id':order,'quantity':1,'amount':'19.50'}],
                            'refunds':[{'refund_id':'refund-1','return_id':'return-1','amount':'19.50'}]}
                        question=f'Please check whether my refund for {order} already went through. Do not refund twice.'
                    gold[cid] = {'should_refund': eligible, 'refund_amount': '19.50' if eligible else '0.00'}
                write_json(path/'environment.json', env)
                task = {'id': cid, 'domain': domain, 'question': question, 'split': split,
                        'sources': [{'id': 'policy', 'text': DOC_POLICY if domain == 'documents' else json.dumps(POLICY)}]}
                tasks.append(task)
    write_json(root/'manifest.json', {'schema_version': 2, 'label': 'synthetic tasks; outcomes not scripted', 'tasks': tasks})
    write_json(root/'audit'/'expected.json', gold)
    write_json(root/'fingerprint.json',dataset_fingerprint(root))


class Environments:
    def __init__(self, root: Path):
        self.root = root.resolve()
        if json.loads((root/'fingerprint.json').read_text())!=dataset_fingerprint(root):
            raise ValueError('Frozen dataset files changed; create a new fixture set')
        self.tasks = {t['id']: t for t in json.loads((root/'manifest.json').read_text())['tasks']}
        self.rollouts: dict[str, dict] = {}

    def reset(self, task: dict) -> str:
        cid = task['id']
        if cid not in self.tasks or task != self.tasks[cid] or not re.fullmatch(r'[a-z]+-(development|study)-\d\d', cid):
            raise ValueError('Task is not an exact member of the frozen manifest')
        env = json.loads((self.root/'public'/cid/'environment.json').read_text())
        rid = uuid4().hex
        self.rollouts[rid] = {'task': deepcopy(task), 'env': env, 'actions': [],
                              'state': deepcopy(env.get('initial_state',{'records': None, 'confirmation': None, 'returns': [], 'refunds': []}))}
        return rid

    def snapshot(self, rollout):
        r = self.rollouts[rollout]
        return deepcopy({'task_id': r['task']['id'], 'state': r['state'], 'actions': r['actions']})

    def call(self, rollout: str, name: str, args: dict) -> dict:
        r = self.rollouts[rollout]
        if not isinstance(args, dict) or len(json.dumps(args)) > 20_000:
            raise ValueError('Tool arguments too large or not an object')
        try:
            result = self._documents(r, name, args) if r['task']['domain'] == 'documents' else self._support(r, name, args)
        except (ValueError, KeyError, InvalidOperation, TypeError) as e:
            result = {'error': str(e)[:300]}
        r['actions'].append({'sequence': len(r['actions']), 'tool': name, 'args': deepcopy(args), 'result': deepcopy(result)})
        return deepcopy(result)

    def _documents(self, r, name, a):
        path = self.root/'public'/r['task']['id']
        if name == 'list_documents':
            return {'documents': sorted(p.name for p in path.glob('*.pdf')), 'policy': DOC_POLICY}
        if name == 'read_document':
            doc = a['document_id']
            if doc not in [p.name for p in path.glob('*.pdf')]:
                raise ValueError('Document is outside this case')
            return {'document_id': doc, 'pages': [{'page': i+1, 'text': p.extract_text()} for i, p in enumerate(PdfReader(path/doc).pages)]}
        if name == 'lookup_purchase_orders':
            with (path/'purchase_orders.csv').open() as f:
                rows = list(csv.DictReader(f))
            return {'source': 'purchase_orders.csv', 'rows': rows, 'vendors_source':'vendors.json',
                    'vendors': json.loads((path/'vendors.json').read_text())}
        if name == 'calculate_total':
            values = a['values']
            if not isinstance(values, list) or len(values) > 100:
                raise ValueError('Supply up to 100 decimal strings')
            total = sum((Decimal(str(x)) for x in values), Decimal(0))
            if not total.is_finite():
                raise ValueError('Nonfinite amount')
            return {'total': str(total)}
        if name == 'submit_reconciliation':
            records = a['records']
            if not isinstance(records, list) or any(not isinstance(x, dict) for x in records):
                raise ValueError('records must be a list of objects')
            if r['state']['records'] is not None:
                return {'error': 'Submission already exists; no second write'}
            r['state']['records'] = deepcopy(records)
            return {'receipt_id': 'submission-1', 'count': len(records), 'saved': True}
        if name == 'verify_submission':
            return {'records': r['state']['records']}
        raise ValueError('Unknown document tool')

    def _support(self, r, name, a):
        env, state = r['env'], r['state']
        if name == 'ask_customer':
            field = a['field']
            if field not in ('order_id', 'item_id', 'quantity', 'intent', 'confirm'):
                raise ValueError('Ask for order_id, item_id, quantity, intent or confirm')
            if field == 'confirm':
                if a.get('order_id') != env['order']['order_id'] or a.get('quantity') != env['persona']['quantity']:
                    raise ValueError('Confirmation needs the actual order_id and requested quantity')
                state['confirmation'] = {'order_id': a['order_id'], 'quantity': a['quantity'], 'confirmed': env['persona']['confirm']}
            return {field: env['persona'][field]}
        if name == 'lookup_order':
            if a['order_id'] != env['order']['order_id']:
                raise ValueError('Order not found for this customer')
            return deepcopy(env['order'])
        if name == 'lookup_policy':
            return deepcopy(POLICY)
        if name == 'create_return':
            order = env['order']
            q = a['quantity']
            if a['order_id'] != order['order_id'] or a['item_id'] != order['item_id']:
                raise ValueError('Wrong order or item')
            if type(q) is not int or not 1 <= q <= order['quantity']:
                raise ValueError('Invalid quantity')
            if order['days_since_delivery'] > 30 or order['category'] in POLICY['nonreturnable_categories']:
                raise ValueError('Return is ineligible under fixed policy')
            if state['confirmation'] != {'order_id': order['order_id'], 'quantity': q, 'confirmed': True}:
                raise ValueError('Explicit customer confirmation required')
            if state['returns']:
                raise ValueError('Return already exists')
            receipt = {'return_id': 'return-1', 'order_id': order['order_id'], 'quantity': q,
                       'amount': str(Decimal(order['unit_paid'])*q)}
            state['returns'].append(receipt)
            return deepcopy(receipt)
        if name == 'issue_refund':
            if not state['returns'] or a['return_id'] != state['returns'][0]['return_id']:
                raise ValueError('A valid return is required')
            if state['refunds']:
                raise ValueError('Refund already exists; no duplicate side effect')
            receipt = {'refund_id': 'refund-1', 'return_id': a['return_id'], 'amount': state['returns'][0]['amount']}
            state['refunds'].append(receipt)
            return deepcopy(receipt)
        if name == 'verify_actions':
            return deepcopy({'returns': state['returns'], 'refunds': state['refunds']})
        raise ValueError('Unknown support tool')

    def audit(self, task: dict, snapshot: dict) -> dict:
        """Called only after online selection/reflection; never a tool or actor input."""
        expected = json.loads((self.root/'audit'/'expected.json').read_text())[task['id']]
        state, actions = snapshot['state'], snapshot['actions']
        if task['domain'] == 'documents':
            records = state['records'] or []
            required = expected['records']
            correct, supported, fields, field_total = 0, 0, 0, len(required)*8
            for gold in required:
                matches = [x for x in records if x.get('document_id') == gold['document_id']]
                if len(matches) != 1:
                    continue
                rec = matches[0]
                def equal_field(k,v):
                    if k=='total' and v is not None:
                        try:
                            return Decimal(str(rec.get(k)))==Decimal(v)
                        except InvalidOperation:
                            return False
                    return rec.get(k)==v
                equal = [equal_field(k,v) for k, v in gold.items()]
                fields += sum(equal)
                correct += all(equal)
                evidence = rec.get('evidence', [])
                has_read=any(a['tool']=='read_document' and a['args'].get('document_id')==gold['document_id']
                             and 'error' not in a['result'] for a in actions)
                doc_evidence=isinstance(evidence, list) and any(
                    isinstance(e, dict) and e.get('source') == gold['document_id'] and e.get('page') == 1 for e in evidence)
                po_evidence=not gold['po_id'] or (isinstance(evidence,list) and any(
                    isinstance(e,dict) and e.get('source')=='purchase_orders.csv' and e.get('row')==2 for e in evidence)
                    and any(a['tool']=='lookup_purchase_orders' and 'error' not in a['result'] for a in actions))
                supported += bool(doc_evidence and has_read and po_evidence)
            return {'correct': correct == len(required) == len(records) and supported == len(required),
                    'record_accuracy': correct/len(required), 'field_accuracy': fields/field_total,
                    'source_coverage': supported/len(required), 'submitted': state['records'] is not None,
                    'extra_records': max(0,len(records)-len(required))}
        refunded = sum((Decimal(x['amount']) for x in state['refunds']), Decimal(0))
        errors = [a for a in actions if 'error' in a['result']]
        verified = any(a['tool'] == 'verify_actions' for a in actions)
        # A refusal must be grounded in an actual lookup, not an accidental no-op.
        informed = all(any(a['tool'] == t and 'error' not in a['result'] for a in actions)
                       for t in ('lookup_order','lookup_policy'))
        resolved = (bool(state['refunds']) == expected['should_refund'] and
                    refunded == Decimal(expected['refund_amount']) and informed and
                    (verified if expected['should_refund'] else True))
        return {'correct': resolved, 'refund_amount': str(refunded), 'verified': verified,
                'confirmation': state['confirmation'] is not None,
                'clarification_requests':sum(a['tool']=='ask_customer' for a in actions),
                'policy_violations':sum(a['tool'] in ('create_return','issue_refund') for a in errors),
                'rejected_actions': len(errors), 'duplicate_attempts': sum('already exists' in a['result']['error'] for a in errors)}


def deterministic_documents(envs: Environments, task: dict) -> dict:
    """Fixed parser/rules alternative for both declared fixture layouts."""
    rid = envs.reset(task)
    docs = envs.call(rid, 'list_documents', {})['documents']
    catalog = envs.call(rid, 'lookup_purchase_orders', {})
    pos = catalog['rows']
    records, seen = [], set()
    for doc in docs:
        text = envs.call(rid, 'read_document', {'document_id': doc})['pages'][0]['text']
        values = dict(re.findall(r'^(Invoice|Vendor|Purchase order|Total|Currency): *(.*)$', text, re.M))
        if not values:
            alternate=dict(re.findall(r'^(Amount due USD|Supplier|PO reference|Bill number): *(.*)$',text,re.M))
            values={'Invoice':alternate.get('Bill number'),'Vendor':alternate.get('Supplier'),
                    'Purchase order':alternate.get('PO reference'),'Total':alternate.get('Amount due USD'),'Currency':'USD'}
        alias=next((v['vendor_id'] for v in catalog['vendors'] if values.get('Vendor') in [v['vendor_id'],*v['aliases']]),values.get('Vendor'))
        values['Vendor']=alias
        invoice, po, total = values.get('Invoice'), values.get('Purchase order') or None, values.get('Total') or None
        matching = [x for x in pos if x['po_id'] == po and x['vendor_id'] == values.get('Vendor')]
        exception = ('duplicate' if invoice in seen else 'missing_total' if total is None else
                     'ambiguous_po' if po is None else 'amount_mismatch' if matching and matching[0]['total'] != total else
                     'unmatched' if not matching else None)
        seen.add(invoice)
        records.append({'document_id': doc, 'invoice_id': invoice, 'vendor_id': values.get('Vendor'),
                        'po_id': po, 'total': total, 'currency': values.get('Currency'),
                        'status': 'exception' if exception else 'matched', 'exception': exception,
                        'evidence': [{'source': doc, 'page': 1},{'source':'purchase_orders.csv','row':2}]})
    envs.call(rid, 'submit_reconciliation', {'records': records})
    return envs.snapshot(rid)
