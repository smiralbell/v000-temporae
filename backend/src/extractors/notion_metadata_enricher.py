"""
Notion Metadata Enricher - Extrae metadata RICA de Notion.

Este módulo enriquece la metadata extraída de Notion con información valiosa:
- Información completa de usuarios (creador, último editor)
- Propiedades de páginas y databases
- Tipos de documentos
- Jerarquía completa
- Timestamps precisos
"""
import httpx
import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class NotionMetadataEnricher:
    """
    Enriquecimiento de metadata de Notion con información rica.
    """
    
    def __init__(self, access_token: str):
        self.access_token = access_token
        self.api_base = 'https://api.notion.com/v1'
        self.headers = {
            'Authorization': f'Bearer {access_token}',
            'Notion-Version': '2022-06-28',
            'Content-Type': 'application/json'
        }
        self.rate_limit_delay = 0.35
        self._user_cache = {}  # Cache de usuarios para evitar requests repetidos
    
    async def enrich_page_metadata(
        self,
        page_id: str,
        page_data: Dict[str, Any],
        page_metadata: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Enriquecer metadata de página con información completa.
        
        Args:
            page_id: ID de la página
            page_data: Datos crudos de la API de Notion
            page_metadata: Metadata ya extraída
            
        Returns:
            Metadata enriquecida con información completa
        """
        enriched = {
            **page_metadata,
            
            # ─────────────────────────────────────────────────────────────
            # USUARIOS (creador y último editor)
            # ─────────────────────────────────────────────────────────────
            'created_by_user': await self._enrich_user_info(
                page_data.get('created_by', {}).get('id')
            ),
            'last_edited_by_user': await self._enrich_user_info(
                page_data.get('last_edited_by', {}).get('id')
            ),
            
            # ─────────────────────────────────────────────────────────────
            # PROPIEDADES ENRIQUECIDAS
            # ─────────────────────────────────────────────────────────────
            'properties_enriched': self._enrich_properties(
                page_data.get('properties', {})
            ),
            
            # ─────────────────────────────────────────────────────────────
            # TIPO DE DOCUMENTO
            # ─────────────────────────────────────────────────────────────
            'document_type': self._infer_document_type(
                page_data.get('properties', {}),
                page_data.get('parent', {})
            ),
            
            # ─────────────────────────────────────────────────────────────
            # JERARQUÍA COMPLETA
            # ─────────────────────────────────────────────────────────────
            'hierarchy': {
                'parent_type': page_metadata.get('parent_type'),
                'parent_id': page_metadata.get('parent_id'),
                'is_inline': page_data.get('parent', {}).get('type') == 'page_id',
                'is_database_page': page_data.get('parent', {}).get('type') == 'database_id',
                'is_root': page_data.get('parent', {}).get('type') == 'workspace'
            },
            
            # ─────────────────────────────────────────────────────────────
            # TIMESTAMPS PRECISOS
            # ─────────────────────────────────────────────────────────────
            'timestamps': {
                'created_at': page_data.get('created_time'),
                'last_edited_at': page_data.get('last_edited_time'),
                'created_at_iso': self._parse_iso_timestamp(page_data.get('created_time')),
                'last_edited_at_iso': self._parse_iso_timestamp(page_data.get('last_edited_time'))
            },
            
            # ─────────────────────────────────────────────────────────────
            # VISUALES
            # ─────────────────────────────────────────────────────────────
            'visuals': {
                'icon': page_data.get('icon'),
                'cover': page_data.get('cover'),
                'has_icon': bool(page_data.get('icon')),
                'has_cover': bool(page_data.get('cover'))
            },
            
            # ─────────────────────────────────────────────────────────────
            # ESTADO
            # ─────────────────────────────────────────────────────────────
            'status': {
                'archived': page_data.get('archived', False),
                'in_trash': page_data.get('in_trash', False)
            }
        }
        
        return enriched
    
    async def enrich_database_metadata(
        self,
        database_id: str,
        db_data: Dict[str, Any],
        db_metadata: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Enriquecer metadata de database con información completa.
        
        Args:
            database_id: ID de la database
            db_data: Datos crudos de la API
            db_metadata: Metadata ya extraída
            
        Returns:
            Metadata enriquecida
        """
        enriched = {
            **db_metadata,
            
            # Usuarios
            'created_by_user': await self._enrich_user_info(
                db_data.get('created_by', {}).get('id')
            ),
            'last_edited_by_user': await self._enrich_user_info(
                db_data.get('last_edited_by', {}).get('id')
            ),
            
            # Propiedades del schema
            'properties_schema_enriched': self._enrich_database_schema(
                db_data.get('properties', {})
            ),
            
            # Tipo
            'document_type': 'database',
            
            # Timestamps
            'timestamps': {
                'created_at': db_data.get('created_time'),
                'last_edited_at': db_data.get('last_edited_time'),
                'created_at_iso': self._parse_iso_timestamp(db_data.get('created_time')),
                'last_edited_at_iso': self._parse_iso_timestamp(db_data.get('last_edited_time'))
            }
        }
        
        return enriched
    
    async def _enrich_user_info(self, user_id: Optional[str]) -> Optional[Dict[str, Any]]:
        """
        Obtener información completa de un usuario.
        
        Args:
            user_id: ID del usuario
            
        Returns:
            Dict con información del usuario o None
        """
        if not user_id:
            return None
        
        # Usar cache si está disponible
        if user_id in self._user_cache:
            return self._user_cache[user_id]
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.get(
                    f'{self.api_base}/users/{user_id}',
                    headers=self.headers
                )
                response.raise_for_status()
                user_data = response.json()
                
                user_info = {
                    'id': user_data.get('id'),
                    'type': user_data.get('type'),  # 'person' o 'bot'
                    'name': user_data.get('name'),
                    'avatar_url': user_data.get('avatar_url'),
                    'person': user_data.get('person', {}),  # email si es persona
                    'bot': user_data.get('bot', {})  # owner si es bot
                }
                
                # Extraer email si está disponible
                if user_info['type'] == 'person' and user_info.get('person'):
                    user_info['email'] = user_info['person'].get('email')
                
                # Guardar en cache
                self._user_cache[user_id] = user_info
                
                await asyncio.sleep(self.rate_limit_delay)
                return user_info
                
            except Exception as e:
                logger.warning(f"[METADATA ENRICHER] No se pudo obtener info de usuario {user_id}: {e}")
                return {
                    'id': user_id,
                    'type': 'unknown',
                    'name': None,
                    'email': None
                }
    
    def _enrich_properties(self, properties: Dict[str, Any]) -> Dict[str, Any]:
        """
        Enriquecer propiedades de una página.
        
        Args:
            properties: Propiedades crudas de Notion
            
        Returns:
            Propiedades enriquecidas con tipos y valores
        """
        enriched = {}
        
        for prop_name, prop_data in properties.items():
            prop_type = prop_data.get('type')
            
            enriched[prop_name] = {
                'type': prop_type,
                'id': prop_data.get('id'),
                'value': self._extract_property_value(prop_data, prop_type)
            }
            
            # Agregar metadata específica por tipo
            if prop_type == 'select':
                enriched[prop_name]['options'] = prop_data.get('select', {}).get('options', [])
                enriched[prop_name]['selected'] = prop_data.get('select', {}).get('name')
            elif prop_type == 'multi_select':
                enriched[prop_name]['options'] = prop_data.get('multi_select', {}).get('options', [])
                enriched[prop_name]['selected'] = [
                    item.get('name') for item in prop_data.get('multi_select', [])
                ]
            elif prop_type == 'people':
                enriched[prop_name]['people'] = prop_data.get('people', [])
            elif prop_type == 'date':
                enriched[prop_name]['date'] = prop_data.get('date')
            elif prop_type == 'number':
                enriched[prop_name]['number'] = prop_data.get('number')
            elif prop_type == 'checkbox':
                enriched[prop_name]['checked'] = prop_data.get('checkbox', False)
            elif prop_type == 'relation':
                enriched[prop_name]['relation'] = prop_data.get('relation', [])
        
        return enriched
    
    def _extract_property_value(self, prop_data: Dict[str, Any], prop_type: str) -> Any:
        """Extraer valor de una propiedad según su tipo."""
        if prop_type == 'title':
            return self._extract_rich_text(prop_data.get('title', []))
        elif prop_type == 'rich_text':
            return self._extract_rich_text(prop_data.get('rich_text', []))
        elif prop_type == 'number':
            return prop_data.get('number')
        elif prop_type == 'select':
            return prop_data.get('select', {}).get('name')
        elif prop_type == 'multi_select':
            return [item.get('name') for item in prop_data.get('multi_select', [])]
        elif prop_type == 'date':
            return prop_data.get('date')
        elif prop_type == 'checkbox':
            return prop_data.get('checkbox', False)
        elif prop_type == 'people':
            return [person.get('id') for person in prop_data.get('people', [])]
        elif prop_type == 'relation':
            return [rel.get('id') for rel in prop_data.get('relation', [])]
        else:
            return None
    
    def _enrich_database_schema(self, properties: Dict[str, Any]) -> Dict[str, Any]:
        """Enriquecer schema de propiedades de una database."""
        schema = {}
        
        for prop_name, prop_data in properties.items():
            prop_type = prop_data.get('type')
            
            schema[prop_name] = {
                'type': prop_type,
                'id': prop_data.get('id'),
                'name': prop_data.get('name', prop_name)
            }
            
            # Agregar opciones para select/multi_select
            if prop_type in ['select', 'multi_select']:
                schema[prop_name]['options'] = prop_data.get(prop_type, {}).get('options', [])
        
        return schema
    
    def _infer_document_type(
        self,
        properties: Dict[str, Any],
        parent: Dict[str, Any]
    ) -> str:
        """
        Inferir el tipo de documento basado en propiedades y parent.
        
        Returns:
            'page', 'database', 'database_page', 'template', etc.
        """
        # Si es hijo de una database, es una "database page" (fila de database)
        if parent.get('type') == 'database_id':
            return 'database_page'
        
        # Verificar si es template (propiedad especial)
        if 'Template' in properties or 'template' in str(properties).lower():
            return 'template'
        
        # Por defecto es página
        return 'page'
    
    def _extract_rich_text(self, rich_text_array: List[Dict[str, Any]]) -> str:
        """Extraer texto de un array de rich_text."""
        if not rich_text_array:
            return ""
        
        return "".join([
            item.get('plain_text', '') for item in rich_text_array
        ])
    
    def _parse_iso_timestamp(self, timestamp: Optional[str]) -> Optional[str]:
        """Parsear timestamp de Notion a ISO8601."""
        if not timestamp:
            return None
        
        try:
            # Notion timestamps ya están en ISO8601
            dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            return dt.isoformat()
        except Exception:
            return timestamp

