import logging
import os
from logging.handlers import TimedRotatingFileHandler
from pythonjsonlogger import jsonlogger
from config import settings

def setup_logging():
    os.makedirs(settings.LOG_DIR, exist_ok=True)
    LOG_FILE_PATH = os.path.join(settings.LOG_DIR, "now_log.jsonl")

    formatter = jsonlogger.JsonFormatter(
        '%(asctime)s %(name)s %(levelname)s %(session_id)s %(type)s',
        json_ensure_ascii=False
    )
    handler = TimedRotatingFileHandler(
        LOG_FILE_PATH, when="midnight", interval=1, backupCount=7, encoding="utf-8", utc=False
    )
    handler.setFormatter(formatter)
    
    logger = logging.getLogger(settings.LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.handlers = []
    logger.addHandler(handler)
    return logger

logger = setup_logging()

def my_log(session_id: str, message: dict, type_: str = "info"):
    log_data = {"session_id": session_id, "type": type_}
    reserved_keys = ["asctime", "levelname", "name", "msg"]
    
    if isinstance(message, dict):
        for k in reserved_keys:
            message.pop(k, None)
        log_data.update(message)
    else:
        log_data["msg"] = str(message)
    
    # แก้ไขโดยใช้ logger.info() หรือ logger.error() โดยตรงตามสถานะ
    if message.get("status") == "error":
        logger.error("", extra=log_data)
    else:
        logger.info("", extra=log_data)