"""
Shared utility functions for ExamSync Lambda functions.
"""
import json
import os
from datetime import datetime, timezone, timedelta


# IST offset
IST = timezone(timedelta(hours=5, minutes=30))


def get_cors_headers():
    """Return standard CORS headers for all Lambda responses."""
    return {
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Headers': 'Content-Type,Authorization,X-Amz-Date,X-Api-Key',
        'Access-Control-Allow-Methods': 'GET,POST,PUT,DELETE,OPTIONS',
    }


def build_response(status_code: int, body: dict | list | str, extra_headers: dict = None) -> dict:
    """Build a standard API Gateway Lambda proxy response."""
    headers = get_cors_headers()
    headers['Content-Type'] = 'application/json'
    if extra_headers:
        headers.update(extra_headers)

    return {
        'statusCode': status_code,
        'headers': headers,
        'body': json.dumps(body, default=str),
    }


def verify_admin(claims: dict) -> bool:
    """
    Check if the Cognito user belongs to the 'admin' group.
    Cognito passes groups as a comma-separated string or a list in claims.
    """
    groups = claims.get('cognito:groups', '')
    if isinstance(groups, list):
        return 'admin' in groups
    return 'admin' in groups.split(',')


def get_claims(event: dict) -> dict:
    """Extract Cognito JWT claims from an API Gateway event."""
    try:
        return event['requestContext']['authorizer']['claims']
    except (KeyError, TypeError):
        return {}


def get_exam_datetime_utc(date_str: str, time_str: str) -> datetime:
    """
    Parse an exam date (YYYY-MM-DD) and time (HH:MM) in IST,
    then return the equivalent UTC datetime.
    """
    naive = datetime.strptime(f'{date_str} {time_str}', '%Y-%m-%d %H:%M')
    ist_dt = naive.replace(tzinfo=IST)
    return ist_dt.astimezone(timezone.utc)


def now_utc() -> datetime:
    """Return the current UTC datetime (timezone-aware)."""
    return datetime.now(timezone.utc)


def validate_date(date_str: str) -> bool:
    """Return True if date_str matches YYYY-MM-DD format."""
    try:
        datetime.strptime(date_str, '%Y-%m-%d')
        return True
    except ValueError:
        return False


def validate_time(time_str: str) -> bool:
    """Return True if time_str matches HH:MM format."""
    try:
        datetime.strptime(time_str, '%H:%M')
        return True
    except ValueError:
        return False


def log(level: str, message: str, **kwargs):
    """Structured JSON logging for CloudWatch."""
    entry = {
        'level': level,
        'message': message,
        'timestamp': datetime.now(timezone.utc).isoformat(),
        **kwargs,
    }
    print(json.dumps(entry, default=str))
