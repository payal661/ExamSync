"""Offline tests for the ExamSync Lambdas (AWS is simulated, no account needed).
Run:  python3 tests/test_backend.py
"""
import csv, importlib.util, io, json, os, sys, types, uuid
REAL_OUT = sys.stdout
sys.stdout = open(os.devnull, 'w')   # silence Lambda structured logs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, 'backend')

# ── Fake AWS ────────────────────────────────────────────────────────────────
class ClientError(Exception):
    def __init__(self, code):
        self.response = {'Error': {'Code': code}}

class Attr:
    def __init__(self, name, op=None, val=None, l=None, r=None):
        self.name, self.op, self.val, self.l, self.r = name, op, val, l, r
    def eq(self, v): return Attr(self.name, 'eq', v)
    def ne(self, v): return Attr(self.name, 'ne', v)
    def is_in(self, v): return Attr(self.name, 'in', v)
    def __and__(self, o): return Attr(None, 'and', l=self, r=o)
    def test(self, item):
        if self.op == 'and': return self.l.test(item) and self.r.test(item)
        v = item.get(self.name)
        if self.op == 'eq': return v == self.val
        if self.op == 'ne': return v != self.val
        return v in (self.val or [])

class Table:
    def __init__(self): self.items = {}; self.key = None
    def put_item(self, Item, ConditionExpression=None):
        k = Item[self.key]
        if ConditionExpression and k in self.items: raise ClientError('ConditionalCheckFailedException')
        self.items[k] = dict(Item)
    def get_item(self, Key): return {'Item': self.items.get(Key[self.key])}
    def scan(self, FilterExpression=None, **kw):
        return {'Items': [dict(i) for i in self.items.values() if not FilterExpression or FilterExpression.test(i)]}
    def update_item(self, Key, UpdateExpression, ExpressionAttributeValues, ExpressionAttributeNames=None, **kw):
        item = self.items[Key[self.key]]
        names = ExpressionAttributeNames or {}
        for part in UpdateExpression[4:].split(', '):
            lhs, rhs = [x.strip() for x in part.split('=')]
            item[names.get(lhs, lhs)] = ExpressionAttributeValues[rhs]
        return {'Attributes': dict(item)}

TABLES = {'Exams': Table(), 'Students': Table()}
TABLES['Exams'].key = 'examId'; TABLES['Students'].key = 'studentId'
SENT, S3_OBJECTS = [], {}

class FakeSES:
    def send_email(self, **kw): SENT.append(kw['Destination']['ToAddresses'][0])
class FakeS3:
    def get_object(self, Bucket, Key):
        return {'Body': io.BytesIO(S3_OBJECTS[Key])}
    def generate_presigned_url(self, *a, **k): return 'https://signed.example'
class FakeDDB:
    def Table(self, n): return TABLES[n]

boto3 = types.ModuleType('boto3')
boto3.resource = lambda *a, **k: FakeDDB()
boto3.client = lambda name, *a, **k: FakeSES() if name == 'ses' else FakeS3()
conds = types.ModuleType('boto3.dynamodb.conditions'); conds.Attr = lambda n: Attr(n)
bc = types.ModuleType('botocore'); bce = types.ModuleType('botocore.exceptions'); bce.ClientError = ClientError
bcc = types.ModuleType('botocore.config'); bcc.Config = lambda **k: None
sys.modules.update({'boto3': boto3, 'boto3.dynamodb': types.ModuleType('boto3.dynamodb'),
                    'boto3.dynamodb.conditions': conds, 'botocore': bc,
                    'botocore.exceptions': bce, 'botocore.config': bcc})
os.environ.update(SES_SENDER='sender@example.com', UPLOADS_BUCKET='bucket')

def load(fn):
    # emulate the Lambda zip: handler + shared files in the same folder
    for m in ('utils', 'email_templates'): sys.modules.pop(m, None)
    sys.path[:0] = [os.path.join(BACKEND, 'shared')]
    spec = importlib.util.spec_from_file_location(f'fn_{fn}', os.path.join(BACKEND, fn, 'lambda_function.py'))
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod

def ev(claims, **kw): return {'requestContext': {'authorizer': {'claims': claims}}, **kw}
ADMIN = {'email': 'a@x.com', 'cognito:groups': ['admin']}
passed = 0
def check(name, cond):
    global passed
    print(('PASS' if cond else 'FAIL'), name, file=REAL_OUT)
    assert cond, name
    passed += 1

# ── uploadTimetable ─────────────────────────────────────────────────────────
up = load('uploadTimetable')
csv_bytes = open(os.path.join(ROOT, 'sample-data', 'timetable.csv'), 'rb').read()
S3_OBJECTS['uploads/1/timetable.csv'] = csv_bytes
rec = {'Records': [{'s3': {'bucket': {'name': 'bucket'}, 'object': {'key': 'uploads/1/timetable.csv'}}}]}
n_rows = len(list(csv.DictReader(io.StringIO(csv_bytes.decode()))))
r1 = json.loads(up.lambda_handler(rec, None)['body'])
check(f'upload saves all {n_rows} exams', r1['details']['processed'] == n_rows and len(TABLES['Exams'].items) == n_rows)
r2 = json.loads(up.lambda_handler(rec, None)['body'])
check('re-uploading same CSV creates no duplicates', r2['details']['duplicates'] == n_rows and len(TABLES['Exams'].items) == n_rows)

bca5 = sum(1 for r in csv.DictReader(io.StringIO(csv_bytes.decode())) if r['course'] == 'BCA' and r['semester'] == '5')
# ── getMyExams (also fills Students) ────────────────────────────────────────
gm = load('getMyExams')
student = {'sub': 'sub-123', 'email': 'stu@x.com', 'name': 'Stu Dent', 'custom:course': 'BCA', 'custom:semester': '5', 'custom:rollNumber': 'R1'}
resp = gm.lambda_handler(ev(student), None); body = json.loads(resp['body'])
check('getMyExams returns only BCA sem 5 exams', resp['statusCode'] == 200 and body['count'] == bca5 and all(e['course'] == 'BCA' and e['semester'] == 5 for e in body['exams']))
check('getMyExams saves student profile for reminders', TABLES['Students'].items['sub-123']['email'] == 'stu@x.com' and TABLES['Students'].items['sub-123']['semester'] == 5)
check('getMyExams rejects missing token', gm.lambda_handler({}, None)['statusCode'] == 401)

# ── getAllExams / auth ──────────────────────────────────────────────────────
ga = load('getAllExams')
check('getAllExams works for admin', json.loads(ga.lambda_handler(ev(ADMIN), None)['body'])['count'] == n_rows)
check('getAllExams blocks students', ga.lambda_handler(ev(student), None)['statusCode'] == 403)

# ── updateExam ──────────────────────────────────────────────────────────────
ue = load('updateExam')
exam = next(e for e in TABLES['Exams'].items.values() if e['course'] == 'BCA' and e['semester'] == 5)
def put(body, who=ADMIN): return ue.lambda_handler(ev(who, pathParameters={'examId': exam['examId']}, body=json.dumps(body)), None)
r = put({'subject': exam['subject'], 'date': '2026-12-20', 'startTime': '11:00', 'venue': 'Hall Z', 'status': 'scheduled'})
b = json.loads(r['body'])
check('changing date auto-marks exam rescheduled', b['exam']['status'] == 'rescheduled')
check('reschedule emails the matching student', b['notifications'] == {'sent': 1, 'failed': 0} and SENT == ['stu@x.com'])
put({'subject': exam['subject'], 'date': '2026-12-20', 'startTime': '11:00', 'venue': 'Hall Z', 'status': 'rescheduled'})
check('saving without changes sends no extra email', len(SENT) == 1)
r = put({'status': 'cancelled'}); b = json.loads(r['body'])
check('cancelling emails students', b['exam']['status'] == 'cancelled' and len(SENT) == 2)
put({'status': 'cancelled'})
check('cancelling twice does not email again', len(SENT) == 2)
check('updateExam blocks students', put({'status': 'cancelled'}, student)['statusCode'] == 403)
check('updateExam validates date', put({'date': 'bad'})['statusCode'] == 400)

# ── getUploadUrl ────────────────────────────────────────────────────────────
gu = load('getUploadUrl')
b = json.loads(gu.lambda_handler(ev(ADMIN), None)['body'])
check('getUploadUrl returns uploads/<id>/timetable.csv key', b['key'].startswith('uploads/') and b['key'].endswith('/timetable.csv'))
check('getUploadUrl blocks students', gu.lambda_handler(ev(student), None)['statusCode'] == 403)

# ── autoConfirmUser ─────────────────────────────────────────────────────────
ac = load('autoConfirmUser')
out = ac.lambda_handler({'response': {}}, None)
check('autoConfirmUser confirms + verifies', out['response'] == {'autoConfirmUser': True, 'autoVerifyEmail': True})

# ── sendReminders ───────────────────────────────────────────────────────────
from datetime import datetime, timedelta, timezone
sr = load('sendReminders')
sr.time_module.sleep = lambda s: None
ist = timezone(timedelta(hours=5, minutes=30))
soon = datetime.now(ist) + timedelta(hours=24)
tid = 'reminder-test'
TABLES['Exams'].items[tid] = {'examId': tid, 'subject': 'Test Subject', 'course': 'BCA', 'semester': 5,
    'date': soon.strftime('%Y-%m-%d'), 'startTime': soon.strftime('%H:%M'), 'venue': 'Hall 1', 'status': 'scheduled'}
before = len(SENT)
sr.lambda_handler({}, None)
check('sendReminders sends the 1-day reminder', len(SENT) == before + 1 and TABLES['Exams'].items[tid]['reminded1Day'] is True)
sr.lambda_handler({}, None)
check('sendReminders does not send it twice', len(SENT) == before + 1)

print(f'\nAll {passed} checks passed.', file=REAL_OUT)
