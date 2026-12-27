"""
getMyExams Lambda Function
===========================
Triggered by: API Gateway GET /my-exams
Auth        : Cognito JWT (API Gateway Cognito Authorizer)
Purpose     : Return the list of exams matching the logged-in student's course & semester.

Environment Variables:
  EXAMS_TABLE    – DynamoDB Exams table name
  STUDENTS_TABLE – DynamoDB Students table name
  AWS_REGION     – AWS region
"""

import json
import os

import boto3
from boto3.dynamodb.conditions import Attr

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
from utils import build_response, get_claims, log

# ── AWS clients ───────────────────────────────────────────────────────────────
REGION       = os.environ.get('AWS_REGION', 'us-east-1')
EXAMS_TABLE  = os.environ.get('EXAMS_TABLE', 'Exams')
STUDENTS_TABLE = os.environ.get('STUDENTS_TABLE', 'Students')

dynamodb     = boto3.resource('dynamodb', region_name=REGION)
exams_table  = dynamodb.Table(EXAMS_TABLE)
students_table = dynamodb.Table(STUDENTS_TABLE)


def lambda_handler(event, context):
    # Handle CORS pre-flight
    if event.get('httpMethod') == 'OPTIONS':
        return build_response(200, {'message': 'OK'})

    claims = get_claims(event)
    if not claims:
        log('WARN', 'No Cognito claims found in request')
        return build_response(401, {'error': 'Unauthorized – missing authentication token.'})

    student_id = claims.get('sub', '')
    log('INFO', 'getMyExams invoked', studentId=student_id)

    # ── Get student profile from DynamoDB ────────────────────────────────────
    # The Cognito custom attributes should carry course and semester.
    # We use them directly from claims, falling back to a DynamoDB lookup.
    course   = claims.get('custom:course', '').strip()
    semester_str = claims.get('custom:semester', '').strip()

    if not course or not semester_str:
        # Fallback: look up the student record by sub (studentId stored at registration)
        try:
            resp = students_table.get_item(Key={'studentId': student_id})
            student = resp.get('Item', {})
            course   = student.get('course', '')
            semester_str = str(student.get('semester', ''))
        except Exception as exc:
            log('ERROR', 'DynamoDB get_item failed for student', studentId=student_id, error=str(exc))
            return build_response(500, {'error': 'Failed to retrieve your student profile.'})

    if not course or not semester_str:
        return build_response(400, {'error': 'Student profile incomplete – course or semester missing.'})

    try:
        semester = int(semester_str)
    except ValueError:
        return build_response(400, {'error': f'Invalid semester value: {semester_str}'})

    # ── Keep the Students table in sync so reminder emails can find this student ──
    _upsert_student(student_id, claims, course, semester)

    # ── Scan Exams table with a filter ───────────────────────────────────────
    # For production with large datasets, add a GSI on (course, semester).
    try:
        response = exams_table.scan(
            FilterExpression=(
                Attr('course').eq(course) &
                Attr('semester').eq(semester) &
                Attr('status').ne('cancelled')
            )
        )
        exams = response.get('Items', [])

        # Handle DynamoDB pagination
        while 'LastEvaluatedKey' in response:
            response = exams_table.scan(
                FilterExpression=(
                    Attr('course').eq(course) &
                    Attr('semester').eq(semester) &
                    Attr('status').ne('cancelled')
                ),
                ExclusiveStartKey=response['LastEvaluatedKey'],
            )
            exams.extend(response.get('Items', []))

    except Exception as exc:
        log('ERROR', 'DynamoDB scan failed', error=str(exc))
        return build_response(500, {'error': 'Failed to retrieve exams.'})

    # ── Sort by date then startTime ───────────────────────────────────────────
    exams.sort(key=lambda e: (e.get('date', ''), e.get('startTime', '')))

    log('INFO', 'Returning exams', count=len(exams), course=course, semester=semester)
    return build_response(200, {
        'exams': exams,
        'count': len(exams),
        'course': course,
        'semester': semester,
    })


def _upsert_student(student_id: str, claims: dict, course: str, semester: int):
    """
    Save/refresh this student's profile in the Students table.
    sendReminders and updateExam read emails from this table, and registration
    only writes to Cognito, so every dashboard load keeps it up to date.
    """
    email = (claims.get('email') or '').strip()
    if not student_id or not email:
        return
    try:
        students_table.put_item(Item={
            'studentId':  student_id,
            'name':       claims.get('name') or 'Student',
            'email':      email,
            'course':     course,
            'semester':   semester,
            'rollNumber': claims.get('custom:rollNumber', ''),
        })
    except Exception as exc:  # never block the dashboard because of this
        log('WARN', 'Could not sync student profile', studentId=student_id, error=str(exc))
