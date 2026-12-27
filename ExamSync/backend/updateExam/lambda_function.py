"""
updateExam Lambda Function
===========================
Triggered by: API Gateway PUT /exams/{examId}
Auth        : Admin only (Cognito JWT)
Purpose     : Update an exam's details or cancel it, then notify affected students.

Environment Variables:
  EXAMS_TABLE    – DynamoDB Exams table name
  STUDENTS_TABLE – DynamoDB Students table name
  SES_SENDER     – Verified SES sender email
  AWS_REGION     – AWS region
"""

import json
import os
from datetime import datetime, timezone

import boto3
from boto3.dynamodb.conditions import Attr

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
from utils import build_response, get_claims, verify_admin, validate_date, validate_time, log
from email_templates import reschedule_notification

# ── AWS clients ───────────────────────────────────────────────────────────────
REGION         = os.environ.get('AWS_REGION', 'us-east-1')
EXAMS_TABLE    = os.environ.get('EXAMS_TABLE', 'Exams')
STUDENTS_TABLE = os.environ.get('STUDENTS_TABLE', 'Students')
SES_SENDER     = os.environ.get('SES_SENDER', 'noreply@examreminder.com')

dynamodb       = boto3.resource('dynamodb', region_name=REGION)
exams_table    = dynamodb.Table(EXAMS_TABLE)
students_table = dynamodb.Table(STUDENTS_TABLE)
ses            = boto3.client('ses', region_name=REGION)

ALLOWED_STATUSES = {'scheduled', 'rescheduled', 'cancelled'}
UPDATABLE_FIELDS = {'subject', 'date', 'startTime', 'venue', 'status'}


def lambda_handler(event, context):
    if event.get('httpMethod') == 'OPTIONS':
        return build_response(200, {'message': 'OK'})

    # ── Auth ─────────────────────────────────────────────────────────────────
    claims = get_claims(event)
    if not claims or not verify_admin(claims):
        return build_response(403, {'error': 'Forbidden – admin access required.'})

    exam_id = (event.get('pathParameters') or {}).get('examId', '').strip()
    if not exam_id:
        return build_response(400, {'error': 'Missing examId path parameter.'})

    # ── Parse body ────────────────────────────────────────────────────────────
    try:
        body = json.loads(event.get('body') or '{}')
    except json.JSONDecodeError:
        return build_response(400, {'error': 'Invalid JSON body.'})

    update_fields = {k: v for k, v in body.items() if k in UPDATABLE_FIELDS}
    if not update_fields:
        return build_response(400, {'error': f'No valid fields to update. Allowed: {UPDATABLE_FIELDS}'})

    # ── Validate fields ───────────────────────────────────────────────────────
    errors = _validate_update(update_fields)
    if errors:
        return build_response(400, {'errors': errors})

    # ── Fetch existing exam ───────────────────────────────────────────────────
    try:
        existing = exams_table.get_item(Key={'examId': exam_id}).get('Item')
    except Exception as exc:
        log('ERROR', 'get_item failed', examId=exam_id, error=str(exc))
        return build_response(500, {'error': 'Failed to fetch exam.'})

    if not existing:
        return build_response(404, {'error': f'Exam not found: {exam_id}'})

    log('INFO', 'updateExam', examId=exam_id, updates=update_fields, admin=claims.get('email', ''))

    # ── Decide the resulting status ───────────────────────────────────────────
    old_status = existing.get('status', 'scheduled')
    schedule_changed = any(
        k in update_fields and update_fields[k] != existing.get(k)
        for k in ('date', 'startTime', 'venue')
    )
    new_status = update_fields.get('status', old_status)
    # Changing date/time/venue of a live exam makes it "rescheduled" automatically
    if schedule_changed and new_status in ('scheduled', 'rescheduled'):
        new_status = 'rescheduled'
        update_fields['status'] = 'rescheduled'

    # ── Build UpdateExpression ────────────────────────────────────────────────
    update_fields['updatedAt'] = datetime.now(timezone.utc).isoformat()

    # Reset reminder flags if rescheduled so students get fresh reminders
    if new_status == 'rescheduled':
        update_fields['reminded1Day']  = False
        update_fields['reminded1Hour'] = False

    expr_parts, names, values = [], {}, {}
    for i, (field, val) in enumerate(update_fields.items()):
        placeholder_name  = f'#f{i}'
        placeholder_value = f':v{i}'
        expr_parts.append(f'{placeholder_name} = {placeholder_value}')
        names[placeholder_name]  = field
        values[placeholder_value] = val

    update_expr = 'SET ' + ', '.join(expr_parts)

    try:
        result = exams_table.update_item(
            Key={'examId': exam_id},
            UpdateExpression=update_expr,
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ReturnValues='ALL_NEW',
        )
        updated_exam = result.get('Attributes', {})
    except Exception as exc:
        log('ERROR', 'update_item failed', examId=exam_id, error=str(exc))
        return build_response(500, {'error': 'Failed to update exam.'})

    # ── Notify affected students ──────────────────────────────────────────────
    should_notify = (
        (new_status == 'cancelled' and old_status != 'cancelled') or
        (new_status == 'rescheduled' and (schedule_changed or old_status != 'rescheduled'))
    )
    notifications = {'sent': 0, 'failed': 0}
    if should_notify:
        notifications = _notify_students(updated_exam, new_status)

    return build_response(200, {
        'message': f'Exam {exam_id} updated successfully.',
        'exam': updated_exam,
        'notifications': notifications,
    })


def _validate_update(fields: dict) -> list[str]:
    errors = []
    if 'status' in fields and fields['status'] not in ALLOWED_STATUSES:
        errors.append(f'status must be one of {ALLOWED_STATUSES}.')
    if 'date' in fields and not validate_date(fields['date']):
        errors.append('date must be in YYYY-MM-DD format.')
    if 'startTime' in fields and not validate_time(fields['startTime']):
        errors.append('startTime must be in HH:MM format.')
    return errors


def _notify_students(exam: dict, status: str) -> dict:
    """Scan the Students table and email all matching students. Returns counts."""
    sent = failed = 0
    course   = exam.get('course', '')
    semester = int(exam.get('semester', 0))

    try:
        resp = students_table.scan(
            FilterExpression=Attr('course').eq(course) & Attr('semester').eq(semester)
        )
        students = resp.get('Items', [])
        while 'LastEvaluatedKey' in resp:
            resp = students_table.scan(
                FilterExpression=Attr('course').eq(course) & Attr('semester').eq(semester),
                ExclusiveStartKey=resp['LastEvaluatedKey'],
            )
            students.extend(resp.get('Items', []))
    except Exception as exc:
        log('ERROR', '_notify_students scan failed', error=str(exc))
        return {'sent': 0, 'failed': 0}

    subject_line = f"{'❌' if status == 'cancelled' else '🔄'} Exam {status.title()}: {exam.get('subject')}"

    for student in students:
        email = student.get('email', '').strip()
        name  = student.get('name', 'Student')
        if not email:
            continue

        html_body = reschedule_notification(
            name      = name,
            subject   = exam.get('subject', ''),
            new_date  = exam.get('date', ''),
            new_time  = exam.get('startTime', ''),
            new_venue = exam.get('venue', ''),
            status    = status,
        )

        try:
            ses.send_email(
                Source=SES_SENDER,
                Destination={'ToAddresses': [email]},
                Message={
                    'Subject': {'Data': subject_line, 'Charset': 'UTF-8'},
                    'Body': {'Html': {'Data': html_body, 'Charset': 'UTF-8'}},
                },
            )
            sent += 1
            log('INFO', 'Notification sent', to=email, examId=exam.get('examId'), status=status)
        except Exception as exc:
            failed += 1
            log('ERROR', 'SES send failed', to=email, error=str(exc))

    return {'sent': sent, 'failed': failed}
