# ExamSync – Serverless Exam Timetable & Reminder System (AWS)

A cloud-computing project: admins upload an exam timetable (CSV), students see only the
exams of their own course and semester, and everyone is e-mailed automatically before an
exam or when it is rescheduled / cancelled.

## Architecture
```
Browser (static site on Netlify / GitHub Pages)
   ├── login ───────────► Amazon Cognito (users, admin/student groups)
   ├── HTTPS + JWT ─────► API Gateway ─► Lambda (getMyExams, getAllExams, updateExam, getUploadUrl)
   │                                       └─► DynamoDB (Exams, Students)
   └── pre-signed URL ──► S3 bucket ─(object created)─► Lambda uploadTimetable ─► DynamoDB

EventBridge Scheduler (every 10 min) ─► Lambda sendReminders ─► Amazon SES (e-mails)
CloudWatch Logs + IAM cover every function
```

| AWS service | Role in the project |
|---|---|
| S3 | CSV uploads (pre-signed URLs) |
| Lambda | All backend logic (7 functions, Python 3.11) |
| API Gateway | REST API secured with a Cognito authorizer |
| DynamoDB | `Exams` and `Students` tables |
| Cognito | Sign-up/sign-in, `admin` and `student` groups |
| EventBridge Scheduler | Runs the reminder sweep every 10 minutes |
| SES | Reminder / reschedule / cancel e-mails |
| CloudWatch + IAM | Logs and least-privilege permissions |

## Project layout
```
backend/            Lambda source (+ shared/ helpers)
frontend/           index.html, student.html, admin.html, app.js  (static site)
infrastructure/     SETUP-GUIDE.md, iam-policy.json
lambda-zips/        ready-to-upload zip for every Lambda
sample-data/        timetable.csv, sample-students.json
tests/              offline tests:  python3 tests/test_backend.py
```

## Deploy
Follow `infrastructure/SETUP-GUIDE.md`. Everything is configured for region `ap-southeast-2`.

## CSV format
`subject,course,semester,date,startTime,venue` – dates `YYYY-MM-DD`, times `HH:MM` (IST).
Uploading the same file twice does not create duplicate exams.

## Behaviour notes
* Students are saved to the `Students` table when they open their dashboard, so reminders reach them.
* Changing an exam's date, time or venue marks it *rescheduled* and e-mails the affected students.
* Reminders: 1 day and 1 hour before the exam; each is sent once per exam.
* SES sandbox: e-mails are delivered only to verified addresses until production access is granted.

## Author
Student project – replace with your name, roll number and college.
