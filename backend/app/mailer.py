"""Transactional email through Brevo (sends from a single confirmed address) or Resend (needs a verified domain). Every message is recorded in email_log with its real outcome."""
import logging
import threading
from email.utils import parseaddr
from html import escape
import requests
from . import config, db

def live():
    return bool(config.EMAIL_ENABLED and (config.BREVO_API_KEY or config.RESEND_API_KEY))

def _html(greeting, paragraphs, cta):
    ps = "".join(f'<p style="margin:0 0 16px;line-height:1.6">{escape(p)}</p>' for p in paragraphs)
    btn = (f'<p style="margin:28px 0"><a href="{escape(cta[1])}" style="background:#202D3A;color:#F8F6F0;padding:14px 26px;'
           f'text-decoration:none">{escape(cta[0])}</a></p>') if cta else ""
    return (f'<div style="background:#F8F6F0;padding:40px 16px;font-family:Helvetica,Arial,sans-serif;color:#292929">'
            f'<div style="max-width:560px;margin:auto;background:#fff;padding:40px">'
            f'<p style="font-family:Georgia,serif;letter-spacing:6px;font-size:20px;color:#202D3A;margin:0 0 32px">NUVORA</p>'
            f'<p style="margin:0 0 16px">{escape(greeting)}</p>{ps}{btn}</div></div>')

def _record(to, subject, status, detail=None):
    db.standalone("insert into email_log(recipient, subject, status, detail) values (%s,%s,%s,%s)", [to, subject, status, detail])

def _post(to, subject, html, text):
    if config.BREVO_API_KEY:
        name, address = parseaddr(config.EMAIL_FROM)
        return requests.post("https://api.brevo.com/v3/smtp/email", timeout=15, headers={"api-key": config.BREVO_API_KEY},
                             json={"sender": {"name": name or "NUVORA", "email": address}, "to": [{"email": to}],
                                   "subject": subject, "htmlContent": html, "textContent": text})
    return requests.post("https://api.resend.com/emails", timeout=15, headers={"Authorization": f"Bearer {config.RESEND_API_KEY}"},
                         json={"from": config.EMAIL_FROM, "to": [to], "subject": subject, "html": html, "text": text})

def _deliver(to, subject, html, text):
    try:
        r = _post(to, subject, html, text)
        ok, detail = r.ok, None if r.ok else r.text[:500]
    except requests.RequestException as e:
        ok, detail = False, type(e).__name__
    try:
        _record(to, subject, "sent" if ok else "failed", detail)
    except Exception:
        logging.exception("email log failed")

def send(to, subject, greeting, paragraphs, cta=None):
    """Queue an email; it leaves only after the current transaction commits."""
    html = _html(greeting, paragraphs, cta)
    text = "\n\n".join([greeting, *paragraphs, *([f"{cta[0]}: {cta[1]}"] if cta else [])])
    if to.endswith(".example"):   # reserved domain used by the demo accounts
        db.after_commit(lambda: _record(to, subject, "not_sent", "Demo address"))
    elif live():
        db.after_commit(lambda: threading.Thread(target=_deliver, args=(to, subject, html, text), daemon=True).start())
    else:
        db.after_commit(lambda: _record(to, subject, "not_sent", "Email sending is turned off"))
