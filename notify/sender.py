import logging
import smtplib
import ssl
from email.message import EmailMessage

from jinja2 import TemplateError

from circle.schema import valid_address

MAX_ATTEMPTS = 3


class Mailer:
    def __init__(self, settings):
        self.settings = settings

    def send(self, address, subject, text, article=None, issue_url=None):
        """返回 sent、retry 或 rejected，单个地址异常不影响其他收件人。"""
        if not valid_address(address):
            logging.warning('跳过格式错误或不支持的收件地址')
            return 'rejected'
        cfg = self.settings
        try:
            message = EmailMessage()
            message['From'] = cfg.sender
            message['To'] = address
            message['Subject'] = ' '.join(subject.splitlines())
            message.set_content(text)
            if article and cfg.template:
                html = cfg.template.render(**article, website_title=cfg.title, github_issue_url=issue_url)
                message.add_alternative(html, subtype='html')
            with smtplib.SMTP(cfg.server, cfg.port, timeout=30) as server:
                if cfg.use_tls:
                    server.starttls(context=ssl.create_default_context())
                server.login(cfg.sender, cfg.password)
                server.sendmail(cfg.sender, address, message.as_string())
            return 'sent'
        except smtplib.SMTPAuthenticationError:
            raise
        except smtplib.SMTPResponseException as exc:
            logging.error('SMTP 投递失败，状态码 %d', exc.smtp_code)
            return 'rejected' if exc.smtp_code >= 500 else 'retry'
        except smtplib.SMTPRecipientsRefused as exc:
            logging.error('SMTP 拒绝收件人')
            return 'rejected' if exc.recipients.get(address, (0,))[0] >= 500 else 'retry'
        except (ValueError, TemplateError) as exc:
            logging.error('邮件内容或编码无效: %s', type(exc).__name__)
            return 'rejected'
        except OSError as exc:
            logging.error('邮件发送失败: %s', type(exc).__name__)
            return 'retry'

    def article(self, address, article, issue_url):
        body = (f"{article['title']}\n{article['link']}\n{article['summary']}\n{article['published']}\n\n"
                f"退订请在此 Issue 评论“退订”：{issue_url}")
        return self.send(address, f"{self.settings.title} の最新文章：{article['title']}",
                         body, article, issue_url)
