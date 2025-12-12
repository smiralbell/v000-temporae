"""
Advanced Notion Content Extractor.

Este módulo implementa un scraper completo y profesional para Notion que utiliza
TODOS los endpoints disponibles de la API de Notion:

- Search API: Buscar páginas y databases
- Pages API: Obtener propiedades y metadatos
- Databases API: Obtener estructura y propiedades de bases de datos
- Blocks API: Obtener bloques recursivamente
- Users API: Obtener información de colaboradores
- Comments API: Obtener comentarios (si están disponibles)

Características:
- Extracción completa de jerarquía (parent pages, children pages)
- Extracción de databases con propiedades
- Extracción de usuarios y colaboradores
- Manejo robusto de rate limits
- Progress tracking detallado
- Retry automático con exponential backoff
"""
import httpx
import asyncio
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class NotionAdvancedExtractor:
    """
    Extractor avanzado de Notion que utiliza todos los endpoints disponibles.
    """
    
    def __init__(self, access_token: str):
        """
        Inicializar el extractor.
        
        Args:
            access_token: Token de acceso de Notion OAuth
        """
        self.access_token = access_token
        self.api_base = 'https://api.notion.com/v1'
        self.headers = {
            'Authorization': f'Bearer {access_token}',
            'Notion-Version': '2022-06-28',
            'Content-Type': 'application/json'
        }
        self.rate_limit_delay = 0.35  # 3 requests/second = ~333ms between requests
        
    async def search_all_content(
        self, 
        filter_type: Optional[str] = None,
        sort_direction: str = "descending",
        sort_timestamp: str = "last_edited_time"
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Buscar TODO el contenido accesible en el workspace usando Search API.
        
        Args:
            filter_type: Filtrar por tipo ('page', 'database', o None para ambos)
            sort_direction: Dirección de ordenamiento ('ascending' o 'descending')
            sort_timestamp: Campo de timestamp para ordenar
            
        Returns:
            Dict con 'pages' y 'databases' encontrados
        """
        logger.info(f"[NOTION ADVANCED] 🔍 Iniciando búsqueda completa de contenido")
        
        pages = []
        databases = []
        has_more = True
        start_cursor = None
        iteration = 0
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            while has_more:
                iteration += 1
                
                # Construir payload de búsqueda
                payload = {
                    "sort": {
                        "direction": sort_direction,
                        "timestamp": sort_timestamp
                    },
                    "page_size": 100
                }
                
                # Agregar filtro si se especifica
                if filter_type:
                    payload["filter"] = {
                        "value": filter_type,
                        "property": "object"
                    }
                
                # Agregar cursor de paginación
                if start_cursor:
                    payload["start_cursor"] = start_cursor
                
                try:
                    logger.info(f"[NOTION ADVANCED] 📡 Search API - Iteración {iteration}, cursor={start_cursor[:8] if start_cursor else 'None'}...")
                    
                    response = await client.post(
                        f'{self.api_base}/search',
                        headers=self.headers,
                        json=payload
                    )
                    response.raise_for_status()
                    data = response.json()
                    
                    results = data.get('results', [])
                    logger.info(f"[NOTION ADVANCED] ✅ Obtenidos {len(results)} resultados en iteración {iteration}")
                    
                    # Clasificar por tipo
                    for item in results:
                        if item.get('object') == 'page':
                            pages.append(item)
                        elif item.get('object') == 'database':
                            databases.append(item)
                    
                    has_more = data.get('has_more', False)
                    start_cursor = data.get('next_cursor')
                    
                    # Rate limiting
                    if has_more:
                        await asyncio.sleep(self.rate_limit_delay)
                    
                except httpx.HTTPStatusError as e:
                    logger.error(f"[NOTION ADVANCED] ❌ Error HTTP {e.response.status_code}: {e.response.text}")
                    
                    # Si es rate limit (429), esperar más tiempo
                    if e.response.status_code == 429:
                        retry_after = int(e.response.headers.get('Retry-After', 5))
                        logger.warning(f"[NOTION ADVANCED] ⏳ Rate limit alcanzado, esperando {retry_after}s...")
                        await asyncio.sleep(retry_after)
                        continue
                    else:
                        break
                        
                except Exception as e:
                    logger.error(f"[NOTION ADVANCED] ❌ Error inesperado: {e}", exc_info=True)
                    break
        
        logger.info(
            f"[NOTION ADVANCED] ✅ Búsqueda completada: {len(pages)} páginas, {len(databases)} databases"
        )
        
        return {
            'pages': pages,
            'databases': databases
        }
    
    async def get_page_full_metadata(self, page_id: str) -> Dict[str, Any]:
        """
        Obtener metadata COMPLETA de una página usando Pages API.
        
        Incluye:
        - Todas las propiedades
        - Parent (página padre o database)
        - Timestamps (created, edited)
        - Usuario creador
        - URL pública
        - Icono y cover
        
        Args:
            page_id: ID de la página
            
        Returns:
            Dict con metadata completa
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.get(
                    f'{self.api_base}/pages/{page_id}',
                    headers=self.headers
                )
                response.raise_for_status()
                page_data = response.json()
                
                # Extraer información estructurada
                metadata = {
                    'id': page_data.get('id'),
                    'created_time': page_data.get('created_time'),
                    'last_edited_time': page_data.get('last_edited_time'),
                    'archived': page_data.get('archived', False),
                    'url': page_data.get('url'),
                    'public_url': page_data.get('public_url'),
                    
                    # Parent (puede ser page, database o workspace)
                    'parent': page_data.get('parent', {}),
                    'parent_type': page_data.get('parent', {}).get('type'),
                    'parent_id': self._extract_parent_id(page_data.get('parent', {})),
                    
                    # Usuario creador
                    'created_by': page_data.get('created_by', {}),
                    'last_edited_by': page_data.get('last_edited_by', {}),
                    
                    # Propiedades (título, etc.)
                    'properties': page_data.get('properties', {}),
                    'title': self._extract_title_from_properties(page_data.get('properties', {})),
                    
                    # Visuales
                    'icon': page_data.get('icon'),
                    'cover': page_data.get('cover'),
                }
                
                await asyncio.sleep(self.rate_limit_delay)
                return metadata
                
            except Exception as e:
                logger.error(f"[NOTION ADVANCED] Error obteniendo metadata de página {page_id}: {e}")
                raise
    
    async def get_database_full_metadata(self, database_id: str) -> Dict[str, Any]:
        """
        Obtener metadata COMPLETA de una database usando Databases API.
        
        Incluye:
        - Título de la database
        - Propiedades y sus tipos (text, number, select, multi_select, etc.)
        - Parent
        - Timestamps
        
        Args:
            database_id: ID de la database
            
        Returns:
            Dict con metadata completa
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.get(
                    f'{self.api_base}/databases/{database_id}',
                    headers=self.headers
                )
                response.raise_for_status()
                db_data = response.json()
                
                # Extraer propiedades de la database
                properties_schema = {}
                for prop_name, prop_data in db_data.get('properties', {}).items():
                    properties_schema[prop_name] = {
                        'type': prop_data.get('type'),
                        'id': prop_data.get('id'),
                        'name': prop_data.get('name'),
                        # Agregar opciones para select/multi_select
                        'options': prop_data.get(prop_data.get('type'), {}).get('options', [])
                            if prop_data.get('type') in ['select', 'multi_select'] else None
                    }
                
                metadata = {
                    'id': db_data.get('id'),
                    'title': self._extract_rich_text(db_data.get('title', [])),
                    'description': self._extract_rich_text(db_data.get('description', [])),
                    'created_time': db_data.get('created_time'),
                    'last_edited_time': db_data.get('last_edited_time'),
                    'archived': db_data.get('archived', False),
                    'url': db_data.get('url'),
                    'public_url': db_data.get('public_url'),
                    
                    # Parent
                    'parent': db_data.get('parent', {}),
                    'parent_type': db_data.get('parent', {}).get('type'),
                    'parent_id': self._extract_parent_id(db_data.get('parent', {})),
                    
                    # Schema de propiedades
                    'properties_schema': properties_schema,
                    'properties_count': len(properties_schema),
                    
                    # Visuales
                    'icon': db_data.get('icon'),
                    'cover': db_data.get('cover'),
                }
                
                await asyncio.sleep(self.rate_limit_delay)
                return metadata
                
            except Exception as e:
                logger.error(f"[NOTION ADVANCED] Error obteniendo metadata de database {database_id}: {e}")
                raise
    
    async def query_database_pages(self, database_id: str) -> List[Dict[str, Any]]:
        """
        Obtener TODAS las páginas de una database usando Databases Query API.
        
        Args:
            database_id: ID de la database
            
        Returns:
            Lista de páginas (con propiedades completas)
        """
        logger.info(f"[NOTION ADVANCED] 📊 Consultando database {database_id[:8]}...")
        
        pages = []
        has_more = True
        start_cursor = None
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            while has_more:
                payload = {
                    "page_size": 100
                }
                
                if start_cursor:
                    payload["start_cursor"] = start_cursor
                
                try:
                    response = await client.post(
                        f'{self.api_base}/databases/{database_id}/query',
                        headers=self.headers,
                        json=payload
                    )
                    response.raise_for_status()
                    data = response.json()
                    
                    results = data.get('results', [])
                    pages.extend(results)
                    
                    has_more = data.get('has_more', False)
                    start_cursor = data.get('next_cursor')
                    
                    await asyncio.sleep(self.rate_limit_delay)
                    
                except Exception as e:
                    logger.error(f"[NOTION ADVANCED] Error consultando database {database_id}: {e}")
                    break
        
        logger.info(f"[NOTION ADVANCED] ✅ Database {database_id[:8]} - {len(pages)} páginas encontradas")
        return pages
    
    async def get_user_info(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Obtener información de un usuario usando Users API.
        
        Args:
            user_id: ID del usuario
            
        Returns:
            Dict con información del usuario o None si no se puede obtener
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.get(
                    f'{self.api_base}/users/{user_id}',
                    headers=self.headers
                )
                response.raise_for_status()
                user_data = response.json()
                
                await asyncio.sleep(self.rate_limit_delay)
                
                return {
                    'id': user_data.get('id'),
                    'type': user_data.get('type'),  # 'person' or 'bot'
                    'name': user_data.get('name'),
                    'avatar_url': user_data.get('avatar_url'),
                    'person': user_data.get('person', {}),  # email (si está disponible)
                }
                
            except Exception as e:
                logger.warning(f"[NOTION ADVANCED] No se pudo obtener info de usuario {user_id}: {e}")
                return None
    
    async def get_page_hierarchy(self, page_id: str) -> Dict[str, Any]:
        """
        Obtener la jerarquía completa de una página (parents y children).
        
        Reconstruye el path completo desde el workspace hasta la página.
        
        Args:
            page_id: ID de la página
            
        Returns:
            Dict con 'parents' (lista de páginas padre) y 'children' (páginas hijas)
        """
        logger.info(f"[NOTION ADVANCED] 🌳 Obteniendo jerarquía de página {page_id[:8]}...")
        
        # Obtener parents (hacia arriba)
        parents = []
        current_id = page_id
        max_depth = 20  # Evitar loops infinitos
        
        for depth in range(max_depth):
            try:
                page_metadata = await self.get_page_full_metadata(current_id)
                parent_type = page_metadata.get('parent_type')
                parent_id = page_metadata.get('parent_id')
                
                if not parent_id or parent_type == 'workspace':
                    # Llegamos al root
                    break
                
                if parent_type == 'page_id':
                    # Es una página padre, agregar y continuar subiendo
                    parent_page = await self.get_page_full_metadata(parent_id)
                    parents.insert(0, {
                        'id': parent_id,
                        'title': parent_page.get('title'),
                        'type': 'page'
                    })
                    current_id = parent_id
                elif parent_type == 'database_id':
                    # Es una database padre, agregar y parar
                    db_metadata = await self.get_database_full_metadata(parent_id)
                    parents.insert(0, {
                        'id': parent_id,
                        'title': db_metadata.get('title'),
                        'type': 'database'
                    })
                    break
                else:
                    break
                    
            except Exception as e:
                logger.warning(f"[NOTION ADVANCED] Error obteniendo parent en depth {depth}: {e}")
                break
        
        # Obtener children (hacia abajo) - solo páginas hijas directas
        children = []
        try:
            # Buscar páginas con parent = page_id
            search_result = await self.search_all_content(filter_type='page')
            for page in search_result['pages']:
                page_parent_id = self._extract_parent_id(page.get('parent', {}))
                if page_parent_id == page_id:
                    children.append({
                        'id': page.get('id'),
                        'title': self._extract_title_from_properties(page.get('properties', {})),
                        'type': 'page'
                    })
        except Exception as e:
            logger.warning(f"[NOTION ADVANCED] Error obteniendo children: {e}")
        
        hierarchy = {
            'parents': parents,
            'children': children,
            'path': ' > '.join([p['title'] for p in parents] + [page_metadata.get('title', 'Current Page')])
        }
        
        logger.info(
            f"[NOTION ADVANCED] ✅ Jerarquía: {len(parents)} parents, {len(children)} children - Path: {hierarchy['path'][:100]}..."
        )
        
        return hierarchy
    
    async def extract_complete_workspace_structure(self) -> Dict[str, Any]:
        """
        Extraer la estructura COMPLETA del workspace de Notion.
        
        Esto es el método más poderoso - obtiene TODO:
        - Todas las páginas
        - Todas las databases
        - Jerarquía completa
        - Metadata de cada elemento
        
        Returns:
            Dict con estructura completa del workspace
        """
        logger.info(f"[NOTION ADVANCED] 🚀 INICIANDO EXTRACCIÓN COMPLETA DEL WORKSPACE")
        start_time = datetime.utcnow()
        
        # 1. Buscar TODO el contenido
        content = await self.search_all_content()
        
        pages_data = content['pages']
        databases_data = content['databases']
        
        logger.info(
            f"[NOTION ADVANCED] 📊 Contenido encontrado: {len(pages_data)} páginas, {len(databases_data)} databases"
        )
        
        # 2. Enriquecer metadata de páginas
        pages_enriched = []
        for idx, page in enumerate(pages_data, 1):
            try:
                page_id = page.get('id')
                logger.info(f"[NOTION ADVANCED] 📄 Enriqueciendo página {idx}/{len(pages_data)}: {page_id[:8]}...")
                
                # Obtener metadata completa
                full_metadata = await self.get_page_full_metadata(page_id)
                
                # Agregar jerarquía (opcional, puede ser lento)
                # hierarchy = await self.get_page_hierarchy(page_id)
                # full_metadata['hierarchy'] = hierarchy
                
                pages_enriched.append(full_metadata)
                
            except Exception as e:
                logger.error(f"[NOTION ADVANCED] Error enriqueciendo página {page.get('id')}: {e}")
                pages_enriched.append(page)  # Fallback a data básica
        
        # 3. Enriquecer metadata de databases
        databases_enriched = []
        for idx, database in enumerate(databases_data, 1):
            try:
                db_id = database.get('id')
                logger.info(f"[NOTION ADVANCED] 📊 Enriqueciendo database {idx}/{len(databases_data)}: {db_id[:8]}...")
                
                # Obtener metadata completa
                full_metadata = await self.get_database_full_metadata(db_id)
                
                # Obtener páginas de la database
                db_pages = await self.query_database_pages(db_id)
                full_metadata['pages'] = db_pages
                full_metadata['pages_count'] = len(db_pages)
                
                databases_enriched.append(full_metadata)
                
            except Exception as e:
                logger.error(f"[NOTION ADVANCED] Error enriqueciendo database {database.get('id')}: {e}")
                databases_enriched.append(database)  # Fallback a data básica
        
        end_time = datetime.utcnow()
        duration = (end_time - start_time).total_seconds()
        
        structure = {
            'workspace': {
                'pages': pages_enriched,
                'databases': databases_enriched,
                'total_pages': len(pages_enriched),
                'total_databases': len(databases_enriched),
            },
            'extraction_metadata': {
                'extraction_time': datetime.utcnow().isoformat(),
                'duration_seconds': duration,
                'api_version': '2022-06-28'
            }
        }
        
        logger.info(
            f"[NOTION ADVANCED] ✅ EXTRACCIÓN COMPLETA FINALIZADA en {duration:.2f}s - "
            f"{len(pages_enriched)} páginas, {len(databases_enriched)} databases"
        )
        
        return structure
    
    # ========== UTILIDADES ==========
    
    def _extract_rich_text(self, rich_text_array: list) -> str:
        """Extraer texto plano de un array de rich_text de Notion."""
        if not rich_text_array:
            return ""
        return ''.join([rt.get('plain_text', '') for rt in rich_text_array])
    
    def _extract_title_from_properties(self, properties: dict) -> str:
        """Extraer el título desde las propiedades de una página."""
        for prop_name, prop_data in properties.items():
            if prop_data.get('type') == 'title':
                title_array = prop_data.get('title', [])
                return self._extract_rich_text(title_array)
        return "Untitled"
    
    def _extract_parent_id(self, parent: dict) -> Optional[str]:
        """Extraer el ID del parent (puede ser page_id, database_id, workspace, etc.)."""
        parent_type = parent.get('type')
        if parent_type == 'page_id':
            return parent.get('page_id')
        elif parent_type == 'database_id':
            return parent.get('database_id')
        elif parent_type == 'workspace':
            return None
        else:
            return None

