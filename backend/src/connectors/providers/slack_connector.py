"""Slack connector provider for real sync operations."""
from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime
import httpx
import logging

from backend.src.extractors.content_extractor import extract_slack_content
from backend.src.extractors.metadata_extractor import extract_basic_metadata, normalize_document_metadata, calculate_content_hash
from backend.src.chunking.chunker import ChunkerService
from backend.src.embeddings.service import EmbeddingService
from backend.src.vector.qdrant_service import QdrantVectorService
from backend.src.repositories.document_repository import DocumentRepository
from backend.src.repositories.chunk_repository import ChunkRepository
from backend.src.services.progress_tracker import get_progress_tracker, SyncStep

logger = logging.getLogger(__name__)


class SlackConnector:
    """Slack connector for syncing messages."""
    
    def __init__(self, connector_db, decrypted_token: Dict[str, Any], db_session):
        """
        Initialize Slack connector.
        
        Args:
            connector_db: Connector database record
            decrypted_token: Decrypted OAuth token dict
            db_session: Database session
        """
        self.connector_db = connector_db
        self.access_token = decrypted_token.get('access_token')
        self.db = db_session
        self.tenant_id = connector_db.tenant_id
        self.connector_id = connector_db.id
        self.api_base = 'https://slack.com/api'
        
        # Initialize services
        self.chunker = ChunkerService(str(self.tenant_id))
        self.embedding_service = EmbeddingService(str(self.tenant_id))
        self.vector_service = QdrantVectorService()
    
    async def sync(self, sync_type: str = "full", max_results: Optional[int] = None) -> Dict[str, Any]:
        """
        Sync Slack messages with real-time progress tracking.
        
        Args:
            sync_type: 'full' or 'incremental'
        
        Returns:
            Dict with sync statistics
        """
        start_time = datetime.utcnow()
        
        logger.info(
            f"Starting Slack sync for connector {self.connector_id}",
            extra={
                "connector_id": str(self.connector_id),
                "sync_type": sync_type
            }
        )
        
        # Initialize progress tracker
        tracker = get_progress_tracker()
        await tracker.start_progress(
            tenant_id=str(self.tenant_id),
            connection_id=str(self.connector_id)
        )
        await tracker.append_log(
            str(self.tenant_id),
            str(self.connector_id),
            "Iniciando sincronización de Slack..."
        )
        
        stats = {
            "documents_found": 0,
            "documents_created": 0,
            "documents_updated": 0,
            "documents_deleted": 0,
            "metadata_extracted": 0,
            "signals_extracted": 0
        }
        
        try:
            # Step 1: List channels
            await tracker.update_progress(
                str(self.tenant_id),
                str(self.connector_id),
                step=SyncStep.COUNTING_DOCUMENTS
            )
            await tracker.append_log(
                str(self.tenant_id),
                str(self.connector_id),
                "Obteniendo lista de canales de Slack..."
            )
            
            channels = await self._list_channels()
            
            # Step 2: Get messages from each channel
            messages = []
            async with httpx.AsyncClient() as client:
                for channel in channels:
                    channel_messages = await self._get_channel_messages(client, channel['id'])
                    messages.extend(channel_messages)
            
            stats["documents_found"] = len(messages)
            
            await tracker.update_progress(
                str(self.tenant_id),
                str(self.connector_id),
                total_documents=len(messages),
                step=SyncStep.PROCESSING_DOCUMENTS
            )
            await tracker.append_log(
                str(self.tenant_id),
                str(self.connector_id),
                f"Encontrados {len(messages)} mensajes en Slack"
            )
            
            logger.info(f"Found {len(messages)} Slack messages")
            
            # Step 3: Process each message
            async with httpx.AsyncClient() as client:
                for message in messages:
                    try:
                        message_ts = message.get('ts')
                        channel_id = message.get('channel', {}).get('id') if isinstance(message.get('channel'), dict) else message.get('channel')
                        
                        if not message_ts or not channel_id:
                            continue
                        
                        source_id = f"{channel_id}_{message_ts}"
                        
                        # Check if document exists
                        existing_doc = await DocumentRepository.get_by_source_id(
                            self.db,
                            self.tenant_id,
                            self.connector_id,
                            source_id
                        )
                        
                        # Extract content
                        try:
                            raw_content = await extract_slack_content(
                                client,
                                channel_id,
                                message_ts,
                                self.access_token
                            )
                        except Exception as e:
                            logger.error(f"Error extracting content for message {message_ts}: {e}")
                            continue
                        
                        # Extract metadata
                        metadata = extract_basic_metadata(raw_content, 'slack')
                        normalized_metadata = normalize_document_metadata(raw_content)
                        stats["metadata_extracted"] += 1
                        
                        # Calculate content hash
                        content = raw_content.get('content', '')
                        if not content:
                            continue
                        
                        content_hash = calculate_content_hash(content)
                        
                        # Check if document needs update
                        if existing_doc:
                            if existing_doc.content_hash == content_hash:
                                # No changes, skip
                                continue
                            
                            # Update existing document
                            await DocumentRepository.update(
                                self.db,
                                existing_doc.id,
                                title=raw_content.get('title', 'Slack Message'),
                                content=content,
                                metadata=normalized_metadata
                            )
                            stats["documents_updated"] += 1
                            document_id = existing_doc.id
                        else:
                            # Create new document
                            new_doc = await DocumentRepository.create(
                                self.db,
                                self.tenant_id,
                                self.connector_id,
                                source_id,
                                'slack',
                                raw_content.get('title', 'Slack Message'),
                                content,
                                normalized_metadata
                            )
                            stats["documents_created"] += 1
                            document_id = new_doc.id
                        
                        # Step 3: Chunk document
                        chunks_data = self.chunker.chunk_text(content)
                        
                        # Delete old chunks
                        # Delete old chunks (FASE 1: Coordinado con Qdrant)
                        await ChunkRepository.delete_by_document(
                            self.db, 
                            document_id,
                            tenant_id=self.tenant_id,
                            delete_from_qdrant=True
                        )
                        
                        # Create chunks
                        chunks_list = []
                        for idx, chunk_data in enumerate(chunks_data):
                            chunks_list.append({
                                'content': chunk_data.get('content', ''),
                                'chunk_index': idx,
                                'chunk_type': chunk_data.get('chunk_type', 'paragraph'),
                                'chunk_metadata': chunk_data.get('metadata', {}),
                                'content_hash': chunk_data.get('content_hash', '')
                            })
                        
                        created_chunks = await ChunkRepository.create_batch(
                            self.db,
                            self.tenant_id,
                            document_id,
                            chunks_list
                        )
                        
                        # Step 4: Generate embeddings
                        await self.embedding_service.initialize()
                        texts = [chunk['content'] for chunk in chunks_list]
                        embeddings = await self.embedding_service.generate(texts)
                        
                        # Step 5: Save to Qdrant
                        await self.vector_service.ensure_collection(str(self.tenant_id), len(embeddings[0]) if embeddings else 1536)
                        
                        vectors = []
                        for chunk_obj, embedding in zip(created_chunks, embeddings):
                            vectors.append({
                                'chunk_id': str(chunk_obj.id),
                                'embedding': embedding,
                                'document_id': str(document_id),
                                'chunk_index': chunk_obj.chunk_index,
                                'content': chunk_obj.content[:2000],
                                'metadata': {
                                    'document_id': str(document_id),
                                    'chunk_index': chunk_obj.chunk_index,
                                    'tenant_id': str(self.tenant_id),
                                    'connector_id': str(self.connector_id),
                                    'source_type': 'slack',
                                    'chunk_type': chunk_obj.chunk_type
                                }
                            })
                            
                            # Update chunk embedding status
                            await ChunkRepository.update_embedding_status(
                                self.db,
                                chunk_obj.id,
                                True,
                                'openrouter',
                                'text-embedding-3-small'
                            )
                        
                        if vectors:
                            # QdrantVectorService expects user_id, we use tenant_id
                            await self.vector_service.upsert_vectors(str(self.tenant_id), vectors)
                        
                    except Exception as e:
                        logger.error(f"Error processing Slack message {message.get('ts')}: {e}", exc_info=True)
                        continue
            
            # Commit all changes
            await self.db.commit()
            
            # Mark as completed
            await tracker.finish_progress(
                str(self.tenant_id),
                str(self.connector_id),
                status="completed"
            )
            
        except Exception as e:
            logger.error(f"Error in Slack sync: {e}", exc_info=True)
            await self.db.rollback()
            
            # Mark as failed
            await tracker.finish_progress(
                str(self.tenant_id),
                str(self.connector_id),
                status="failed"
            )
            await tracker.append_log(
                str(self.tenant_id),
                str(self.connector_id),
                f"Sincronización fallida: {str(e)}",
                level="error"
            )
            
            raise
        
        # Calculate duration
        end_time = datetime.utcnow()
        duration_ms = int((end_time - start_time).total_seconds() * 1000)
        stats["duration_ms"] = duration_ms
        
        logger.info(
            f"Slack sync completed: {stats['documents_created']} created, "
            f"{stats['documents_updated']} updated",
            extra=stats
        )
        
        return stats
    
    async def _list_channels(self) -> List[Dict[str, Any]]:
        """List all accessible Slack channels."""
        channels = []
        cursor = None
        
        async with httpx.AsyncClient() as client:
            while True:
                params = {'types': 'public_channel,private_channel', 'limit': 200}
                if cursor:
                    params['cursor'] = cursor
                
                try:
                    response = await client.get(
                        f'{self.api_base}/conversations.list',
                        headers={'Authorization': f'Bearer {self.access_token}'},
                        params=params
                    )
                    response.raise_for_status()
                    data = response.json()
                    
                    if not data.get('ok'):
                        break
                    
                    channels.extend(data.get('channels', []))
                    
                    cursor = data.get('response_metadata', {}).get('next_cursor')
                    if not cursor:
                        break
                    
                except Exception as e:
                    logger.error(f"Error listing Slack channels: {e}")
                    break
        
        return channels
    
    async def _get_channel_messages(self, client: httpx.AsyncClient, channel_id: str) -> List[Dict[str, Any]]:
        """Get messages from a Slack channel."""
        messages = []
        cursor = None
        
        while True:
            params = {'channel': channel_id, 'limit': 100}
            if cursor:
                params['cursor'] = cursor
            
            try:
                response = await client.get(
                    f'{self.api_base}/conversations.history',
                    headers={'Authorization': f'Bearer {self.access_token}'},
                    params=params
                )
                response.raise_for_status()
                data = response.json()
                
                if not data.get('ok'):
                    break
                
                channel_messages = data.get('messages', [])
                for msg in channel_messages:
                    msg['channel'] = {'id': channel_id}
                messages.extend(channel_messages)
                
                cursor = data.get('response_metadata', {}).get('next_cursor')
                if not cursor:
                    break
                
            except Exception as e:
                logger.error(f"Error getting messages from channel {channel_id}: {e}")
                break
        
        return messages

