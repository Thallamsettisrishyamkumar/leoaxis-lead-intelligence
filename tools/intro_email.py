"""
Builds the LeoAxis "who we are / services" branded HTML intro email --
the one meant to be sent from shyam@leoaxis.com to prospective clients,
styled in LeoAxis's own navy/teal/gold colors (not the blue template it
was originally modeled on).

Usage:
    from tools.intro_email import build_intro_email_html
    html = build_intro_email_html(client_name="Arunachalam Caterers")
"""

_GREETING_ROW = """
<tr>
<td style="padding:26px 40px 0 40px;">
<p style="margin:0;color:#0B1220;font-size:15px;">Hi {client_name} team,</p>
</td>
</tr>
"""

_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>LeoAxis Technologies - Your Trusted Digital & AI Partner</title>
</head>
<body style="margin:0;padding:0;background-color:#eef1f6;font-family:Arial, Helvetica, sans-serif;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:#eef1f6;padding:28px 0;">
<tr>
<td align="center">

<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:600px;max-width:600px;background-color:#ffffff;border-radius:14px;overflow:hidden;box-shadow:0 4px 18px rgba(11,18,32,0.08);">

<tr>
<td style="background-color:#0B1220;padding:38px 40px 32px 40px;text-align:center;">
<p style="margin:0 0 10px 0;color:#94a3b8;font-size:13px;letter-spacing:1.5px;text-transform:uppercase;">Empowering Your Business Through Technology</p>
<p style="margin:0;color:#2DD4BF;font-size:32px;font-weight:bold;letter-spacing:1px;">LEOAXIS TECHNOLOGIES</p>
</td>
</tr>
{greeting_row}
<tr>
<td style="padding:26px 40px 8px 40px;">
<p style="margin:0 0 14px 0;color:#0B1220;font-size:20px;font-weight:bold;">Welcome to LeoAxis Technologies</p>
<p style="margin:0 0 14px 0;color:#475569;font-size:14px;line-height:1.7;">
We're a technology partner based in Hyderabad, building websites, apps, and AI-driven tools for businesses that want real results, not just a polished-looking website.
</p>
<p style="margin:0;color:#475569;font-size:14px;line-height:1.7;">
From your first landing page to a full AI-powered lead pipeline, our team of developers, designers, and digital strategists works directly with you to turn your goals into something live, working, and measurable.
</p>
</td>
</tr>

<tr>
<td style="padding:22px 40px 8px 40px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:#f0fdfa;border:1px solid #99f6e4;border-radius:12px;">
<tr>
<td style="padding:22px 26px;">
<p style="margin:0 0 12px 0;color:#0f766e;font-size:17px;font-weight:bold;">Why Choose LeoAxis?</p>
<table role="presentation" cellpadding="0" cellspacing="0">
<tr><td style="color:#0B1220;font-size:14px;line-height:1.9;padding-bottom:2px;">&#8226;&nbsp; Custom-built solutions — never a copy-paste template</td></tr>
<tr><td style="color:#0B1220;font-size:14px;line-height:1.9;padding-bottom:2px;">&#8226;&nbsp; In-house AI tooling, including our own lead intelligence platform</td></tr>
<tr><td style="color:#0B1220;font-size:14px;line-height:1.9;padding-bottom:2px;">&#8226;&nbsp; Transparent pricing, clear timelines, no hidden scope creep</td></tr>
<tr><td style="color:#0B1220;font-size:14px;line-height:1.9;padding-bottom:2px;">&#8226;&nbsp; 20+ live client projects across food, education, healthcare, retail & more</td></tr>
<tr><td style="color:#0B1220;font-size:14px;line-height:1.9;">&#8226;&nbsp; Direct access to the team building your project — no call-center layer</td></tr>
</table>
</td>
</tr>
</table>
</td>
</tr>

<tr>
<td style="padding:30px 40px 6px 40px;text-align:center;">
<p style="margin:0;color:#94a3b8;font-size:13px;letter-spacing:1.5px;text-transform:uppercase;">Our Services</p>
</td>
</tr>
<tr>
<td style="padding:14px 40px 0 40px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">
<tr>
<td width="48%" valign="top" style="border:1px solid #e2e8f0;border-radius:10px;padding:18px 20px;">
<p style="margin:0 0 6px 0;color:#0f766e;font-size:15px;font-weight:bold;">Web &amp; App Development</p>
<p style="margin:0;color:#64748b;font-size:13px;line-height:1.6;">Professional, fast, mobile-ready websites and applications built for real business outcomes.</p>
</td>
<td width="4%"></td>
<td width="48%" valign="top" style="border:1px solid #e2e8f0;border-radius:10px;padding:18px 20px;">
<p style="margin:0 0 6px 0;color:#0f766e;font-size:15px;font-weight:bold;">Digital Marketing</p>
<p style="margin:0;color:#64748b;font-size:13px;line-height:1.6;">SEO, social presence, and campaigns that turn traffic into real, trackable leads.</p>
</td>
</tr>
<tr><td colspan="3" style="height:16px;"></td></tr>
<tr>
<td width="48%" valign="top" style="border:1px solid #e2e8f0;border-radius:10px;padding:18px 20px;">
<p style="margin:0 0 6px 0;color:#0f766e;font-size:15px;font-weight:bold;">AI Solutions</p>
<p style="margin:0;color:#64748b;font-size:13px;line-height:1.6;">Practical AI tooling built around your actual workflow — not a generic chatbot bolt-on.</p>
</td>
<td width="4%"></td>
<td width="48%" valign="top" style="border:1px solid #e2e8f0;border-radius:10px;padding:18px 20px;">
<p style="margin:0 0 6px 0;color:#0f766e;font-size:15px;font-weight:bold;">IT Training &amp; Support</p>
<p style="margin:0;color:#64748b;font-size:13px;line-height:1.6;">Hands-on training and reliable ongoing support for teams adopting new tools.</p>
</td>
</tr>
</table>
</td>
</tr>

<tr>
<td style="padding:30px 40px 6px 40px;text-align:center;">
<a href="https://www.leoaxis.com/portfolio" target="_blank" style="display:inline-block;background-color:#F5A623;color:#0B1220;font-size:14px;font-weight:bold;text-decoration:none;padding:13px 32px;border-radius:8px;">View Our Portfolio</a>
</td>
</tr>

<tr>
<td style="padding:30px 40px 6px 40px;text-align:center;">
<p style="margin:0;color:#94a3b8;font-size:13px;letter-spacing:1.5px;text-transform:uppercase;">Request a Free Consultation</p>
<p style="margin:8px 0 0 0;color:#0B1220;font-size:18px;font-weight:bold;">Get In Touch With Us</p>
</td>
</tr>
<tr>
<td style="padding:16px 40px 34px 40px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #e2e8f0;border-radius:10px;">
<tr>
<td width="50%" style="padding:16px 20px;border-bottom:1px solid #e2e8f0;border-right:1px solid #e2e8f0;">
<p style="margin:0 0 4px 0;color:#94a3b8;font-size:12px;">Email</p>
<p style="margin:0;color:#0B1220;font-size:14px;"><a href="mailto:shyam@leoaxis.com" style="color:#0f766e;text-decoration:none;">shyam@leoaxis.com</a></p>
</td>
<td width="50%" style="padding:16px 20px;border-bottom:1px solid #e2e8f0;">
<p style="margin:0 0 4px 0;color:#94a3b8;font-size:12px;">Phone / WhatsApp</p>
<p style="margin:0;color:#0B1220;font-size:14px;">+91 96180 76715</p>
</td>
</tr>
<tr>
<td width="50%" style="padding:16px 20px;border-right:1px solid #e2e8f0;">
<p style="margin:0 0 4px 0;color:#94a3b8;font-size:12px;">Website</p>
<p style="margin:0;color:#0B1220;font-size:14px;"><a href="https://www.leoaxis.com" style="color:#0f766e;text-decoration:none;">www.leoaxis.com</a></p>
</td>
<td width="50%" style="padding:16px 20px;">
<p style="margin:0 0 4px 0;color:#94a3b8;font-size:12px;">Address</p>
<p style="margin:0;color:#0B1220;font-size:14px;">Hyderabad, India</p>
</td>
</tr>
</table>
</td>
</tr>

<tr>
<td style="background-color:#f8fafc;padding:18px 40px;text-align:center;border-top:1px solid #e2e8f0;">
<p style="margin:0;color:#94a3b8;font-size:12px;">&copy; 2026 LeoAxis Technologies &nbsp;|&nbsp; <a href="https://www.leoaxis.com" style="color:#94a3b8;">www.leoaxis.com</a></p>
</td>
</tr>

</table>
</td>
</tr>
</table>
</body>
</html>
"""


def build_intro_email_html(client_name: str = "") -> str:
    """
    Returns the full HTML for the LeoAxis intro/services email.

    If client_name is given, a short personalized greeting line is added
    right under the header ("Hi <name> team,"); otherwise that row is
    left out and the email opens straight into the "Welcome to LeoAxis
    Technologies" section.
    """

    greeting_row = _GREETING_ROW.format(client_name=client_name.strip()) if client_name.strip() else ""
    return _TEMPLATE.format(greeting_row=greeting_row)


def build_intro_email_plaintext(client_name: str = "") -> str:
    """Plain-text fallback part for the multipart email (some inboxes/
    spam filters prefer mail that isn't HTML-only)."""

    greeting = f"Hi {client_name.strip()} team,\n\n" if client_name.strip() else ""

    return f"""{greeting}Welcome to LeoAxis Technologies

We're a technology partner based in Hyderabad, building websites, apps, and AI-driven tools for businesses that want real results, not just a polished-looking website.

Why Choose LeoAxis?
- Custom-built solutions -- never a copy-paste template
- In-house AI tooling, including our own lead intelligence platform
- Transparent pricing, clear timelines, no hidden scope creep
- 20+ live client projects across food, education, healthcare, retail & more
- Direct access to the team building your project -- no call-center layer

Our Services
- Web & App Development
- Digital Marketing
- AI Solutions
- IT Training & Support

Portfolio: https://www.leoaxis.com/portfolio

Get In Touch
Email: shyam@leoaxis.com
Phone / WhatsApp: +91 96180 76715
Website: www.leoaxis.com

LeoAxis Technologies
"""
