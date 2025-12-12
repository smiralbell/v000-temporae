"""Metadata extraction and normalization."""
from typing import Dict, Any, Optional
import hashlib
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


def extract_basic_metadata(raw_document: Dict[str, Any], source_type: str) -> Dict[str, Any]:
    """
    Extract basic metadata from raw document data.
    
    Args:
        raw_document: Raw document data from API
        source_type: Type of source ('notion', 'google_drive', 'slack', etc.)
    
    Returns:
        Normalized metadata dict
    """
    metadata = {
        'source_type': source_type,
        'extracted_at': datetime.utcnow().isoformat()
    }
    
    if source_type == 'notion':
        metadata.update({
            'page_id': raw_document.get('page_id'),
            'url': raw_document.get('url', ''),
            'created_time': raw_document.get('created_time'),
            'last_edited_time': raw_document.get('last_edited_time'),
            'blocks_count': raw_document.get('blocks_count', 0)
        })
    elif source_type == 'google_drive':
        metadata.update({
            'file_id': raw_document.get('file_id'),
            'url': raw_document.get('url', ''),
            'mime_type': raw_document.get('mime_type'),
            'file_size': raw_document.get('size', 0),
            'created_time': raw_document.get('created_time'),
            'modified_time': raw_document.get('modified_time')
        })
    elif source_type == 'slack':
        metadata.update({
            'channel_id': raw_document.get('channel_id'),
            'message_ts': raw_document.get('message_ts'),
            'user': raw_document.get('user', ''),
            'timestamp': raw_document.get('timestamp')
        })
    
    return metadata


def normalize_document_metadata(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize document metadata to standard format.
    
    Args:
        data: Raw metadata dict
    
    Returns:
        Normalized metadata
    """
    normalized = {
        'title': data.get('title', 'Untitled'),
        'source_id': data.get('page_id') or data.get('file_id') or data.get('message_ts', ''),
        'url': data.get('url', ''),
        'mime_type': data.get('mime_type', ''),
        'file_size': data.get('size') or data.get('file_size', 0),
        'created_at': data.get('created_time') or data.get('created_at'),
        'updated_at': data.get('last_edited_time') or data.get('modified_time') or data.get('updated_at'),
        'content_length': len(data.get('content', ''))
    }
    
    # Add source-specific metadata
    if 'page_id' in data:
        normalized['notion_page_id'] = data['page_id']
    if 'file_id' in data:
        normalized['gdrive_file_id'] = data['file_id']
    if 'message_ts' in data:
        normalized['slack_message_ts'] = data['message_ts']
        normalized['slack_channel_id'] = data.get('channel_id')
    
    return normalized


def calculate_content_hash(content: str) -> str:
    """
    Calculate SHA256 hash of content.
    
    Args:
        content: Content string
    
    Returns:
        SHA256 hash hex string
    """
    return hashlib.sha256(content.encode('utf-8')).hexdigest()

