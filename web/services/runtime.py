"""Lifecycle support for the local application, independent of grading logic."""
import logging
import re
from logging.handlers import RotatingFileHandler
from filelock import FileLock, Timeout
from web import config

def redact(message):
    message = re.sub(r'(https://[^\s]+/hook/)[A-Za-z0-9-]+',r'\1[redacted]',message)
    message = re.sub(r'(?i)((?:api_?key|access_token|token|crumb)=)[^&\s]+',r'\1[redacted]',message)
    return re.sub(r'(?i)(Bearer\s+)[A-Za-z0-9._-]+',r'\1[redacted]',message)

class RedactingFormatter(logging.Formatter):
    def format(self,record):
        return redact(super().format(record))

class SecretFilter(logging.Filter):
    def filter(self, record):
        message = record.getMessage()
        message = re.sub(r'(https://[^\s]+/hook/)[A-Za-z0-9-]+',r'\1[redacted]',message)
        message = re.sub(r'(?i)((?:api_?key|access_token|token|crumb)=)[^&\s]+',r'\1[redacted]',message)
        message = re.sub(r'(?i)(Bearer\s+)[A-Za-z0-9._-]+',r'\1[redacted]',message)
        record.msg, record.args = message, ()
        return True


def configure_logging():
    config.LOG_DIR.mkdir(parents=True,exist_ok=True)
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler,'zq_runtime',False):
            root.removeHandler(handler)
            handler.close()
    handler = RotatingFileHandler(config.LOG_DIR / 'application.log',maxBytes=5*1024*1024,backupCount=3,encoding='utf-8')
    handler.zq_runtime = True
    handler.addFilter(SecretFilter())
    handler.setFormatter(RedactingFormatter('%(asctime)s %(levelname)s %(name)s %(message)s'))
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    logging.getLogger('httpx').setLevel(logging.WARNING)


def acquire_runtime_lock():
    config.DB_PATH.parent.mkdir(parents=True,exist_ok=True)
    lock = FileLock(str(config.DB_PATH)+'.runtime.lock')
    try:
        lock.acquire(timeout=0)
    except Timeout as exc:
        raise RuntimeError('该数据库已有应用实例运行；请使用现有服务或配置独立的 ZQ_DATA_DIR') from exc
    return lock


def close_runtime_logging():
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler,'zq_runtime',False):
            root.removeHandler(handler)
            handler.close()
