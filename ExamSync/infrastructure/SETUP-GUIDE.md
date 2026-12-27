# ExamSync – AWS Setup Guide (AWS Console)

Region for **everything**: `ap-southeast-2` (Sydney).
Names used below are the ones already wired into `frontend/app.js` and the IAM policy.
If you change a name, change it in `iam-policy.json` and the Lambda environment variables too.

| Resource | Value |
|---|---|
| Uploads bucket | `exam-uploads-payal2026` |
| Tables | `Students` (key `studentId`), `Exams` (key `examId`) – both String, on-demand |
| Lambda role | `examsync-lambda-role` (inline policy = `iam-policy.json`) |
| API | `ExamSyncAPI`, stage `prod` |
| Cognito groups | `admin`, `student` |

## 1. DynamoDB
Create two tables, on-demand capacity: `Students` (partition key `studentId`, String) and `Exams` (partition key `examId`, String).

## 2. S3 uploads bucket
Create `exam-uploads-payal2026` in Sydney, keep *Block all public access* ON.
Permissions → CORS:
```json
[{"AllowedHeaders":["*"],"AllowedMethods":["PUT","GET"],"AllowedOrigins":["*"],"ExposeHeaders":[]}]
```

## 3. Cognito
1. Create a user pool (SPA app, sign-in with **Email**, self-registration on, required attributes **email** + **name**).
2. Authentication → Sign-up → add custom attributes (String, mutable): `role`, `course`, `semester`, `rollNumber`.
3. App client (no secret): enable **SRP** + refresh-token flows. Give **read + write** permission to email, name and the four custom attributes.
4. Create groups `admin` and `student`.
5. Create the admin user in **CloudShell** (replace the pool id, email and password):
```bash
aws cognito-idp admin-create-user --region ap-southeast-2 --user-pool-id POOL_ID --username admin@email.com \
  --user-attributes Name=email,Value=admin@email.com Name=email_verified,Value=true Name=name,Value="Admin" --message-action SUPPRESS
aws cognito-idp admin-set-user-password --region ap-southeast-2 --user-pool-id POOL_ID --username admin@email.com --password 'Pass@1234' --permanent
aws cognito-idp admin-add-user-to-group --region ap-southeast-2 --user-pool-id POOL_ID --username admin@email.com --group-name admin
```
6. Lambda `autoConfirmUser` (code in `backend/autoConfirmUser`) → attach as Cognito **Pre sign-up** trigger (Authentication → Extensions). It lets students log in right after registering.

## 4. SES
Verify the sender e-mail (and every test student e-mail, because new SES accounts are in sandbox mode).

## 5. Lambda (Python 3.11)
IAM role `examsync-lambda-role` (trusted entity: Lambda) + inline policy from `iam-policy.json`.
Upload each zip from `lambda-zips/`, handler `lambda_function.lambda_handler`:

| Function | Timeout | Environment variables |
|---|---|---|
| `getMyExams` | 30 s | `EXAMS_TABLE=Exams`, `STUDENTS_TABLE=Students` |
| `getAllExams` | 30 s | `EXAMS_TABLE=Exams` |
| `getUploadUrl` | 30 s | `UPLOADS_BUCKET=exam-uploads-payal2026` |
| `updateExam` | 30 s | `EXAMS_TABLE`, `STUDENTS_TABLE`, `SES_SENDER=<verified e-mail>` |
| `uploadTimetable` | 1 min | `EXAMS_TABLE=Exams`, `UPLOADS_BUCKET=exam-uploads-payal2026` |
| `sendReminders` | 5 min | `EXAMS_TABLE`, `STUDENTS_TABLE`, `SES_SENDER=<verified e-mail>` |

## 6. API Gateway (REST API `ExamSyncAPI`)
Cognito authorizer `CognitoAuth` (token source `Authorization`). Create resources/methods with **Lambda proxy integration ON** and Authorization = `CognitoAuth`:

| Path | Method | Lambda |
|---|---|---|
| `/upload-url` | POST | `getUploadUrl` |
| `/my-exams` | GET | `getMyExams` |
| `/exams` | GET | `getAllExams` |
| `/exams/{examId}` | PUT | `updateExam` |

Enable CORS on all four resources, then **Deploy API** to stage `prod`. The Invoke URL goes into `frontend/app.js`.

## 7. Triggers
* **S3 → Lambda:** bucket → Properties → Event notifications: prefix `uploads/`, suffix `.csv`, *All object create events*, destination `uploadTimetable`.
* **EventBridge Scheduler:** `rate(10 minutes)` → Lambda `sendReminders`, payload `{}`.

## 8. Frontend hosting (free)
Netlify Drop (`app.netlify.com/drop`), GitHub Pages or Cloudflare Pages – drag/push the `frontend/` folder.
Settings are in the `CONFIG` block at the top of `frontend/app.js`.

## 9. Test
1. Log in as admin (role *Administrator*) → upload `sample-data/timetable.csv` → exams appear.
2. Register a student (e.g. BCA, semester 5) and log in → timetable appears. Opening the dashboard also saves the student in the `Students` table, which is what reminder e-mails use.
3. Edit an exam date as admin → matching students get a "rescheduled" e-mail (SES sandbox: only verified addresses).
4. Reminders: 1 day and 1 hour before each exam, checked every 10 minutes (logs: CloudWatch → `/aws/lambda/sendReminders`).
