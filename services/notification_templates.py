def notification_email_template(
    customer_name: str,
    subject: str,
    status: str,
    token_number: int | None = None,
    service_name: str | None = None,
    estimated_wait_minutes: int | None = None,
    appointment_date: str | None = None,
    appointment_time: str | None = None,
) -> str:
    token_row = f"<tr><td>Token</td><td>#{token_number}</td></tr>" if token_number is not None else ""
    service_row = f"<tr><td>Service</td><td>{_escape(service_name or '')}</td></tr>" if service_name else ""
    wait_row = (
        f"<tr><td>Estimated wait</td><td>{estimated_wait_minutes} minutes</td></tr>"
        if estimated_wait_minutes is not None
        else ""
    )
    appointment_row = ""
    if appointment_date:
        appointment_row += f"<tr><td>Appointment date</td><td>{_escape(appointment_date)}</td></tr>"
    if appointment_time:
        appointment_row += f"<tr><td>Appointment time</td><td>{_escape(appointment_time)}</td></tr>"
    return f"""<!doctype html>
<html><body style="margin:0;background:#f4f7fb;font-family:Arial,sans-serif;color:#172b4d">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0">
<tr><td align="center" style="padding:32px 16px">
<table role="presentation" width="600" cellspacing="0" cellpadding="0" style="max-width:600px;width:100%;background:#fff;border-radius:12px;overflow:hidden">
<tr><td style="padding:24px;background:#173d70;color:#fff"><strong>Queuewise</strong></td></tr>
<tr><td style="padding:28px">
<h1 style="font-size:22px;margin:0 0 12px">{_escape(subject)}</h1>
<p>Hello {_escape(customer_name)},</p>
<table role="presentation" width="100%" cellspacing="0" cellpadding="8" style="border-collapse:collapse">
{token_row}{service_row}<tr><td>Status</td><td><strong>{_escape(status)}</strong></td></tr>{wait_row}{appointment_row}
</table>
<p style="margin-top:24px;color:#68778e">This is an automated queue update.</p>
</td></tr></table></td></tr></table></body></html>"""


def _escape(value: str) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#x27;")
    )
