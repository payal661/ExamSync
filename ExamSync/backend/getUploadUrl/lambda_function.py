"""
getUploadUrl Lambda Function
=============================
Triggered by: API Gateway POST /upload-url
Auth        : Admin only (Cognito JWT)
Purpose     : Generate a pre-signed S3 PUT URL for CSV upload.

Environment Variables:
  UPLOADS_BUCKET – S3 uploads bucket name
  AWS_REGION     – AWS region
"""

import os
import uuid

import boto3
from botocore.config import Config

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
from utils import build_response, get_claims, verify_admin, log

REGION         = os.environ.get('AWS_REGION', 'us-east-1')
UPLOADS_BUCKET = os.environ.get('UPLOADS_BUCKET', 'exam-reminder-uploads')
URL_EXPIRY     = 300  # seconds

# SigV4 + regional endpoint: avoids redirect/CORS problems with pre-signed URLs
s3 = boto3.client(
    's3',
    region_name=REGION,
    config=Config(signature_version='s3v4', s3={'addressing_style': 'virtual'}),
)


def lambda_handler(event, context):
    if event.get('httpMethod') == 'OPTIONS':
        return build_response(200, {'message': 'OK'})

    claims = get_claims(event)
    if not claims or not verify_admin(claims):
        return build_response(403, {'error': 'Forbidden – admin access required.'})

    upload_id = str(uuid.uuid4())
    key       = f'uploads/{upload_id}/timetable.csv'

    log('INFO', 'Generating pre-signed URL', key=key, admin=claims.get('email', ''))

    try:
        url = s3.generate_presigned_url(
            'put_object',
            Params={
                'Bucket':      UPLOADS_BUCKET,
                'Key':         key,
                'ContentType': 'text/csv',
            },
            ExpiresIn=URL_EXPIRY,
        )
    except Exception as exc:
        log('ERROR', 'Failed to generate pre-signed URL', error=str(exc))
        return build_response(500, {'error': 'Failed to generate upload URL.'})

    return build_response(200, {
        'uploadUrl': url,
        'key':       key,
        'expiresIn': URL_EXPIRY,
    })
