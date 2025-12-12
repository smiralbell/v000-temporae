"""Content extraction from external APIs (Notion, Google Drive, Slack, etc.)."""
from typing import Dict, Any, Optional
import httpx

from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


def _extract_rich_text(rich_text_array: list) -> str:
    """Extract plain text from Notion rich_text array."""
    if not rich_text_array:
        return ""
    return ''.join([rt.get('plain_text', '') for rt in rich_text_array])


def _extract_property_value_to_text(prop_data: Dict[str, Any], prop_type: str) -> str:
    """
    ⚡ Extraer valor de una propiedad de Notion y convertirlo a texto plano legible.
    
    Args:
        prop_data: Datos de la propiedad
        prop_type: Tipo de la propiedad (title, rich_text, select, multi_select, etc.)
    
    Returns:
        Texto plano representando el valor de la propiedad
    """
    if prop_type == 'title':
        return _extract_rich_text(prop_data.get('title', []))
    elif prop_type == 'rich_text':
        return _extract_rich_text(prop_data.get('rich_text', []))
    elif prop_type == 'number':
        num = prop_data.get('number')
        return str(num) if num is not None else ''
    elif prop_type == 'select':
        select_obj = prop_data.get('select', {})
        return select_obj.get('name', '') if select_obj else ''
    elif prop_type == 'multi_select':
        multi_select = prop_data.get('multi_select', [])
        if not multi_select:
            return ''
        return ', '.join([item.get('name', '') for item in multi_select if item.get('name')])
    elif prop_type == 'date':
        date_obj = prop_data.get('date', {})
        if not date_obj:
            return ''
        start = date_obj.get('start', '')
        end = date_obj.get('end', '')
        if end:
            return f"{start} - {end}"
        return start
    elif prop_type == 'checkbox':
        checked = prop_data.get('checkbox', False)
        return '✓' if checked else '✗'
    elif prop_type == 'people':
        people = prop_data.get('people', [])
        if not people:
            return ''
        # Extraer nombres si están disponibles, sino IDs
        names = []
        for person in people:
            if person.get('name'):
                names.append(person.get('name'))
            elif person.get('person', {}).get('email'):
                names.append(person.get('person', {}).get('email'))
            else:
                names.append(person.get('id', 'Unknown'))
        return ', '.join(names)
    elif prop_type == 'relation':
        relations = prop_data.get('relation', [])
        if not relations:
            return ''
        # Solo IDs por ahora (se podrían resolver a títulos con queries adicionales)
        return ', '.join([rel.get('id', '') for rel in relations])
    elif prop_type == 'formula':
        formula_obj = prop_data.get('formula', {})
        formula_type = formula_obj.get('type', '')
        if formula_type == 'string':
            return _extract_rich_text(formula_obj.get('string', []))
        elif formula_type == 'number':
            return str(formula_obj.get('number', ''))
        elif formula_type == 'boolean':
            return '✓' if formula_obj.get('boolean', False) else '✗'
        elif formula_type == 'date':
            date_obj = formula_obj.get('date', {})
            if date_obj:
                start = date_obj.get('start', '')
                end = date_obj.get('end', '')
                if end:
                    return f"{start} - {end}"
                return start
        return ''
    elif prop_type == 'rollup':
        rollup_obj = prop_data.get('rollup', {})
        rollup_type = rollup_obj.get('type', '')
        if rollup_type == 'array':
            array_items = rollup_obj.get('array', [])
            # Procesar items del array según su tipo
            items_text = []
            for item in array_items:
                item_type = item.get('type', '')
                if item_type == 'title':
                    items_text.append(_extract_rich_text(item.get('title', [])))
                elif item_type == 'rich_text':
                    items_text.append(_extract_rich_text(item.get('rich_text', [])))
                elif item_type == 'number':
                    items_text.append(str(item.get('number', '')))
            return ', '.join(items_text) if items_text else ''
        elif rollup_type == 'number':
            return str(rollup_obj.get('number', ''))
        elif rollup_type == 'date':
            date_obj = rollup_obj.get('date', {})
            if date_obj:
                return date_obj.get('start', '')
        return ''
    elif prop_type == 'created_time':
        return prop_data.get('created_time', '')
    elif prop_type == 'created_by':
        created_by = prop_data.get('created_by', {})
        if created_by.get('name'):
            return created_by.get('name')
        elif created_by.get('person', {}).get('email'):
            return created_by.get('person', {}).get('email')
        return created_by.get('id', '')
    elif prop_type == 'last_edited_time':
        return prop_data.get('last_edited_time', '')
    elif prop_type == 'last_edited_by':
        last_edited_by = prop_data.get('last_edited_by', {})
        if last_edited_by.get('name'):
            return last_edited_by.get('name')
        elif last_edited_by.get('person', {}).get('email'):
            return last_edited_by.get('person', {}).get('email')
        return last_edited_by.get('id', '')
    elif prop_type == 'url':
        return prop_data.get('url', '')
    elif prop_type == 'email':
        return prop_data.get('email', '')
    elif prop_type == 'phone_number':
        return prop_data.get('phone_number', '')
    elif prop_type == 'files':
        files = prop_data.get('files', [])
        if not files:
            return ''
        file_names = []
        for file in files:
            if file.get('type') == 'external':
                file_names.append(file.get('external', {}).get('url', ''))
            elif file.get('type') == 'file':
                file_names.append(file.get('file', {}).get('url', ''))
        return ', '.join(file_names)
    else:
        # Tipo desconocido - intentar extraer cualquier texto disponible
        return str(prop_data) if prop_data else ''


def _extract_page_properties_to_text(properties: Dict[str, Any]) -> str:
    """
    ⚡ Extraer TODAS las propiedades de una página de Notion y convertirlas a texto plano.
    
    Esto es especialmente importante para páginas dentro de bases de datos (database pages),
    que tienen propiedades estructuradas como Status, Tags, Fechas, etc.
    
    Args:
        properties: Dict con todas las propiedades de la página
    
    Returns:
        Texto plano con todas las propiedades formateadas
    """
    if not properties:
        return ''
    
    properties_text = []
    properties_text.append("=== PROPIEDADES DE LA PÁGINA ===\n")
    
    for prop_name, prop_data in properties.items():
        if not isinstance(prop_data, dict):
            continue
        
        prop_type = prop_data.get('type')
        if not prop_type:
            continue
        
        # Saltar el título ya que se extrae por separado
        if prop_type == 'title':
            continue
        
        # Extraer valor de la propiedad
        prop_value = _extract_property_value_to_text(prop_data, prop_type)
        
        if prop_value or prop_type in ['checkbox']:  # Incluir checkboxes incluso si están vacíos
            # Formatear como "Propiedad: Valor"
            properties_text.append(f"{prop_name}: {prop_value}")
    
    if len(properties_text) > 1:  # Si hay propiedades además del header
        properties_text.append("")  # Línea en blanco al final
        return '\n'.join(properties_text)
    
    return ''


async def _get_block_children(api_client: httpx.AsyncClient, block_id: str, access_token: str) -> list:
    """Recursively get all children blocks for a block."""
    all_children = []
    start_cursor = None
    
    while True:
        params = {}
        if start_cursor:
            params['start_cursor'] = start_cursor
        
        response = await api_client.get(
            f'https://api.notion.com/v1/blocks/{block_id}/children',
            headers={
                'Authorization': f'Bearer {access_token}',
                'Notion-Version': '2022-06-28'
            },
            params=params
        )
        response.raise_for_status()
        data = response.json()
        
        children = data.get('results', [])
        all_children.extend(children)
        
        if not data.get('has_more'):
            break
        
        start_cursor = data.get('next_cursor')
    
    return all_children


async def _extract_block_text(api_client: httpx.AsyncClient, block: dict, access_token: str, depth: int = 0) -> str:
    """
    Recursively extract text from a Notion block and its children.
    
    Args:
        api_client: HTTP client
        block: Notion block dict
        access_token: Notion access token
        depth: Recursion depth (for logging)
    
    Returns:
        Extracted text from block and children
    """
    block_type = block.get('type')
    block_id = block.get('id', '')
    text_parts = []
    
    # Extract text based on block type
    block_data = block.get(block_type, {})
    rich_text = block_data.get('rich_text', [])
    text = _extract_rich_text(rich_text)
    
    # Handle different block types
    if block_type == 'paragraph':
        if text:
            text_parts.append(text)
    elif block_type in ['heading_1', 'heading_2', 'heading_3']:
        if text:
            level = block_type.split('_')[1]
            prefix = '#' * int(level) + ' '
            text_parts.append(f"{prefix}{text}")
    elif block_type == 'bulleted_list_item':
        if text:
            text_parts.append(f"- {text}")
    elif block_type == 'numbered_list_item':
        if text:
            text_parts.append(f"1. {text}")
    elif block_type == 'to_do':
        checked = block_data.get('checked', False)
        checkbox = '[x]' if checked else '[ ]'
        if text:
            text_parts.append(f"{checkbox} {text}")
    elif block_type == 'toggle':
        if text:
            text_parts.append(f"▶ {text}")
    elif block_type == 'callout':
        icon = block_data.get('icon', {})
        icon_emoji = icon.get('emoji', '💡') if icon.get('type') == 'emoji' else '💡'
        if text:
            text_parts.append(f"{icon_emoji} {text}")
    elif block_type == 'quote':
        if text:
            text_parts.append(f"> {text}")
    elif block_type == 'code':
        language = block_data.get('language', '')
        if text:
            text_parts.append(f"```{language}\n{text}\n```")
    elif block_type == 'divider':
        text_parts.append("\n---\n")
    elif block_type == 'table':
        # ⚡ Extraer tablas en formato markdown mejorado
        table_rows = []
        has_children = block.get('has_children', False)
        if has_children:
            children = await _get_block_children(api_client, block_id, access_token)
            for idx, child in enumerate(children):
                if child.get('type') == 'table_row':
                    cells = child.get('table_row', {}).get('cells', [])
                    # Extraer texto de cada celda
                    cell_texts = [_extract_rich_text(cell).strip() for cell in cells]
                    # Crear fila markdown
                    row_text = ' | '.join(cell_texts)
                    if row_text.strip():
                        table_rows.append(row_text)
                        # Si es la primera fila, añadir separador markdown
                        if idx == 0 and len(cell_texts) > 0:
                            separator = ' | '.join(['---'] * len(cell_texts))
                            table_rows.append(separator)
            if table_rows:
                # Formato markdown de tabla completo
                text_parts.append('\n' + '\n'.join(table_rows) + '\n')
        # Mark that children are already processed
        block['_children_processed'] = True
    elif block_type == 'table_row':
        # Handled by parent table - don't process children
        pass
    elif block_type == 'column_list':
        # Extract columns - children are processed here, skip general children processing
        has_children = block.get('has_children', False)
        if has_children:
            children = await _get_block_children(api_client, block_id, access_token)
            column_texts = []
            for child in children:
                if child.get('type') == 'column':
                    column_text = await _extract_block_text(api_client, child, access_token, depth + 1)
                    if column_text:
                        column_texts.append(column_text)
            if column_texts:
                text_parts.append('\n\n'.join(column_texts))
        # Mark that children are already processed
        block['_children_processed'] = True
    elif block_type == 'column':
        # Extract column content - children are processed here, skip general children processing
        has_children = block.get('has_children', False)
        if has_children:
            children = await _get_block_children(api_client, block_id, access_token)
            column_parts = []
            for child in children:
                child_text = await _extract_block_text(api_client, child, access_token, depth + 1)
                if child_text:
                    column_parts.append(child_text)
            if column_parts:
                text_parts.append('\n'.join(column_parts))
        # Mark that children are already processed
        block['_children_processed'] = True
    elif block_type == 'synced_block':
        # Extract synced content - children are processed here, skip general children processing
        has_children = block.get('has_children', False)
        if has_children:
            children = await _get_block_children(api_client, block_id, access_token)
            synced_parts = []
            for child in children:
                child_text = await _extract_block_text(api_client, child, access_token, depth + 1)
                if child_text:
                    synced_parts.append(child_text)
            if synced_parts:
                text_parts.append('\n\n'.join(synced_parts))
        # Mark that children are already processed
        block['_children_processed'] = True
    elif block_type == 'child_page':
        page_title = block_data.get('child_page', {}).get('title', 'Untitled Page')
        text_parts.append(f"📄 {page_title}")
        # child_page blocks are logged at info level if needed
    elif block_type == 'child_database':
        # ⚡ Extraer información de base de datos embebida
        db_title = block_data.get('child_database', {}).get('title', 'Untitled Database')
        db_id = block_data.get('child_database', {}).get('id', '')
        text_parts.append(f"\n📊 **Base de Datos: {db_title}**\n")
        text_parts.append(f"ID: {db_id}\n")
        # Nota: Para extraer el contenido completo de la database, se necesitaría
        # hacer queries adicionales a la API de Notion. Por ahora, solo incluimos el título.
        logger.debug(f"[NOTION EXTRACT] child_database block {block_id[:8]}... - title={db_title}, id={db_id}")
    else:
        # Unknown block type - try to extract any rich_text
        if text:
            text_parts.append(text)
    
    # Recursively process children (unless already processed by block-specific logic)
    if not block.get('_children_processed', False):
        has_children = block.get('has_children', False)
        if has_children:
            children = await _get_block_children(api_client, block_id, access_token)
            for child in children:
                child_text = await _extract_block_text(api_client, child, access_token, depth + 1)
                if child_text:
                    text_parts.append(child_text)
    
    return '\n'.join(text_parts) if text_parts else ''


async def extract_notion_content(api_client: httpx.AsyncClient, page_id: str, access_token: str) -> Dict[str, Any]:
    """
    Extract content from a Notion page using recursive block extraction.
    
    Args:
        api_client: HTTP client
        page_id: Notion page ID
        access_token: Notion access token
    
    Returns:
        Dict with content and metadata
    """
    try:
        # Get page properties first
        page_response = await api_client.get(
            f'https://api.notion.com/v1/pages/{page_id}',
            headers={
                'Authorization': f'Bearer {access_token}',
                'Notion-Version': '2022-06-28'
            }
        )
        page_response.raise_for_status()
        page_data = page_response.json()
        
        # Extract title from page properties
        title = "Untitled"
        properties = page_data.get('properties', {})
        for prop_name, prop_data in properties.items():
            if prop_data.get('type') == 'title':
                title_rich_text = prop_data.get('title', [])
                if title_rich_text:
                    title = _extract_rich_text(title_rich_text)
                    break
        
        # ⚡ Extraer TODAS las propiedades de la página y convertirlas a texto plano
        # Esto es crítico para páginas dentro de bases de datos (database pages)
        # que tienen propiedades estructuradas como Status, Tags, Fechas, etc.
        properties_text = _extract_page_properties_to_text(properties)
        
        # Get all top-level blocks (with pagination)
        all_blocks = []
        start_cursor = None
        
        while True:
            params = {}
            if start_cursor:
                params['start_cursor'] = start_cursor
            
            response = await api_client.get(
                f'https://api.notion.com/v1/blocks/{page_id}/children',
                headers={
                    'Authorization': f'Bearer {access_token}',
                    'Notion-Version': '2022-06-28'
                },
                params=params
            )
            response.raise_for_status()
            data = response.json()
            
            blocks = data.get('results', [])
            all_blocks.extend(blocks)
            
            logger.info(f"[NOTION EXTRACT] Fetched {len(blocks)} blocks (total: {len(all_blocks)})")
            
            if not data.get('has_more'):
                break
            
            start_cursor = data.get('next_cursor')
        
        # Extract text from all blocks recursively
        content_parts = []
        blocks_processed = 0
        blocks_with_content = 0
        
        logger.info(
            f"[NOTION EXTRACT] Iniciando extracción para page_id={page_id[:8]}... - {len(all_blocks)} bloques encontrados",
            extra={
                "page_id": page_id,
                "blocks_total": len(all_blocks)
            }
        )
        
        for idx, block in enumerate(all_blocks, 1):
            block_text = await _extract_block_text(api_client, block, access_token)
            if block_text:
                content_parts.append(block_text)
                blocks_with_content += 1
            blocks_processed += 1
            
            # Log progress every 10 blocks
            if idx % 10 == 0:
                logger.info(
                    f"[NOTION EXTRACT] Procesados {idx}/{len(all_blocks)} bloques para page_id={page_id[:8]}...",
                    extra={
                        "page_id": page_id,
                        "blocks_processed": idx,
                        "blocks_total": len(all_blocks),
                        "blocks_with_content": blocks_with_content
                    }
                )
        
        # ⚡ Combinar propiedades + contenido de bloques
        # Las propiedades van primero porque son metadata importante de la página
        all_content_parts = []
        if properties_text:
            all_content_parts.append(properties_text)
        if content_parts:
            all_content_parts.extend(content_parts)
        
        full_content = '\n\n'.join(all_content_parts)
        content_length = len(full_content)
        
        # Always print extraction result (critical for debugging)
        logger.info(f"[NOTION EXTRACT] Extracción completada para page_id={page_id[:8]}... - {blocks_processed} bloques, {blocks_with_content} con contenido, {content_length} caracteres")
        logger.info(
            f"[NOTION EXTRACT] ✓ Extracción completada para page_id={page_id[:8]}... - "
            f"{blocks_processed} bloques procesados, {blocks_with_content} con contenido, "
            f"{content_length} caracteres extraídos",
            extra={
                "page_id": page_id,
                "blocks_total": blocks_processed,
                "blocks_with_content": blocks_with_content,
                "content_length": content_length
            }
        )
        
        return {
            'content': full_content,
            'title': title,
            'page_id': page_id,
            'url': page_data.get('url', ''),
            'created_time': page_data.get('created_time'),
            'last_edited_time': page_data.get('last_edited_time'),
            'blocks_count': len(all_blocks),
            'blocks_with_content': blocks_with_content
        }
    except Exception as e:
        logger.error(f"Error extracting Notion content for page {page_id}: {e}", exc_info=True)
        raise


async def extract_gdrive_content(api_client: httpx.AsyncClient, file_id: str, access_token: str, mime_type: str) -> Dict[str, Any]:
    """
    Extract content from Google Drive file.
    
    Returns:
        {
            'content': str,  # Plain text content
            'parsed_structure': Dict,  # Optional: parsed structure with pages (for PDF exports)
            ...
        }
    """
    """
    Extract content from a Google Drive file.
    
    Args:
        api_client: HTTP client
        file_id: Google Drive file ID
        access_token: Google access token
        mime_type: MIME type of the file
    
    Returns:
        Dict with content and metadata
    """
    try:
        # Get file metadata
        metadata_response = await api_client.get(
            f'https://www.googleapis.com/drive/v3/files/{file_id}',
            headers={'Authorization': f'Bearer {access_token}'},
            params={'fields': 'id,name,mimeType,size,createdTime,modifiedTime,webViewLink'}
        )
        metadata_response.raise_for_status()
        file_metadata = metadata_response.json()
        
        # Download file content based on MIME type
        content = None
        
        logger.info(f"[GDRIVE EXTRACT] Extrayendo contenido para file_id={file_id}, mime_type={mime_type}")
        
        # Variable para guardar estructura parseada (si se exporta como PDF)
        parsed_structure = None
        
        try:
            if mime_type == 'application/vnd.google-apps.document':
                # Google Docs - export as PDF to get page numbers, then parse
                logger.info(f"[GDRIVE EXTRACT] Google Doc detectado, exportando como PDF para obtener páginas...")
                try:
                    # Exportar como PDF para obtener páginas reales
                    pdf_response = await api_client.get(
                        f'https://www.googleapis.com/drive/v3/files/{file_id}/export',
                        headers={'Authorization': f'Bearer {access_token}'},
                        params={'mimeType': 'application/pdf'}
                    )
                    pdf_response.raise_for_status()
                    pdf_content = pdf_response.content
                    
                    # Parsear PDF para extraer texto con páginas
                    from backend.src.parsers.universal_parser import UniversalParser
                    parser = UniversalParser()
                    parsed = await parser.parse_bytes(pdf_content, mime_type='application/pdf')
                    
                    # Extraer texto de todos los párrafos
                    paragraphs = parsed.get('paragraphs', [])
                    content = '\n\n'.join([p.get('text', '') for p in paragraphs if p.get('text')])
                    
                    # Guardar estructura parseada para que el chunker pueda usarla
                    # Esto preservará las páginas en la metadata de los chunks
                    parsed_structure = parsed
                    
                    logger.info(f"[GDRIVE EXTRACT] ✅ Google Doc extraído como PDF: {len(content)} caracteres, {parsed.get('metadata', {}).get('total_pages', 0)} páginas")
                except Exception as pdf_error:
                    # Fallback: exportar como texto plano si falla el PDF
                    logger.warning(f"[GDRIVE EXTRACT] ⚠️ No se pudo exportar como PDF: {pdf_error}, usando texto plano...")
                    content_response = await api_client.get(
                        f'https://www.googleapis.com/drive/v3/files/{file_id}/export',
                        headers={'Authorization': f'Bearer {access_token}'},
                        params={'mimeType': 'text/plain'}
                    )
                    content_response.raise_for_status()
                    content = content_response.text
                    parsed_structure = None  # Sin estructura parseada cuando se exporta como texto
                    logger.info(f"[GDRIVE EXTRACT] ✅ Google Doc extraído como texto: {len(content)} caracteres")
                
            elif mime_type == 'application/vnd.google-apps.spreadsheet':
                # Google Sheets - export as PDF to get page numbers (each sheet becomes pages)
                logger.info(f"[GDRIVE EXTRACT] Google Sheet detectado, exportando como PDF para obtener páginas...")
                try:
                    # Exportar como PDF para obtener páginas reales (cada hoja se convierte en páginas)
                    pdf_response = await api_client.get(
                        f'https://www.googleapis.com/drive/v3/files/{file_id}/export',
                        headers={'Authorization': f'Bearer {access_token}'},
                        params={'mimeType': 'application/pdf'}
                    )
                    pdf_response.raise_for_status()
                    pdf_content = pdf_response.content
                    
                    # Parsear PDF para extraer texto con páginas
                    from backend.src.parsers.universal_parser import UniversalParser
                    parser = UniversalParser()
                    parsed = await parser.parse_bytes(pdf_content, mime_type='application/pdf')
                    
                    # Extraer texto de todos los párrafos
                    paragraphs = parsed.get('paragraphs', [])
                    content = '\n\n'.join([p.get('text', '') for p in paragraphs if p.get('text')])
                    
                    # Guardar estructura parseada para que el chunker pueda usarla
                    parsed_structure = parsed
                    
                    logger.info(f"[GDRIVE EXTRACT] ✅ Google Sheet extraído como PDF: {len(content)} caracteres, {parsed.get('metadata', {}).get('total_pages', 0)} páginas")
                except Exception as pdf_error:
                    # Fallback: exportar como CSV si falla el PDF
                    logger.warning(f"[GDRIVE EXTRACT] ⚠️ No se pudo exportar como PDF: {pdf_error}, usando CSV...")
                    content_response = await api_client.get(
                        f'https://www.googleapis.com/drive/v3/files/{file_id}/export',
                        headers={'Authorization': f'Bearer {access_token}'},
                        params={'mimeType': 'text/csv'}
                    )
                    content_response.raise_for_status()
                    content = content_response.text
                    parsed_structure = None  # Sin estructura parseada cuando se exporta como CSV
                    logger.info(f"[GDRIVE EXTRACT] ✅ Google Sheet extraído como CSV: {len(content)} caracteres")
                
            elif mime_type == 'application/vnd.google-apps.presentation':
                # Google Slides - export as PDF to get page numbers (each slide becomes a page)
                logger.info(f"[GDRIVE EXTRACT] Google Slide detectado, exportando como PDF para obtener páginas...")
                try:
                    # Exportar como PDF para obtener páginas reales (cada slide se convierte en una página)
                    pdf_response = await api_client.get(
                        f'https://www.googleapis.com/drive/v3/files/{file_id}/export',
                        headers={'Authorization': f'Bearer {access_token}'},
                        params={'mimeType': 'application/pdf'}
                    )
                    pdf_response.raise_for_status()
                    pdf_content = pdf_response.content
                    
                    # Parsear PDF para extraer texto con páginas
                    from backend.src.parsers.universal_parser import UniversalParser
                    parser = UniversalParser()
                    parsed = await parser.parse_bytes(pdf_content, mime_type='application/pdf')
                    
                    # Extraer texto de todos los párrafos
                    paragraphs = parsed.get('paragraphs', [])
                    content = '\n\n'.join([p.get('text', '') for p in paragraphs if p.get('text')])
                    
                    # Guardar estructura parseada para que el chunker pueda usarla
                    parsed_structure = parsed
                    
                    logger.info(f"[GDRIVE EXTRACT] ✅ Google Slide extraído como PDF: {len(content)} caracteres, {parsed.get('metadata', {}).get('total_pages', 0)} páginas")
                except Exception as pdf_error:
                    # Fallback: exportar como texto plano si falla el PDF
                    logger.warning(f"[GDRIVE EXTRACT] ⚠️ No se pudo exportar como PDF: {pdf_error}, usando texto plano...")
                    content_response = await api_client.get(
                        f'https://www.googleapis.com/drive/v3/files/{file_id}/export',
                        headers={'Authorization': f'Bearer {access_token}'},
                        params={'mimeType': 'text/plain'}
                    )
                    content_response.raise_for_status()
                    content = content_response.text
                    parsed_structure = None  # Sin estructura parseada cuando se exporta como texto
                    logger.info(f"[GDRIVE EXTRACT] ✅ Google Slide extraído como texto: {len(content)} caracteres")
                
            elif mime_type == 'application/pdf':
                # PDF - download and parse with universal parser to get pages
                logger.info(f"[GDRIVE EXTRACT] PDF detectado, descargando...")
                try:
                    # Download PDF
                    pdf_response = await api_client.get(
                        f'https://www.googleapis.com/drive/v3/files/{file_id}',
                        headers={'Authorization': f'Bearer {access_token}'},
                        params={'alt': 'media'}
                    )
                    pdf_response.raise_for_status()
                    pdf_content = pdf_response.content
                    
                    # Parse PDF con UniversalParser para obtener páginas
                    from backend.src.parsers.universal_parser import UniversalParser
                    parser = UniversalParser()
                    parsed = await parser.parse_bytes(pdf_content, mime_type='application/pdf')
                    
                    # Extraer texto de todos los párrafos
                    paragraphs = parsed.get('paragraphs', [])
                    content = '\n\n'.join([p.get('text', '') for p in paragraphs if p.get('text')])
                    
                    # Guardar estructura parseada para que el chunker pueda usarla
                    parsed_structure = parsed
                    
                    logger.info(f"[GDRIVE EXTRACT] ✅ PDF extraído: {len(content)} caracteres, {parsed.get('metadata', {}).get('total_pages', 0)} páginas")
                except Exception as pdf_error:
                    logger.warning(f"[GDRIVE EXTRACT] ⚠️ No se pudo parsear PDF: {pdf_error}, usando metadata solo")
                    content = ""
                    parsed_structure = None
                    
            elif mime_type.startswith('text/') or mime_type in ['application/json', 'application/xml']:
                # Text files - download directly
                logger.info(f"[GDRIVE EXTRACT] Archivo de texto detectado, descargando...")
                content_response = await api_client.get(
                    f'https://www.googleapis.com/drive/v3/files/{file_id}',
                    headers={'Authorization': f'Bearer {access_token}'},
                    params={'alt': 'media'}
                )
                content_response.raise_for_status()
                content = content_response.text
                parsed_structure = None  # Archivos de texto no tienen páginas
                logger.info(f"[GDRIVE EXTRACT] ✅ Archivo de texto extraído: {len(content)} caracteres")
                
            elif mime_type == 'application/vnd.google-apps.folder':
                # Folders - skip (no content)
                logger.info(f"[GDRIVE EXTRACT] ⏭️ Carpeta detectada, saltando (sin contenido)")
                content = ""
                parsed_structure = None
                
            else:
                # For other types (images, videos, etc.), return metadata only
                logger.info(f"[GDRIVE EXTRACT] ⚠️ Tipo de archivo no soportado para extracción: {mime_type}, solo metadata")
                content = ""
                parsed_structure = None
                
        except Exception as extract_error:
            logger.error(f"[GDRIVE EXTRACT] ❌ Error extrayendo contenido: {extract_error}", exc_info=True)
            # Continue with empty content - at least we have metadata
            content = ""
            parsed_structure = None
        
        result = {
            'content': content or '',
            'title': file_metadata.get('name', 'Untitled'),
            'file_id': file_id,
            'url': file_metadata.get('webViewLink', ''),
            'mime_type': file_metadata.get('mimeType', mime_type),
            'size': int(file_metadata.get('size', 0)),
            'created_time': file_metadata.get('createdTime'),
            'modified_time': file_metadata.get('modifiedTime')
        }
        
        # Si se parseó como PDF (Google Docs/Sheets/Slides), guardar estructura parseada
        # para que el chunker pueda preservar las páginas
        if parsed_structure:
            result['parsed_structure'] = parsed_structure
        
        return result
    except Exception as e:
        logger.error(f"Error extracting Google Drive content for file {file_id}: {e}", exc_info=True)
        raise


async def extract_slack_content(api_client: httpx.AsyncClient, channel_id: str, message_ts: str, access_token: str) -> Dict[str, Any]:
    """
    Extract content from a Slack message.
    
    Args:
        api_client: HTTP client
        channel_id: Slack channel ID
        message_ts: Message timestamp
        access_token: Slack access token
    
    Returns:
        Dict with content and metadata
    """
    try:
        # Get message
        response = await api_client.get(
            'https://slack.com/api/conversations.history',
            headers={'Authorization': f'Bearer {access_token}'},
            params={
                'channel': channel_id,
                'latest': message_ts,
                'inclusive': True,
                'limit': 1
            }
        )
        response.raise_for_status()
        data = response.json()
        
        if not data.get('ok') or not data.get('messages'):
            return {
                'content': '',
                'title': 'Slack Message',
                'message_ts': message_ts,
                'channel_id': channel_id
            }
        
        message = data['messages'][0]
        text = message.get('text', '')
        
        # Get thread replies if any
        thread_ts = message.get('thread_ts')
        if thread_ts:
            thread_response = await api_client.get(
                'https://slack.com/api/conversations.replies',
                headers={'Authorization': f'Bearer {access_token}'},
                params={
                    'channel': channel_id,
                    'ts': thread_ts
                }
            )
            thread_response.raise_for_status()
            thread_data = thread_response.json()
            if thread_data.get('ok') and thread_data.get('messages'):
                replies = thread_data['messages'][1:]  # Skip first message (already have it)
                reply_texts = [msg.get('text', '') for msg in replies]
                text += '\n\n--- Thread Replies ---\n\n' + '\n\n'.join(reply_texts)
        
        return {
            'content': text,
            'title': f"Slack Message in {channel_id}",
            'message_ts': message_ts,
            'channel_id': channel_id,
            'user': message.get('user', ''),
            'timestamp': message.get('ts', '')
        }
    except Exception as e:
        logger.error(f"Error extracting Slack content for message {message_ts}: {e}", exc_info=True)
        raise

