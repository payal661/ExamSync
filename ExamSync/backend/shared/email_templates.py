"""
HTML email templates for ExamSync reminder and notification emails.
All templates use inline CSS for maximum email-client compatibility.
"""


def _base_layout(title: str, content: str, color: str = '#6c63ff') -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title}</title>
</head>
<body style="margin:0;padding:0;background:#0f172a;font-family:'Segoe UI',Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#0f172a;padding:40px 0;">
    <tr><td align="center">
      <table width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;">
        <!-- Header -->
        <tr>
          <td style="background:linear-gradient(135deg,{color},{color}cc);padding:32px 40px;border-radius:16px 16px 0 0;text-align:center;">
            <div style="font-size:36px;margin-bottom:10px;">📅</div>
            <h1 style="color:#fff;margin:0;font-size:1.6rem;font-weight:800;letter-spacing:-0.02em;">ExamSync</h1>
            <p style="color:rgba(255,255,255,0.8);margin:6px 0 0;font-size:0.9rem;">Smart Exam Timetable System</p>
          </td>
        </tr>
        <!-- Body -->
        <tr>
          <td style="background:#1e293b;padding:36px 40px;border-radius:0 0 16px 16px;border:1px solid rgba(255,255,255,0.08);border-top:none;">
            {content}
            <!-- Footer -->
            <hr style="border:none;border-top:1px solid rgba(255,255,255,0.08);margin:28px 0;">
            <p style="color:#475569;font-size:0.78rem;text-align:center;margin:0;">
              You received this email because you are enrolled in ExamSync.<br>
              © 2026 ExamSync · Powered by AWS
            </p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


def reminder_1day(name: str, subject: str, date: str, start_time: str, venue: str) -> str:
    """1-day-before reminder email."""
    content = f"""
    <h2 style="color:#f1f5f9;margin:0 0 8px;font-size:1.4rem;">📚 Exam Tomorrow!</h2>
    <p style="color:#94a3b8;margin:0 0 28px;font-size:0.95rem;">Hey <strong style="color:#e2e8f0;">{name}</strong>, just a heads-up — your exam is tomorrow.</p>

    <div style="background:rgba(108,99,255,0.12);border:1px solid rgba(108,99,255,0.3);border-radius:14px;padding:24px;margin-bottom:24px;">
      <table width="100%" cellpadding="0" cellspacing="0">
        <tr>
          <td style="padding:6px 0;">
            <span style="color:#6c63ff;font-size:0.8rem;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;">Subject</span><br>
            <span style="color:#f1f5f9;font-size:1.2rem;font-weight:700;">{subject}</span>
          </td>
        </tr>
        <tr><td style="height:16px;"></td></tr>
        <tr>
          <td>
            <table width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td width="33%" style="vertical-align:top;">
                  <span style="color:#64748b;font-size:0.78rem;font-weight:600;text-transform:uppercase;">Date</span><br>
                  <span style="color:#e2e8f0;font-size:0.95rem;font-weight:600;">{date}</span>
                </td>
                <td width="33%" style="vertical-align:top;">
                  <span style="color:#64748b;font-size:0.78rem;font-weight:600;text-transform:uppercase;">Time</span><br>
                  <span style="color:#e2e8f0;font-size:0.95rem;font-weight:600;">{start_time} IST</span>
                </td>
                <td width="33%" style="vertical-align:top;">
                  <span style="color:#64748b;font-size:0.78rem;font-weight:600;text-transform:uppercase;">Venue</span><br>
                  <span style="color:#e2e8f0;font-size:0.95rem;font-weight:600;">{venue}</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
      </table>
    </div>

    <div style="background:rgba(16,185,129,0.08);border:1px solid rgba(16,185,129,0.2);border-radius:10px;padding:14px 18px;margin-bottom:20px;">
      <p style="color:#6ee7b7;margin:0;font-size:0.88rem;">✅ <strong>Preparation Tips:</strong> Review your notes tonight, prepare your stationery, and get a good night's rest!</p>
    </div>

    <p style="color:#94a3b8;font-size:0.88rem;">Log in to <strong style="color:#6c63ff;">ExamSync</strong> to view your full timetable and all upcoming exams.</p>
    """
    return _base_layout(f'Exam Tomorrow – {subject}', content, '#6c63ff')


def reminder_1hour(name: str, subject: str, date: str, start_time: str, venue: str) -> str:
    """1-hour-before reminder email."""
    content = f"""
    <h2 style="color:#f1f5f9;margin:0 0 8px;font-size:1.4rem;">⏰ Exam in 1 Hour!</h2>
    <p style="color:#94a3b8;margin:0 0 28px;font-size:0.95rem;">Hey <strong style="color:#e2e8f0;">{name}</strong>, your exam starts in approximately <strong style="color:#f59e0b;">1 hour</strong>. Please make your way to the venue now.</p>

    <div style="background:rgba(245,158,11,0.1);border:1px solid rgba(245,158,11,0.3);border-radius:14px;padding:24px;margin-bottom:24px;">
      <table width="100%" cellpadding="0" cellspacing="0">
        <tr>
          <td style="padding:6px 0;">
            <span style="color:#f59e0b;font-size:0.8rem;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;">Subject</span><br>
            <span style="color:#f1f5f9;font-size:1.2rem;font-weight:700;">{subject}</span>
          </td>
        </tr>
        <tr><td style="height:16px;"></td></tr>
        <tr>
          <td>
            <table width="100%" cellpadding="0" cellspacing="0">
              <tr>
                <td width="33%" style="vertical-align:top;">
                  <span style="color:#64748b;font-size:0.78rem;font-weight:600;text-transform:uppercase;">Date</span><br>
                  <span style="color:#e2e8f0;font-size:0.95rem;font-weight:600;">{date}</span>
                </td>
                <td width="33%" style="vertical-align:top;">
                  <span style="color:#64748b;font-size:0.78rem;font-weight:600;text-transform:uppercase;">Time</span><br>
                  <span style="color:#fbbf24;font-size:0.95rem;font-weight:700;">{start_time} IST</span>
                </td>
                <td width="33%" style="vertical-align:top;">
                  <span style="color:#64748b;font-size:0.78rem;font-weight:600;text-transform:uppercase;">Venue</span><br>
                  <span style="color:#e2e8f0;font-size:0.95rem;font-weight:600;">{venue}</span>
                </td>
              </tr>
            </table>
          </td>
        </tr>
      </table>
    </div>

    <div style="background:rgba(239,68,68,0.08);border:1px solid rgba(239,68,68,0.2);border-radius:10px;padding:14px 18px;margin-bottom:20px;">
      <p style="color:#fca5a5;margin:0;font-size:0.88rem;">🚨 <strong>Action Required:</strong> Head to the venue immediately. Carry your ID card and all required stationery.</p>
    </div>

    <p style="color:#94a3b8;font-size:0.88rem;">Good luck, <strong style="color:#e2e8f0;">{name}</strong>! You've got this! 🎯</p>
    """
    return _base_layout(f'⏰ URGENT – {subject} in 1 Hour', content, '#f59e0b')


def reschedule_notification(name: str, subject: str, new_date: str, new_time: str, new_venue: str, status: str) -> str:
    """Reschedule or cancellation notification email."""
    is_cancelled = status.lower() == 'cancelled'
    color = '#ef4444' if is_cancelled else '#3b82f6'
    icon = '❌' if is_cancelled else '🔄'
    heading = f'{icon} Exam {status.title()}'
    message = (
        f'Your <strong style="color:#e2e8f0;">{subject}</strong> exam has been <strong style="color:#fca5a5;">cancelled</strong>. Please check with your institution for further details.'
        if is_cancelled else
        f'Your <strong style="color:#e2e8f0;">{subject}</strong> exam has been <strong style="color:#93c5fd;">rescheduled</strong>. Please update your calendar.'
    )
    details = '' if is_cancelled else f"""
    <div style="background:rgba(59,130,246,0.1);border:1px solid rgba(59,130,246,0.3);border-radius:14px;padding:24px;margin:20px 0;">
      <p style="color:#64748b;font-size:0.8rem;font-weight:700;text-transform:uppercase;margin:0 0 14px;">New Schedule</p>
      <table width="100%" cellpadding="0" cellspacing="0">
        <tr>
          <td width="33%" style="vertical-align:top;">
            <span style="color:#64748b;font-size:0.78rem;font-weight:600;text-transform:uppercase;">New Date</span><br>
            <span style="color:#93c5fd;font-size:0.95rem;font-weight:700;">{new_date}</span>
          </td>
          <td width="33%" style="vertical-align:top;">
            <span style="color:#64748b;font-size:0.78rem;font-weight:600;text-transform:uppercase;">New Time</span><br>
            <span style="color:#93c5fd;font-size:0.95rem;font-weight:700;">{new_time} IST</span>
          </td>
          <td width="33%" style="vertical-align:top;">
            <span style="color:#64748b;font-size:0.78rem;font-weight:600;text-transform:uppercase;">Venue</span><br>
            <span style="color:#e2e8f0;font-size:0.95rem;font-weight:700;">{new_venue}</span>
          </td>
        </tr>
      </table>
    </div>
    """
    content = f"""
    <h2 style="color:#f1f5f9;margin:0 0 8px;font-size:1.4rem;">{heading}</h2>
    <p style="color:#94a3b8;margin:0 0 20px;font-size:0.95rem;">Dear <strong style="color:#e2e8f0;">{name}</strong>,</p>
    <p style="color:#94a3b8;font-size:0.95rem;margin:0 0 16px;">{message}</p>
    {details}
    <p style="color:#94a3b8;font-size:0.88rem;">Log in to <strong style="color:#6c63ff;">ExamSync</strong> to view your updated timetable.</p>
    """
    return _base_layout(f'{icon} Exam {status.title()} – {subject}', content, color)
