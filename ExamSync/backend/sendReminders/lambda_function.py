"""
sendReminders Lambda Function
==============================
Triggered by: Amazon EventBridge – rate(10 minutes)
Purpose     : Scan all upcoming exams, send 1-day and 1-hour reminder emails
              via Amazon SES, and update the reminder flags to prevent duplicates.

Environment Variables:
  EXAMS_TABLE    – DynamoDB Exams table name
  STUDENTS_TABLE – DynamoDB Students table name
  SES_SENDER     – Verified SES sender email
  AWS_REGION     – AWS region

Time Zone Note:
  Exam times in DynamoDB are stored as IST (UTC+5:30).
  All datetime comparisons are done in UTC.
"""

import os
import time as time_module
from datetime import datetime, timezone, timedelta

import boto3
from boto3.dynamodb.conditions import Attr

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
from utils import build_response, get_exam_datetime_utc, now_utc, log
from email_templates import reminder_1day, reminder_1hour

# ── AWS clients ───────────────────────────────────────────────────────────────
REGION         = os.environ.get('AWS_REGION', 'us-east-1')
EXAMS_TABLE    = os.environ.get('EXAMS_TABLE', 'Exams')
STUDENTS_TABLE = os.environ.get('STUDENTS_TABLE', 'Students')
SES_SENDER     = os.environ.get('SES_SENDER', 'noreply@examreminder.com')

dynamodb       = boto3.resource('dynamodb', region_name=REGION)
exams_table    = dynamodb.Table(EXAMS_TABLE)
students_table = dynamodb.Table(STUDENTS_TABLE)
ses            = boto3.client('ses', region_name=REGION)

# Reminder windows (in minutes from exam start)
WINDOW_1DAY_MIN  = 23 * 60   # 23 hours
WINDOW_1DAY_MAX  = 25 * 60   # 25 hours
WINDOW_1HOUR_MIN = 55         # 55 minutes
WINDOW_1HOUR_MAX = 75         # 75 minutes


def lambda_handler(event, context):
    now = now_utc()
    log('INFO', 'sendReminders triggered', utc_time=now.isoformat())

    summary = {
        'reminders_1day':  0,
        'reminders_1hour': 0,
        'errors': [],
        'checked_exams': 0,
    }

    # ── Fetch all active exams ────────────────────────────────────────────────
    try:
        resp = exams_table.scan(
            FilterExpression=Attr('status').is_in(['scheduled', 'rescheduled'])
        )
        exams = resp.get('Items', [])
        while 'LastEvaluatedKey' in resp:
            resp = exams_table.scan(
                FilterExpression=Attr('status').is_in(['scheduled', 'rescheduled']),
                ExclusiveStartKey=resp['LastEvaluatedKey'],
            )
            exams.extend(resp.get('Items', []))
    except Exception as exc:
        log('ERROR', 'Failed to scan Exams table', error=str(exc))
        return {'statusCode': 500, 'body': str(exc)}

    summary['checked_exams'] = len(exams)
    log('INFO', f'Checking {len(exams)} active exams for reminders')

    for exam in exams:
        exam_id = exam.get('examId', '')
        date_str = exam.get('date', '')
        time_str = exam.get('startTime', '')

        if not date_str or not time_str:
            continue

        try:
            exam_utc = get_exam_datetime_utc(date_str, time_str)
        except Exception as exc:
            log('WARN', 'Could not parse exam datetime', examId=exam_id, error=str(exc))
            continue

        minutes_until = (exam_utc - now).total_seconds() / 60

        # ── 1-Day Reminder ────────────────────────────────────────────────────
        if WINDOW_1DAY_MIN <= minutes_until <= WINDOW_1DAY_MAX and not exam.get('reminded1Day'):
            sent = _send_reminder_to_students(exam, '1day')
            if sent >= 0:
                _mark_reminded(exam_id, '1day')
                summary['reminders_1day'] += sent
                log('INFO', '1-day reminders sent', examId=exam_id, count=sent)

        # ── 1-Hour Reminder ───────────────────────────────────────────────────
        elif WINDOW_1HOUR_MIN <= minutes_until <= WINDOW_1HOUR_MAX and not exam.get('reminded1Hour'):
            sent = _send_reminder_to_students(exam, '1hour')
            if sent >= 0:
                _mark_reminded(exam_id, '1hour')
                summary['reminders_1hour'] += sent
                log('INFO', '1-hour reminders sent', examId=exam_id, count=sent)

    log('INFO', 'sendReminders complete', summary=summary)
    return {'statusCode': 200, 'body': str(summary)}


def _get_students_for_exam(exam: dict) -> list[dict]:
    """Return all students matching the exam's course and semester."""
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
        return students
    except Exception as exc:
        log('ERROR', 'Failed to scan students', examId=exam.get('examId'), error=str(exc))
        return []


def _send_reminder_to_students(exam: dict, reminder_type: str) -> int:
    """Send reminder emails. Returns number of emails sent, or -1 on error."""
    students = _get_students_for_exam(exam)
    if not students:
        log('INFO', 'No students found for exam', examId=exam.get('examId'))
        return 0

    sent_count = 0
    for student in students:
        email = student.get('email', '').strip()
        name  = student.get('name', 'Student')
        if not email:
            continue

        if reminder_type == '1day':
            html_body     = reminder_1day(name, exam['subject'], exam['date'], exam['startTime'], exam['venue'])
            subject_line  = f"📚 Reminder: {exam['subject']} exam tomorrow!"
        else:
            html_body     = reminder_1hour(name, exam['subject'], exam['date'], exam['startTime'], exam['venue'])
            subject_line  = f"⏰ URGENT: {exam['subject']} exam in 1 hour!"

        try:
            ses.send_email(
                Source=SES_SENDER,
                Destination={'ToAddresses': [email]},
                Message={
                    'Subject': {'Data': subject_line, 'Charset': 'UTF-8'},
                    'Body':    {'Html': {'Data': html_body, 'Charset': 'UTF-8'}},
                },
            )
            sent_count += 1
            log('INFO', 'Reminder sent', type=reminder_type, to=email, examId=exam.get('examId'))
        except Exception as exc:
            log('ERROR', 'SES send_email failed', to=email, examId=exam.get('examId'), error=str(exc))

        # Brief pause to respect SES rate limits (default sandbox: 1/sec)
        time_module.sleep(0.12)

    return sent_count


def _mark_reminded(exam_id: str, reminder_type: str):
    """Set reminded1Day or reminded1Hour to True in DynamoDB."""
    field = 'reminded1Day' if reminder_type == '1day' else 'reminded1Hour'
    try:
        exams_table.update_item(
            Key={'examId': exam_id},
            UpdateExpression=f'SET {field} = :true',
            ExpressionAttributeValues={':true': True},
        )
    except Exception as exc:
        log('ERROR', 'Failed to mark reminder flag', examId=exam_id, field=field, error=str(exc))
