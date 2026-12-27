"""
uploadTimetable Lambda Function
================================
Triggered by: S3 PutObject event (CSV file uploaded to the uploads bucket)
Purpose     : Parse and validate the CSV, then store each exam in DynamoDB.

Environment Variables:
  EXAMS_TABLE    – DynamoDB table name for Exams (default: Exams)
  STUDENTS_TABLE – DynamoDB table name for Students (default: Students)
  UPLOADS_BUCKET – S3 bucket name for uploads (default: exam-reminder-uploads)
  AWS_REGION     – AWS region (default: us-east-1)
"""

import csv
import io
import json
import os
import uuid
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

# ── Import shared utilities ───────────────────────────────────────────────────
# When deployed, place shared/utils.py alongside this file or use a Lambda Layer.
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
from utils import validate_date, validate_time, build_response, log

# ── AWS clients ───────────────────────────────────────────────────────────────
REGION        = os.environ.get('AWS_REGION', 'us-east-1')
EXAMS_TABLE   = os.environ.get('EXAMS_TABLE', 'Exams')
UPLOADS_BUCKET = os.environ.get('UPLOADS_BUCKET', 'exam-reminder-uploads')

s3       = boto3.client('s3', region_name=REGION)
dynamodb = boto3.resource('dynamodb', region_name=REGION)
exams_table = dynamodb.Table(EXAMS_TABLE)

# ── Required CSV columns ──────────────────────────────────────────────────────
REQUIRED_COLS = {'subject', 'course', 'semester', 'date', 'startTime', 'venue'}


def lambda_handler(event, context):
    log('INFO', 'uploadTimetable invoked', event_records=len(event.get('Records', [])))

    results = {
        'processed': 0,
        'skipped': 0,
        'duplicates': 0,
        'errors': [],
        'examIds': [],
    }

    for record in event.get('Records', []):
        bucket = record['s3']['bucket']['name']
        key    = record['s3']['object']['key']
        log('INFO', 'Processing S3 object', bucket=bucket, key=key)

        # ── Download CSV from S3 ──────────────────────────────────────────────
        try:
            response = s3.get_object(Bucket=bucket, Key=key)
            csv_bytes = response['Body'].read()
            csv_text  = csv_bytes.decode('utf-8-sig')  # handle BOM if present
        except Exception as exc:
            log('ERROR', 'Failed to read S3 object', bucket=bucket, key=key, error=str(exc))
            results['errors'].append(f'Could not read file {key}: {exc}')
            continue

        # ── Parse CSV ─────────────────────────────────────────────────────────
        reader = csv.DictReader(io.StringIO(csv_text))

        # Validate header columns
        if not reader.fieldnames:
            results['errors'].append(f'File {key} is empty or has no header row.')
            continue

        actual_cols = {c.strip() for c in reader.fieldnames}
        missing = REQUIRED_COLS - actual_cols
        if missing:
            msg = f'File {key} is missing columns: {", ".join(missing)}'
            log('ERROR', msg)
            results['errors'].append(msg)
            continue

        # ── Process each row ──────────────────────────────────────────────────
        for row_num, raw_row in enumerate(reader, start=2):
            row = {k.strip(): v.strip() for k, v in raw_row.items() if k}

            # Validate row fields
            row_errors = _validate_row(row, row_num)
            if row_errors:
                for e in row_errors:
                    results['errors'].append(e)
                results['skipped'] += 1
                continue

            # Build DynamoDB item
            # Deterministic id: uploading the same CSV twice never duplicates exams
            exam_id = str(uuid.uuid5(
                uuid.NAMESPACE_URL,
                '|'.join([row['course'], row['semester'], row['subject'], row['date'], row['startTime']]).lower(),
            ))
            now     = datetime.now(timezone.utc).isoformat()

            item = {
                'examId':       exam_id,
                'subject':      row['subject'],
                'course':       row['course'],
                'semester':     int(row['semester']),
                'date':         row['date'],
                'startTime':    row['startTime'],
                'venue':        row['venue'],
                'status':       'scheduled',
                'reminded1Day': False,
                'reminded1Hour': False,
                'createdAt':    now,
                'updatedAt':    now,
            }

            try:
                exams_table.put_item(Item=item, ConditionExpression='attribute_not_exists(examId)')
                results['processed'] += 1
                results['examIds'].append(exam_id)
                log('INFO', 'Exam saved', examId=exam_id, subject=row['subject'], course=row['course'])
            except ClientError as exc:
                if exc.response.get('Error', {}).get('Code') == 'ConditionalCheckFailedException':
                    results['duplicates'] += 1
                    results['skipped'] += 1
                    log('INFO', 'Duplicate exam skipped', examId=exam_id, subject=row['subject'])
                else:
                    msg = f'Row {row_num}: DynamoDB write failed – {exc}'
                    log('ERROR', msg, row=row)
                    results['errors'].append(msg)
                    results['skipped'] += 1
            except Exception as exc:
                msg = f'Row {row_num}: DynamoDB write failed – {exc}'
                log('ERROR', msg, row=row)
                results['errors'].append(msg)
                results['skipped'] += 1

    log('INFO', 'uploadTimetable complete', results=results)

    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': f"Processed {results['processed']} exams, skipped {results['skipped']} ({results['duplicates']} duplicates).",
            'details': results,
        }),
    }


def _validate_row(row: dict, row_num: int) -> list[str]:
    """Validate a single CSV row. Returns a list of error strings (empty = valid)."""
    errors = []
    prefix = f'Row {row_num}'

    for col in REQUIRED_COLS:
        if not row.get(col):
            errors.append(f'{prefix}: Missing required field "{col}".')

    if errors:
        return errors  # stop early if fields are missing

    # Semester must be an integer 1-8
    try:
        sem = int(row['semester'])
        if not (1 <= sem <= 8):
            errors.append(f'{prefix}: semester must be between 1 and 8 (got {sem}).')
    except ValueError:
        errors.append(f'{prefix}: semester must be an integer (got "{row["semester"]}").')

    # Date format
    if not validate_date(row['date']):
        errors.append(f'{prefix}: date must be YYYY-MM-DD (got "{row["date"]}").')

    # Time format
    if not validate_time(row['startTime']):
        errors.append(f'{prefix}: startTime must be HH:MM (got "{row["startTime"]}").')

    return errors
