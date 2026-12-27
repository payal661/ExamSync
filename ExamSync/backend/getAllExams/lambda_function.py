"""
getAllExams Lambda Function
===========================
Triggered by: API Gateway GET /exams
Auth        : Admin only (Cognito JWT)
Purpose     : Return all exam records for the admin dashboard.

Environment Variables:
  EXAMS_TABLE  – DynamoDB Exams table name
  AWS_REGION   – AWS region
"""

import os

import boto3

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
from utils import build_response, get_claims, verify_admin, log

REGION      = os.environ.get('AWS_REGION', 'us-east-1')
EXAMS_TABLE = os.environ.get('EXAMS_TABLE', 'Exams')

dynamodb    = boto3.resource('dynamodb', region_name=REGION)
exams_table = dynamodb.Table(EXAMS_TABLE)


def lambda_handler(event, context):
    if event.get('httpMethod') == 'OPTIONS':
        return build_response(200, {'message': 'OK'})

    claims = get_claims(event)
    if not claims or not verify_admin(claims):
        log('WARN', 'Unauthorized access to getAllExams', claims=claims)
        return build_response(403, {'error': 'Forbidden – admin access required.'})

    log('INFO', 'getAllExams invoked', admin=claims.get('email', claims.get('sub')))

    try:
        response = exams_table.scan()
        exams = response.get('Items', [])
        while 'LastEvaluatedKey' in response:
            response = exams_table.scan(ExclusiveStartKey=response['LastEvaluatedKey'])
            exams.extend(response.get('Items', []))
    except Exception as exc:
        log('ERROR', 'DynamoDB scan failed', error=str(exc))
        return build_response(500, {'error': 'Failed to retrieve exams.'})

    exams.sort(key=lambda e: (e.get('date', ''), e.get('startTime', '')))

    log('INFO', 'Returning all exams', count=len(exams))
    return build_response(200, {'exams': exams, 'count': len(exams)})
