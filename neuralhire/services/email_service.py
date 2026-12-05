"""
NeuralHire — Email Service
Sends welcome emails to companies and interview links to candidates.

Uses aiosmtplib for async Gmail SMTP (App Password required).
If MAIL_USERNAME is empty (dev mode), emails are printed to console.

Gmail App Password setup:
  1. Enable 2FA on your Google account
  2. Go to https://myaccount.google.com/apppasswords
  3. Create a new App Password (select "Mail" + "Windows Computer")
  4. Paste the 16-char password (no spaces) into MAIL_PASSWORD in .env
"""
import re
import ssl
import asyncio
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from ..config import settings

# ── Dev-mode guard ────────────────────────────────────────────────────────────
# Use cleaned password (strips spaces from Gmail App Password format)
_mail_configured = bool(settings.mail_username and settings.mail_password_clean)


async def _send(subject: str, to: str, html: str) -> None:
    """Internal dispatcher — real SMTP send or console fallback."""
    if _mail_configured:
        await _send_smtp(subject, to, html)
    else:
        _print_dev(subject, to, html)


async def _send_smtp(subject: str, to: str, html: str) -> None:
    """Send via Gmail SMTP using aiosmtplib (async, App Password)."""
    # Gmail App Passwords must have spaces stripped: 'xxxx xxxx xxxx xxxx' → 'xxxxxxxxxxxxxxxx'
    clean_pwd = settings.mail_password_clean
    try:
        import aiosmtplib

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = settings.mail_from or settings.mail_username
        msg["To"]      = to
        msg.attach(MIMEText(html, "html"))

        await aiosmtplib.send(
            msg,
            hostname=settings.mail_server,
            port=settings.mail_port,
            start_tls=bool(settings.mail_tls),
            username=settings.mail_username,
            password=clean_pwd,
        )
        print(f"[EMAIL] ✓ Sent: {subject} → {to}")

    except ImportError:
        # aiosmtplib not installed — fall back to sync smtplib in thread
        await asyncio.get_event_loop().run_in_executor(
            None, _send_smtp_sync, subject, to, html
        )
    except Exception as e:
        print(f"[EMAIL] ✗ SMTP failed ({type(e).__name__}): {e}")
        print("[EMAIL]   → Falling back to console print:")
        _print_dev(subject, to, html)


def _send_smtp_sync(subject: str, to: str, html: str) -> None:
    """Synchronous Gmail SMTP fallback (run in threadpool)."""
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = settings.mail_from or settings.mail_username
        msg["To"]      = to
        msg.attach(MIMEText(html, "html"))

        with smtplib.SMTP(settings.mail_server, settings.mail_port) as server:
            server.ehlo()
            if settings.mail_tls:
                server.starttls()
                server.ehlo()
            server.login(settings.mail_username, settings.mail_password)
            server.sendmail(settings.mail_username, [to], msg.as_string())
        print(f"[EMAIL] ✓ Sent (sync): {subject} → {to}")
    except Exception as e:
        print(f"[EMAIL] ✗ Sync send failed: {e}")
        _print_dev(subject, to, html)


def _print_dev(subject: str, to: str, html: str) -> None:
    """Console print for dev/no-SMTP mode."""
    plain = re.sub(r"<[^>]+>", "", html)
    plain = re.sub(r"\s+", " ", plain).strip()
    print(f"\n{'='*60}")
    print(f"[DEV EMAIL] To: {to}")
    print(f"[DEV EMAIL] Subject: {subject}")
    print(f"[DEV EMAIL] Body:\n{plain[:800]}")
    print(f"{'='*60}\n")


# ── Welcome Email ─────────────────────────────────────────────────────────────

async def send_welcome_email(
    to_email: str,
    company_name: str,
    login_email: str,
    temp_password: str,
    api_key: str,
    dashboard_url: str,
) -> None:
    """
    Sent immediately after company signup.
    Contains: login credentials, API key, ingest endpoint, dashboard link.
    """
    ingest_endpoint = f"{settings.base_url}/api/v1/ingest"

    html = f"""
    <!DOCTYPE html>
    <html>
    <body style="margin:0;padding:0;background:#050507;font-family:'Segoe UI',Arial,sans-serif">
    <div style="max-width:600px;margin:40px auto;background:#0A0A0F;border:1px solid rgba(255,255,255,0.06);border-radius:14px;overflow:hidden">

      <!-- Header -->
      <div style="background:linear-gradient(135deg,#C0392B,#E8563A);padding:28px 32px">
        <div style="font-family:sans-serif;font-size:11px;font-weight:700;letter-spacing:3px;color:rgba(255,255,255,0.7);text-transform:uppercase;margin-bottom:8px">NeuralHire</div>
        <h1 style="margin:0;font-size:22px;font-weight:800;color:#fff">Welcome, {company_name} &#127881;</h1>
      </div>

      <!-- Body -->
      <div style="padding:32px">
        <p style="color:#9CA3AF;font-size:14px;margin:0 0 24px">Your account is active. Everything below is needed to start sending candidates.</p>

        <!-- Credentials -->
        <div style="background:#080810;border:1px solid rgba(255,255,255,0.06);border-radius:10px;padding:20px;margin-bottom:18px">
          <div style="font-family:monospace;font-size:10px;color:#C0392B;letter-spacing:2px;margin-bottom:12px">// DASHBOARD CREDENTIALS</div>
          <p style="margin:5px 0;font-size:14px;color:#F5F5F7"><span style="color:#6B7280">Email: </span><strong>{login_email}</strong></p>
          <p style="margin:5px 0;font-size:14px;color:#F5F5F7"><span style="color:#6B7280">Password: </span><strong style="font-family:monospace">{temp_password}</strong></p>
          <p style="margin:14px 0 0;font-size:11px;color:#6B7280">&#9888; Change your password after signing in for the first time.</p>
        </div>

        <!-- API Key -->
        <div style="background:#080810;border:1px solid rgba(79,195,247,0.12);border-radius:10px;padding:20px;margin-bottom:18px">
          <div style="font-family:monospace;font-size:10px;color:#4FC3F7;letter-spacing:2px;margin-bottom:12px">// YOUR API KEY</div>
          <div style="font-family:monospace;font-size:13px;color:#F5F5F7;background:#050507;padding:10px 14px;border-radius:6px;word-break:break-all">{api_key}</div>
          <p style="margin:10px 0 0;font-size:11px;color:#6B7280">Keep this key secret &#8212; use it in the Authorization header of all API calls.</p>
        </div>

        <!-- Ingest endpoint -->
        <div style="background:#080810;border:1px solid rgba(16,185,129,0.12);border-radius:10px;padding:20px;margin-bottom:28px">
          <div style="font-family:monospace;font-size:10px;color:#10B981;letter-spacing:2px;margin-bottom:12px">// INGEST ENDPOINT</div>
          <p style="font-family:monospace;font-size:12px;color:#9CA3AF;margin:4px 0"><span style="color:#4FC3F7">POST</span> {ingest_endpoint}</p>
          <p style="font-family:monospace;font-size:11px;color:#9CA3AF;margin:4px 0">Authorization: Bearer {api_key}</p>
          <p style="font-family:monospace;font-size:11px;color:#9CA3AF;margin:4px 0">Content-Type: multipart/form-data</p>
          <p style="font-family:monospace;font-size:11px;color:#9CA3AF;margin:4px 0">Fields: name, email, cv (file), additional_info</p>
        </div>

        <!-- CTA -->
        <a href="{dashboard_url}" style="display:inline-block;background:#C0392B;color:#fff;padding:14px 28px;border-radius:8px;text-decoration:none;font-weight:700;font-size:14px">Access Dashboard &#8594;</a>

        <p style="margin-top:32px;font-size:11px;color:#4B5563;font-family:monospace">Powered by NeuralHire AI &#183; neuralhire.com</p>
      </div>
    </div>
    </body>
    </html>
    """

    await _send(
        subject="Welcome to NeuralHire — Your Credentials & API Key",
        to=to_email,
        html=html,
    )


# ── Interview Link Email ───────────────────────────────────────────────────────

async def send_interview_link_email(
    to_email: str,
    candidate_name: str,
    company_name: str,
    role: str,
    interview_link: str,
    scheduled_time: str,
) -> None:
    """
    Sent to the CANDIDATE after a company submits their CV via the ingest API.
    Contains the one-time interview link.
    """
    html = f"""
    <!DOCTYPE html>
    <html>
    <body style="margin:0;padding:0;background:#050507;font-family:'Segoe UI',Arial,sans-serif">
    <div style="max-width:600px;margin:40px auto;background:#0A0A0F;border:1px solid rgba(255,255,255,0.06);border-radius:14px;overflow:hidden">

      <div style="background:linear-gradient(135deg,#0D0D12,#13131A);padding:28px 32px;border-bottom:1px solid rgba(255,255,255,0.06)">
        <div style="font-family:monospace;font-size:10px;color:#C0392B;letter-spacing:2px;margin-bottom:8px">NeuralHire AI Interview</div>
        <h1 style="margin:0;font-size:21px;font-weight:800;color:#F5F5F7">Hi {candidate_name},</h1>
      </div>

      <div style="padding:32px">
        <p style="color:#9CA3AF;font-size:14px;margin:0 0 24px">
          <strong style="color:#F5F5F7">{company_name}</strong> has invited you to complete an AI-powered video interview for the following position:
        </p>

        <div style="background:#080810;border:1px solid rgba(255,255,255,0.06);border-radius:10px;padding:20px;margin-bottom:24px">
          <p style="margin:5px 0;font-size:14px;color:#F5F5F7"><span style="color:#6B7280">Position: </span><strong>{role}</strong></p>
          <p style="margin:5px 0;font-size:14px;color:#F5F5F7"><span style="color:#6B7280">Scheduled: </span><strong>{scheduled_time}</strong></p>
          <p style="margin:5px 0;font-size:14px;color:#F5F5F7"><span style="color:#6B7280">Duration: </span><strong>~15&#8211;20 minutes</strong></p>
          <p style="margin:5px 0;font-size:14px;color:#F5F5F7"><span style="color:#6B7280">Format: </span><strong>AI video interview &#8212; no human interviewer required</strong></p>
        </div>

        <a href="{interview_link}" style="display:inline-block;background:#C0392B;color:#fff;padding:14px 28px;border-radius:8px;text-decoration:none;font-weight:700;font-size:14px;margin-bottom:24px">Start Interview &#8594;</a>

        <div style="background:rgba(251,176,36,0.06);border:1px solid rgba(251,176,36,0.15);border-radius:8px;padding:14px;margin-top:20px">
          <p style="margin:0;font-size:12px;color:#FBB024">&#9888; This link is single-use and expires in <strong>48 hours</strong>.</p>
          <p style="margin:6px 0 0;font-size:12px;color:#9CA3AF">Your interview results will be sent directly to {company_name}.</p>
        </div>

        <p style="margin-top:32px;font-size:11px;color:#4B5563;font-family:monospace">Powered by NeuralHire AI &#183; neuralhire.com</p>
      </div>
    </div>
    </body>
    </html>
    """

    await _send(
        subject=f"Your Interview with {company_name} — Action Required",
        to=to_email,
        html=html,
    )
