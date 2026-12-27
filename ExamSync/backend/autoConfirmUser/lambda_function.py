"""
autoConfirmUser Lambda Function
================================
Triggered by: Cognito "Pre sign-up" trigger
Purpose     : Confirm new student accounts automatically so they can log in
              straight after registering (the web app has no code-entry screen).
"""


def lambda_handler(event, context):
    event['response']['autoConfirmUser'] = True
    event['response']['autoVerifyEmail'] = True
    return event
