"""Logging utilities."""
import logging
import sys
from typing import Optional


def setup_logging(
    log_level: str = "INFO",
    use_json: bool = False
):
    """Setup logging configuration."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    
    if use_json:
        # JSON logging for production
        import json
        import datetime
        
        class JSONFormatter(logging.Formatter):
            def format(self, record):
                log_entry = {
                    "timestamp": datetime.datetime.utcnow().isoformat(),
                    "level": record.levelname,
                    "logger": record.name,
                    "message": record.getMessage(),
                }
                if record.exc_info:
                    log_entry["exception"] = self.formatException(record.exc_info)
                return json.dumps(log_entry)
        
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JSONFormatter())
    else:
        # Simple format for development with more detail
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        handler.setFormatter(formatter)
    
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    # Clear existing handlers to avoid duplicates
    root_logger.handlers = []
    root_logger.addHandler(handler)
    
    # Ensure specific loggers are at least INFO level (or DEBUG if requested)
    backend_loggers = [
        "backend",
        "backend.src",
        "backend.src.connectors",
        "backend.src.connectors.providers",
        "backend.src.connectors.providers.notion_connector",
        "backend.src.extractors",
        "backend.src.extractors.content_extractor",
        "backend.src.chunking",
        "backend.src.embeddings",
        "backend.src.vector",
        "backend.src.repositories",
        "backend.src.api.routers"
    ]
    
    for logger_name in backend_loggers:
        logger_obj = logging.getLogger(logger_name)
        logger_obj.setLevel(level)
        logger_obj.propagate = True  # Ensure logs propagate to root
    
    # Print confirmation to stderr (always visible)
    print(f"\n{'='*60}", file=sys.stderr)
    print(f"[LOGGING] Logging configured: level={log_level.upper()}, json={use_json}", file=sys.stderr)
    print(f"[LOGGING] Backend loggers configured: {len(backend_loggers)} loggers", file=sys.stderr)
    print(f"{'='*60}\n", file=sys.stderr)


def get_logger(name: str) -> logging.Logger:
    """Get a logger instance."""
    return logging.getLogger(name)


def sanitize_for_logging(data: any, max_length: int = 200) -> str:
    """Sanitize data for logging (truncate long strings, hide sensitive data)."""
    if isinstance(data, str):
        if len(data) > max_length:
            return data[:max_length] + "..."
        return data
    elif isinstance(data, dict):
        sanitized = {}
        sensitive_keys = ['password', 'token', 'api_key', 'secret', 'authorization']
        for key, value in data.items():
            if any(sensitive in key.lower() for sensitive in sensitive_keys):
                sanitized[key] = "***REDACTED***"
            else:
                sanitized[key] = sanitize_for_logging(value, max_length)
        return str(sanitized)
    elif isinstance(data, (list, tuple)):
        return str([sanitize_for_logging(item, max_length) for item in data[:5]])
    else:
        return str(data)

