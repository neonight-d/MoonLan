"""Alarm notifications: email, Telegram and Syslog.

No new dependencies: SMTP via smtplib, Telegram Bot API via
urllib.request, Syslog via a plain UDP socket. Channel errors are
logged and never propagate into the monitoring loops. Secrets from the
config are never written to the log, and neither is a person's address
(v0.8.4): the log is read by more people than the ones whose mailbox
it is.

Who gets an alarm (v0.8.4): on each channel set up on the server, the
shared recipients (Settings → shared recipients) when the shared table
sends that alarm type there, and every confirmed, enabled personal
subscription whose set of alarm types has it (moonlan/subscriptions.py).
An address in both gets one message. Repeats and flapping are damped
once, for everybody: a subscription does not get round them.

What a notification says (v0.8.15): three lines — the head word and
the title of the alarm type, what it is about by the names people know
it by (alarm_names.py, handed in by server.py as `names`), and the
text, with how long the alarm lasted when it clears. A mail's subject
is the first line with a short form of the second; syslog gets one
line with the type's code in it, for filters. Telegram stays within
its 4096 characters by cutting names, not the message. The demo logs
the single line MoonLan always sent instead.

Telegram (v0.8.16): the first line has a mark of its kind — 🔴 🟠 🔵,
✅ for a clear, 🔁 for flapping — and is bold, in the Bot API's HTML
(parse_mode "HTML"), for the alarms and a channel's check only; what is
put in is escaped. Should Telegram refuse the markup, the same message
goes once as plain text, as before, with a warning in the log. A mail
and syslog stay plain text.

Channel check from the command line:

    python -m moonlan.notify --test

sends a test message to every enabled channel and prints a per-channel
result.
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import re
import smtplib
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from email.message import EmailMessage

from .alarm_texts import LANGUAGES, TELEGRAM_LIMIT, compose, one_line
from .config import Config, NotificationsConfig

log = logging.getLogger(__name__)

SEND_TIMEOUT = 10  # seconds per channel operation
SYSLOG_FACILITY = 16  # local0
SYSLOG_SEVERITY = {"critical": 2, "warning": 4, "info": 6}
# The Bot API, unless notifications.telegram.api_url names another — a
# local Bot API server, or a stand-in for a test
TELEGRAM_API = "https://api.telegram.org"
# The mark of a Telegram notification's first line (v0.8.16)
MARKS = {
    "critical": "🔴", "warning": "🟠", "info": "🔵",
    "cleared": "✅", "flapping": "🔁",
}
# what the Bot API says when it cannot read a message's markup
UNPARSED = "can't parse entities"
# An address Telegram shows as code (v0.8.17): not a link, copied with a
# tap. IPv4 — four numbers 0-255 with no digit or dot around (a full
# stop after one still ends a sentence), so an OID or a version is not
# one, and a mask after it stays outside; a MAC — six pairs of hex
# digits with colons, in either case. A time or a port has no match.
_OCTET = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
ADDRESS = re.compile(
    rf"(?<![\d.]){_OCTET}(?:\.{_OCTET}){{3}}(?!\d|\.\d)"
    r"|(?<![\w:])[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}(?!\w|:\w)"
)


def mark(severity: str, cleared: bool = False, head: str | None = None) -> str:
    """The mark of a notification: its kind, a clear or flapping"""
    if head is not None:
        return MARKS.get(head.lower(), MARKS["info"])
    return MARKS["cleared"] if cleared else MARKS.get(severity, MARKS["info"])


def addresses_as_code(line: str) -> str:
    """An escaped line with its IPv4 and MAC addresses in <code>: there
    is no &, < or > in an address, so the escaping stays whole"""
    return ADDRESS.sub(lambda found: f"<code>{found.group()}</code>", line)


def telegram_html(lines: list[str], sign: str) -> str:
    """A Telegram message in the Bot API's HTML: the mark and the first
    line in bold, the rest as it is with the addresses as code —
    everything escaped"""
    first, *rest = lines
    return "\n".join([f"{sign} <b>{html.escape(first, quote=False)}</b>",
                      *(addresses_as_code(html.escape(line, quote=False))
                        for line in rest)])


def visible_length(text: str) -> int:
    """A message's length as Telegram counts it: UTF-16 code units"""
    return len(text.encode("utf-16-le")) // 2


def check_html(text: str) -> str:
    """A channel's check in Telegram: marked and bold like an alarm"""
    return telegram_html([text], MARKS["info"])


def format_text(
    alarm_type: str,
    subject: str,
    severity: str,
    message: str,
    cleared: bool,
    head: str | None = None,
    lang: str = "en",
) -> str:
    """The single line: [MoonLan] CRITICAL <type>: <subject> — <text>"""
    return one_line(alarm_type, subject, severity, message, cleared, head, lang)


def channel_state(cfg: NotificationsConfig) -> dict[str, dict]:
    """Is each channel set up on the server, and if not, why not:
    {"ready": True} or {"ready": False, "why": "off" | "no_server" |
    "no_token"}. Nothing about how it is set up — the page is told
    this and no more."""

    def state(enabled: bool, configured: bool, missing: str) -> dict:
        if not enabled:
            return {"ready": False, "why": "off"}
        if not configured:
            return {"ready": False, "why": missing}
        return {"ready": True}

    return {
        "email": state(cfg.email.enabled, bool(cfg.email.smtp_host), "no_server"),
        "telegram": state(cfg.telegram.enabled, bool(cfg.telegram.bot_token),
                          "no_token"),
        "syslog": state(cfg.syslog.enabled, True, ""),
    }


@dataclass(frozen=True)
class Recipient:
    """An address on a channel, and whose: a personal subscription's
    account id, or None for a shared recipient. Syslog has one
    recipient with no address: the server in config.yaml."""

    address: str
    user_id: int | None = None
    # the language of this recipient's notifications; None — the shared
    # channels' (notifications.language)
    lang: str | None = None

    def who(self) -> str:
        """For the log: never the address"""
        return f"user #{self.user_id}" if self.user_id is not None else "a shared recipient"


def by_language(recipients: list[Recipient], shared: str) -> dict[str, list[Recipient]]:
    """The recipients by the language their notifications are in: their
    own, or the shared channels' when they have none"""
    out: dict[str, list[Recipient]] = {}
    for recipient in recipients:
        lang = recipient.lang if recipient.lang in LANGUAGES else shared
        out.setdefault(lang, []).append(recipient)
    return out


class Notifier:
    """Routes alarm events to the channels listed in alarm_notify.

    In demo mode nothing leaves the machine: every would-be delivery is
    logged as "NOTIFY (demo): …" instead.
    """

    def __init__(self, config: Config, demo: bool = False):
        self._cfg = config.notifications
        self._routing = config.alarm_notify
        self._demo = demo
        # Personal subscriptions (v0.8.4): (channel, alarm type) ->
        # [Recipient] — confirmed and enabled ones, of enabled accounts.
        # server.py sets it; None — nobody's.
        self.personal = None
        # () -> a names function for one notification (alarm_names.py);
        # server.py sets it. None — addresses, as the journal has them.
        self.names = None
        # (type, subject, cleared) -> unix time of the last delivery.
        # Raises and clears are throttled separately so a clear arriving
        # right after a raise is not swallowed by the cooldown.
        self._last_sent: dict[tuple[str, str, bool], float] = {}

    def ready(self, channel: str) -> bool:
        return channel_state(self._cfg)[channel]["ready"]

    def shared(self, channel: str) -> list[Recipient]:
        """The shared recipients of a channel (Settings)"""
        if channel == "email":
            return [Recipient(a) for a in self._cfg.email.mail_to]
        if channel == "telegram":
            return [Recipient(str(c)) for c in self._cfg.telegram.chat_ids]
        return [Recipient("")]

    def plan(self, alarm_type: str) -> dict[str, list[Recipient]]:
        """Who gets this alarm type, per channel set up on the server:
        the shared recipients when the table sends it there, and the
        personal subscriptions that chose it. One message per address."""
        routed = self._routing.get(alarm_type, [])
        out: dict[str, list[Recipient]] = {}
        for channel in ("email", "telegram", "syslog"):
            if not self.ready(channel):
                continue
            recipients = self.shared(channel) if channel in routed else []
            if channel != "syslog" and self.personal is not None:
                recipients += self.personal(channel, alarm_type)
            seen: set[str] = set()
            unique = []
            for r in recipients:
                key = r.address.lower() if channel == "email" else r.address
                if key not in seen:
                    seen.add(key)
                    unique.append(r)
            if unique:
                out[channel] = unique
        return out

    async def notify(
        self,
        alarm_type: str,
        subject: str,
        severity: str,
        message: str = "",
        cleared: bool = False,
        head: str | None = None,
        display: str | None = None,
        raised_at: float | None = None,
    ) -> None:
        """head overrides the head word (FLAPPING); display is the
        subject in the demo's line (e.g. "10.1.0.10 LAG Gi0/1+Gi0/2");
        raised_at — when a clearing alarm was raised, for how long it
        lasted."""
        if self._demo:
            if self._routing.get(alarm_type):
                log.info("NOTIFY (demo): %s", format_text(
                    alarm_type, display or subject, severity, message, cleared,
                    head, self.language(),
                ))
            return
        # the personal subscriptions are read from the database
        plan = await asyncio.to_thread(self.plan, alarm_type)
        if not plan:
            return
        key = (alarm_type, subject, head or cleared)
        now = time.time()
        if now - self._last_sent.get(key, 0) < self._cfg.cooldown_seconds:
            return
        self._last_sent[key] = now
        event = {
            "alarm_type": alarm_type, "subject": subject, "severity": severity,
            "message": message, "cleared": cleared, "head": head,
            "raised_at": raised_at, "now": now,
        }
        names = await asyncio.to_thread(self.namer)
        shared = self.language()
        # one text per language the recipients of this event need, not
        # one per recipient: two at most
        await asyncio.gather(*(
            asyncio.to_thread(self.send_channel, channel, group, event, names, lang)
            for channel, recipients in plan.items()
            for lang, group in by_language(recipients, shared).items()
        ))

    def language(self) -> str:
        """The language of the shared channels, read at every
        notification: a change in Settings holds at once"""
        lang = self._cfg.language
        return lang if lang in LANGUAGES else "en"

    def namer(self):
        """A names function for one notification, or None. A failure
        to read the names costs the names, never the notification."""
        if self.names is None:
            return None
        try:
            return self.names()
        except Exception as exc:  # noqa: BLE001 — addresses will do
            log.warning("Notification names could not be read: %s", exc)
            return None

    def send_channel(self, channel: str, recipients: list[Recipient],
                     event: dict, names=None, lang: str | None = None) -> None:
        """One alarm event to recipients of one channel, in the
        channel's own form and one language"""
        lang = lang or self.language()
        severity = event["severity"]
        if channel == "telegram":
            # the mark and its space count against the limit too
            sign = mark(severity, event.get("cleared", False), event.get("head"))
            notice = compose(**event, lang=lang, names=names,
                             limit=TELEGRAM_LIMIT - visible_length(sign) - 1)
            text = notice.text()
            self.deliver(channel, recipients, text, severity,
                         html=telegram_html(text.splitlines(), sign))
            return
        notice = compose(**event, lang=lang, names=names)
        if channel == "email":
            self.deliver(channel, recipients, notice.text(), severity,
                         notice.mail_subject)
        else:
            self.deliver(channel, recipients, notice.syslog, severity)

    def deliver(self, channel: str, recipients: list[Recipient], text: str,
                severity: str = "info", subject: str | None = None,
                html: str | None = None) -> int:
        """One message to each recipient; a failure is logged with the
        channel and whose it was, never the address, and does not stop
        the rest. Returns how many failed. `html` — the same message in
        the Bot API's HTML, which Telegram is sent when given."""
        failures = self.send_each(channel, recipients, text, severity, subject,
                                  html=html)
        for recipient, error in failures:
            # exception text only: URLError/SMTPException do not carry
            # the token or password
            log.error("Notification via %s to %s failed: %s", channel,
                      recipient.who(), error)
        return len(failures)

    # ---------- channels (synchronous, run in to_thread) ----------

    def send(self, channel: str, text: str, severity: str = "info",
             html: str | None = None) -> None:
        """A message to the shared recipients of a channel; the first
        failure is raised (notify --test)"""
        if channel not in ("email", "telegram", "syslog"):
            raise ValueError(f"unknown notification channel: {channel}")
        failures = self.send_each(channel, self.shared(channel), text, severity,
                                  html=html)
        if failures:
            raise failures[0][1]

    def send_each(self, channel: str, recipients: list[Recipient], text: str,
                  severity: str = "info", subject: str | None = None,
                  html: str | None = None,
                  ) -> list[tuple[Recipient, Exception]]:
        """[(recipient, exception)] of the ones that failed"""
        if channel == "email":
            return self._send_email(recipients, text, subject)
        if channel == "telegram":
            return self._send_telegram(recipients, text, html)
        if channel == "syslog":
            try:
                self._send_syslog(text, severity)
            except Exception as exc:  # noqa: BLE001 — reported, not raised
                return [(recipients[0] if recipients else Recipient(""), exc)]
            return []
        raise ValueError(f"unknown notification channel: {channel}")

    def _send_email(self, recipients: list[Recipient], text: str,
                    subject: str | None = None,
                    ) -> list[tuple[Recipient, Exception]]:
        """One message per address over one connection: nobody sees
        who else gets it, and a refused address refuses only itself"""
        cfg = self._cfg.email
        if not recipients:
            return []
        failures = []
        sent: set[int] = set()
        try:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port,
                              timeout=SEND_TIMEOUT) as smtp:
                if cfg.starttls:
                    smtp.starttls()
                if cfg.username:
                    smtp.login(cfg.username, cfg.password)
                for recipient in recipients:
                    msg = EmailMessage()
                    msg["Subject"] = subject or text
                    msg["From"] = cfg.mail_from
                    msg["To"] = recipient.address
                    msg.set_content(text)
                    try:
                        smtp.send_message(msg)
                        sent.add(id(recipient))
                    except smtplib.SMTPServerDisconnected:
                        raise
                    except (smtplib.SMTPException, OSError) as exc:
                        failures.append((recipient, exc))
        except (smtplib.SMTPException, OSError) as exc:
            # the server, not an address: whoever was not reached yet
            done = sent | {id(r) for r, _ in failures}
            failures += [(r, exc) for r in recipients if id(r) not in done]
        return failures

    def telegram_call(self, method: str, payload: dict | None = None,
                      timeout: float = SEND_TIMEOUT) -> dict:
        """One Bot API call; the answer's JSON. The URL carries the
        token, so it is never part of an error that is raised."""
        cfg = self._cfg.telegram
        base = (cfg.api_url or TELEGRAM_API).rstrip("/")
        request = urllib.request.Request(
            f"{base}/bot{cfg.bot_token}/{method}",
            data=json.dumps(payload or {}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8") or "{}")

    def _send_telegram(self, recipients: list[Recipient], text: str,
                       html: str | None = None,
                       ) -> list[tuple[Recipient, Exception]]:
        failures = []
        for recipient in recipients:
            try:
                self._send_telegram_one(recipient, text, html)
            except Exception as exc:  # noqa: BLE001 — one chat, not all
                failures.append((recipient, exc))
        return failures

    def _send_telegram_one(self, recipient: Recipient, text: str,
                           html: str | None) -> None:
        """The message in HTML when there is one; refused for its markup,
        the same message once more as plain text — it is not lost"""
        if html is None:
            self.telegram_call("sendMessage", {"chat_id": recipient.address, "text": text})
            return
        try:
            self.telegram_call("sendMessage", {
                "chat_id": recipient.address, "text": html, "parse_mode": "HTML",
            })
        except urllib.error.HTTPError as exc:
            said = _description(exc)
            if exc.code != 400 or UNPARSED not in said:
                raise
            log.warning("Telegram refused the markup of a notification to %s "
                        "(%s): sent as plain text", recipient.who(), said)
            self.telegram_call("sendMessage", {"chat_id": recipient.address, "text": text})

    def _send_syslog(self, text: str, severity: str) -> None:
        cfg = self._cfg.syslog
        pri = SYSLOG_FACILITY * 8 + SYSLOG_SEVERITY.get(severity, 6)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.sendto(f"<{pri}>moonlan: {text}".encode(), (cfg.host, cfg.port))


def _description(exc: urllib.error.HTTPError) -> str:
    """The Bot API's own words for a refusal, "" when it gave none"""
    try:
        return json.loads(exc.read().decode("utf-8")).get("description", "") or ""
    except Exception:  # noqa: BLE001 — the status then
        return ""


def _test() -> int:
    """--test: one message to every enabled channel, result per channel."""
    from .config import load_config
    from .settings import overlay, read_rows

    config = load_config()
    # the shared recipients are Settings now (v0.8.4): in the database
    if not config.demo:
        overlay(config, read_rows(config.db_path))
    notifier = Notifier(config)
    text = format_text("test", "notify --test", "info", "channel check", False)
    states = channel_state(config.notifications)
    failures = 0
    tested = 0
    for name in ("email", "telegram", "syslog"):
        if not states[name]["ready"]:
            print(f"{name}: disabled")
            continue
        tested += 1
        try:
            notifier.send(name, text, "info", html=check_html(text))
            print(f"{name}: OK")
        except Exception as exc:  # noqa: BLE001 — report and keep testing
            print(f"{name}: FAILED ({exc})")
            failures += 1
    if not tested:
        print("No channels are enabled in config.yaml (notifications section).")
    return 1 if failures else 0


if __name__ == "__main__":
    import sys

    if "--test" in sys.argv:
        sys.exit(_test())
    print("usage: python -m moonlan.notify --test")
    sys.exit(2)
