"""Application constants."""
import os

# File upload limits
MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE", 50 * 1024 * 1024))  # 50 MB default
MAX_FILE_SIZE_MB = MAX_FILE_SIZE / (1024 * 1024)
MIN_FILE_SIZE = 1  # Minimum 1 byte

# Allowed file extensions (security)
ALLOWED_EXTENSIONS = {
    # Documents
    '.pdf', '.docx', '.doc', '.xlsx', '.xls', '.pptx', '.ppt',
    # Text
    '.txt', '.csv', '.html', '.htm', '.md', '.markdown', '.json', '.xml',
    # Images (with OCR)
    '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif', '.webp',
    # OpenDocument (fallback to text)
    '.odt', '.ods', '.odp',
    # Other
    '.rtf', '.log'
}

# Allowed MIME types (security)
ALLOWED_MIME_TYPES = {
    # Documents
    'application/pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',  # DOCX
    'application/msword',  # DOC
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',  # XLSX
    'application/vnd.ms-excel',  # XLS
    'application/vnd.openxmlformats-officedocument.presentationml.presentation',  # PPTX
    'application/vnd.ms-powerpoint',  # PPT
    # Text
    'text/plain', 'text/csv', 'text/html', 'text/markdown',
    'application/json', 'application/xml', 'text/xml',
    # Images
    'image/jpeg', 'image/jpg', 'image/png', 'image/gif', 'image/bmp',
    'image/tiff', 'image/webp',
    # OpenDocument
    'application/vnd.oasis.opendocument.text',  # ODT
    'application/vnd.oasis.opendocument.spreadsheet',  # ODS
    'application/vnd.oasis.opendocument.presentation',  # ODP
    # Other
    'application/rtf'
}

# Blocked extensions (security - executable files, etc.)
BLOCKED_EXTENSIONS = {
    '.exe', '.dll', '.bat', '.cmd', '.com', '.scr', '.vbs', '.js', '.jar',
    '.app', '.deb', '.rpm', '.msi', '.sh', '.ps1', '.py', '.php', '.rb',
    '.pl', '.bin', '.so', '.dylib'
}

# Embedding configuration
EMBEDDING_DIMENSIONS = int(os.getenv("EMBEDDING_DIMENSIONS", 1536))  # OpenAI text-embedding-3-small
EMBEDDING_MAX_TEXT_LENGTH = int(os.getenv("EMBEDDING_MAX_TEXT_LENGTH", 8000))  # Max chars per embedding
EMBEDDING_MIN_TEXT_LENGTH = int(os.getenv("EMBEDDING_MIN_TEXT_LENGTH", 1))  # Min chars

# Chunking configuration
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", 2000))  # characters
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", 200))  # characters
MIN_CHUNK_SIZE = int(os.getenv("MIN_CHUNK_SIZE", 100))  # Minimum chunk size
MAX_CHUNKS_PER_DOCUMENT = int(os.getenv("MAX_CHUNKS_PER_DOCUMENT", 5000))  # Safety limit
MAX_CHUNK_SIZE = int(os.getenv("MAX_CHUNK_SIZE", 2000))  # Maximum chunk size

# Batch processing
BATCH_SIZE_EMBEDDINGS = int(os.getenv("BATCH_SIZE_EMBEDDINGS", 200))
MAX_CONCURRENT_EMBEDDINGS = int(os.getenv("MAX_CONCURRENT_EMBEDDINGS", 8))  # Parallel batches (aumentado de 3 a 8)
MAX_CONCURRENT_FILES = int(os.getenv("MAX_CONCURRENT_FILES", 20))  # Max parallel file processing in connectors (aumentado de 8 a 20 para más velocidad)

# Rate limiting
RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", 60))
RATE_LIMIT_PER_HOUR = int(os.getenv("RATE_LIMIT_PER_HOUR", 1000))

# Qdrant configuration
QDRANT_TIMEOUT = int(os.getenv("QDRANT_TIMEOUT", 30))  # seconds
MAX_RETRIES = int(os.getenv("MAX_RETRIES", 3))
RETRY_BACKOFF_FACTOR = float(os.getenv("RETRY_BACKOFF_FACTOR", 2.0))
QDRANT_BATCH_SIZE = int(os.getenv("QDRANT_BATCH_SIZE", 100))

# Database connection pool
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", 10))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", 20))
DB_POOL_TIMEOUT = int(os.getenv("DB_POOL_TIMEOUT", 30))  # seconds

# Processing timeouts
PARSING_TIMEOUT = int(os.getenv("PARSING_TIMEOUT", 300))  # 5 minutes
CHUNKING_TIMEOUT = int(os.getenv("CHUNKING_TIMEOUT", 60))  # 1 minute
EMBEDDING_TIMEOUT = int(os.getenv("EMBEDDING_TIMEOUT", 300))  # 5 minutes
QDRANT_INSERT_TIMEOUT = int(os.getenv("QDRANT_INSERT_TIMEOUT", 120))  # 2 minutes

# Job processing
MAX_CONCURRENT_JOBS = int(os.getenv("MAX_CONCURRENT_JOBS", 5))  # Max parallel document processing
JOB_TIMEOUT = int(os.getenv("JOB_TIMEOUT", 1800))  # 30 minutes max per job

# Connector-specific limits
GMAIL_MAX_MESSAGES = int(os.getenv("GMAIL_MAX_MESSAGES", 200))  # Max emails to sync per run
CALENDAR_MAX_EVENTS = int(os.getenv("CALENDAR_MAX_EVENTS", 200))  # Max events to sync per run

# PDF processing limits
MAX_PAGES_PER_DOCUMENT = os.getenv("MAX_PAGES_PER_DOCUMENT")  # None = sin límite, o número máximo
if MAX_PAGES_PER_DOCUMENT:
    MAX_PAGES_PER_DOCUMENT = int(MAX_PAGES_PER_DOCUMENT)
else:
    MAX_PAGES_PER_DOCUMENT = None  # Sin límite por defecto

