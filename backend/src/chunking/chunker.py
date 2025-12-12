"""Chunking service - Improved semantic chunking like PipesHub AI."""
from typing import List, Dict, Any, Optional
import hashlib
import re

from backend.src.config import settings
from backend.src.utils.constants import (
    CHUNK_SIZE, CHUNK_OVERLAP, MIN_CHUNK_SIZE, MAX_CHUNK_SIZE, MAX_CHUNKS_PER_DOCUMENT
)
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class Chunk:
    """Chunk data class."""
    def __init__(
        self,
        content: str,
        chunk_index: int,
        chunk_type: str = "paragraph",
        metadata: Dict[str, Any] = None
    ):
        self.content = content
        self.chunk_index = chunk_index
        self.chunk_type = chunk_type
        self.metadata = metadata or {}
        self.content_hash = self._calculate_hash()
    
    def _calculate_hash(self) -> str:
        """Calculate SHA256 hash of content."""
        return hashlib.sha256(self.content.encode('utf-8')).hexdigest()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert chunk to dictionary."""
        return {
            'content': self.content,
            'chunk_index': self.chunk_index,
            'chunk_type': self.chunk_type,
            'metadata': self.metadata,
            'content_hash': self.content_hash
        }


class ChunkerService:
    """Service for chunking parsed documents - Improved semantic chunking."""
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        # ARQUITECTURA PROFESIONAL: Chunking moderno por estructura
        # - 1500-2000 tokens máximo (aprox 2000-3000 caracteres)
        # - Chunking por estructura lógica (párrafos, títulos, secciones)
        # - Mantener contexto anterior/posterior
        # - Un chunk = una idea completa
        self.config = {
            "max_chunk_size": MAX_CHUNK_SIZE,  # From constants
            "min_chunk_size": MIN_CHUNK_SIZE,  # From constants
            "chunk_overlap": CHUNK_OVERLAP,  # From constants
            "respect_headings": True,
            "table_max_rows": 10,
            "list_max_items": 20,
            "semantic_chunking": True,  # Chunking semántico por estructura
            "max_tokens_per_chunk": 2000,  # Límite en tokens (para validación)
            "max_chunks_per_document": MAX_CHUNKS_PER_DOCUMENT  # Safety limit
        }
    
    async def chunk(self, parsed_document: Dict[str, Any]) -> List[Chunk]:
        """
        Chunk parsed document into optimized chunks.
        
        Args:
            parsed_document: {
                "headings": [...],
                "paragraphs": [...],
                "tables": [...],
                "lists": [...],
                "images": [...],
                "markdown": "..."  # ✅ Markdown generado automáticamente
            }
        
        Returns:
            List of Chunk objects
        """
        if not parsed_document:
            return []
        
        chunks = []
        
        # ✅ Si hay markdown disponible, usarlo como base (preserva tablas e imágenes)
        markdown_content = parsed_document.get('markdown', '')
        
        if markdown_content and len(markdown_content.strip()) > 100:
            # Usar markdown como fuente principal - mejor calidad
            import logging
            logger = logging.getLogger(__name__)
            logger.info(f"[CHUNKER] Usando markdown generado ({len(markdown_content)} caracteres)")
            chunks = await self._chunk_markdown(markdown_content, parsed_document)
        else:
            # Método tradicional: chunking por estructura
            if parsed_document.get('headings') and self.config['respect_headings']:
                chunks = await self._chunk_by_headings(parsed_document)
            else:
                chunks = await self._chunk_by_paragraphs(parsed_document)
            
            # Add table and list chunks (si no se usó markdown)
            chunks.extend(await self._chunk_tables(parsed_document.get('tables', [])))
            chunks.extend(await self._chunk_lists(parsed_document.get('lists', [])))
        
        # Filtrar chunks vacíos o muy pequeños
        chunks = [
            chunk for chunk in chunks
            if chunk.content and len(chunk.content.strip()) >= self.config['min_chunk_size']
        ]
        
        # Sort by position
        chunks.sort(key=lambda c: c.metadata.get('position', {}).get('start_char', 0))
        
        # Assign indices
        for i, chunk in enumerate(chunks):
            chunk.chunk_index = i
        
        # Safety limit: truncar si hay demasiados chunks
        max_chunks = self.config['max_chunks_per_document']
        if len(chunks) > max_chunks:
            import logging
            logger = logging.getLogger(__name__)
            logger.warning(
                f"Document has {len(chunks)} chunks, truncating to {max_chunks} for safety"
            )
            chunks = chunks[:max_chunks]
        
        return chunks
    
    async def _chunk_markdown(self, markdown_content: str, parsed_document: Dict[str, Any]) -> List[Chunk]:
        """
        Chunk markdown content preservando estructura (tablas, imágenes, etc.).
        
        Args:
            markdown_content: Markdown completo del documento
            parsed_document: Estructura parseada original (para metadata)
        
        Returns:
            List of Chunk objects
        """
        chunks = []
        
        # Dividir markdown por secciones (headings)
        lines = markdown_content.split('\n')
        current_section = []
        current_heading = None
        current_size = 0
        
        for line in lines:
            line_stripped = line.strip()
            
            # Detectar headings
            if line_stripped.startswith('#'):
                # Guardar sección anterior si tiene contenido
                if current_section and current_size >= self.config['min_chunk_size']:
                    section_content = '\n'.join(current_section)
                    chunks.append(Chunk(
                        content=section_content,
                        chunk_index=len(chunks),
                        chunk_type='section',
                        metadata={
                            'heading': current_heading,
                            'char_count': len(section_content),
                            'token_count': len(section_content.split()),
                            'has_tables': '|' in section_content and '---' in section_content,
                            'has_images': '![' in section_content
                        }
                    ))
                
                # Iniciar nueva sección
                current_heading = line_stripped.lstrip('#').strip()
                current_section = [line]
                current_size = len(line)
            else:
                current_section.append(line)
                current_size += len(line) + 1  # +1 por el \n
                
                # Si la sección es muy grande, crear chunk
                if current_size >= self.config['max_chunk_size']:
                    section_content = '\n'.join(current_section)
                    chunks.append(Chunk(
                        content=section_content,
                        chunk_index=len(chunks),
                        chunk_type='section',
                        metadata={
                            'heading': current_heading,
                            'char_count': len(section_content),
                            'token_count': len(section_content.split()),
                            'has_tables': '|' in section_content and '---' in section_content,
                            'has_images': '![' in section_content
                        }
                    ))
                    # Mantener últimas líneas para overlap
                    overlap_lines = current_section[-5:] if len(current_section) > 5 else current_section
                    current_section = overlap_lines
                    current_size = sum(len(l) + 1 for l in overlap_lines)
        
        # Guardar última sección
        if current_section and current_size >= self.config['min_chunk_size']:
            section_content = '\n'.join(current_section)
            chunks.append(Chunk(
                content=section_content,
                chunk_index=len(chunks),
                chunk_type='section',
                metadata={
                    'heading': current_heading,
                    'char_count': len(section_content),
                    'token_count': len(section_content.split()),
                    'has_tables': '|' in section_content and '---' in section_content,
                    'has_images': '![' in section_content
                }
            ))
        
        return chunks
    
    async def _chunk_by_headings(self, doc: Dict[str, Any]) -> List[Chunk]:
        """Chunk document by headings structure - semantic chunking."""
        headings = doc.get('headings', [])
        paragraphs = doc.get('paragraphs', [])
        
        if not headings:
            return await self._chunk_by_paragraphs(doc)
        
        # Si hay muchos headings pero pocos párrafos, usar chunking por párrafos
        # para evitar crear chunks gigantes
        if len(headings) > len(paragraphs) * 2:
            # Demasiados headings comparado con párrafos - usar chunking por párrafos
            return await self._chunk_by_paragraphs(doc)
        
        chunks = []
        para_index = 0
        max_chunk_size = self.config['max_chunk_size']
        
        for heading_idx, heading in enumerate(headings):
            heading_text = heading.get('text', '').strip()
            heading_level = heading.get('level', 1)
            
            if not heading_text:
                continue
            
            # Collect paragraphs for this heading section
            # Limit: máximo 10 párrafos por heading o hasta el tamaño máximo
            section_paras = []
            section_metadata = []
            section_size = 0
            max_paras_per_heading = 10  # Límite razonable
            
            # Agregar párrafos hasta alcanzar el tamaño máximo o encontrar el siguiente heading
            while para_index < len(paragraphs) and len(section_paras) < max_paras_per_heading:
                para = paragraphs[para_index]
                para_text = para.get('text', '').strip()
                
                if not para_text:
                    para_index += 1
                    continue
                
                para_size = len(para_text)
                
                # Si agregar este párrafo excede el tamaño máximo, crear chunk antes
                if section_size + para_size > max_chunk_size and section_paras:
                    # Crear chunk con la sección actual
                    section_content = f"{heading_text}\n\n" + "\n\n".join(section_paras)
                    if len(section_content) >= self.config['min_chunk_size']:
                        # Combinar metadata de los párrafos
                        combined_metadata = {
                            'heading': heading_text,
                            'heading_level': heading_level,
                            'char_count': len(section_content),
                            'token_count': len(section_content.split())
                        }
                        
                        # Preservar metadata de páginas
                        pages = [m.get('page') for m in section_metadata if m.get('page')]
                        if pages:
                            combined_metadata['page'] = pages[0]
                            if len(pages) > 1 and pages[-1] != pages[0]:
                                combined_metadata['page_end'] = pages[-1]
                        
                        # Preservar source
                        sources = [m.get('source') for m in section_metadata if m.get('source')]
                        if sources:
                            if len(set(sources)) > 1:
                                combined_metadata['source'] = 'pdf-hybrid'
                            else:
                                combined_metadata['source'] = sources[0]
                        
                        combined_metadata['has_ocr'] = any(m.get('has_ocr', False) for m in section_metadata)
                        combined_metadata['has_text'] = any(m.get('has_text', False) for m in section_metadata)
                        
                        chunks.append(Chunk(
                            content=section_content,
                            chunk_index=len(chunks),
                            chunk_type='section',
                            metadata=combined_metadata
                        ))
                    
                    # Reiniciar sección con el párrafo actual
                    section_paras = [para_text]
                    section_metadata = [{
                        'page': para.get('page'),
                        'source': para.get('source', 'unknown'),
                        'has_ocr': para.get('has_ocr', False),
                        'has_text': para.get('has_text', False)
                    }]
                    section_size = para_size
                    para_index += 1
                    break  # Salir del bucle para procesar este chunk antes de continuar
                else:
                    # Agregar párrafo a la sección
                    section_paras.append(para_text)
                    section_metadata.append({
                        'page': para.get('page'),
                        'source': para.get('source', 'unknown'),
                        'has_ocr': para.get('has_ocr', False),
                        'has_text': para.get('has_text', False)
                    })
                    section_size += para_size
                    para_index += 1
            
            # Finalizar sección si tiene contenido
            if section_paras:
                section_content = f"{heading_text}\n\n" + "\n\n".join(section_paras)
                if len(section_content) >= self.config['min_chunk_size']:
                    # Combinar metadata
                    combined_metadata = {
                        'heading': heading_text,
                        'heading_level': heading_level,
                        'char_count': len(section_content),
                        'token_count': len(section_content.split())
                    }
                    
                    pages = [m.get('page') for m in section_metadata if m.get('page')]
                    if pages:
                        combined_metadata['page'] = pages[0]
                        if len(pages) > 1 and pages[-1] != pages[0]:
                            combined_metadata['page_end'] = pages[-1]
                    
                    sources = [m.get('source') for m in section_metadata if m.get('source')]
                    if sources:
                        if len(set(sources)) > 1:
                            combined_metadata['source'] = 'pdf-hybrid'
                        else:
                            combined_metadata['source'] = sources[0]
                    
                    combined_metadata['has_ocr'] = any(m.get('has_ocr', False) for m in section_metadata)
                    combined_metadata['has_text'] = any(m.get('has_text', False) for m in section_metadata)
                    
                    chunks.append(Chunk(
                        content=section_content,
                        chunk_index=len(chunks),
                        chunk_type='section',
                        metadata=combined_metadata
                    ))
        
        # Agregar párrafos restantes si los hay
        if para_index < len(paragraphs):
            remaining_paras = [
                {
                    'text': p.get('text', ''),
                    'metadata': {
                        'page': p.get('page'),
                        'source': p.get('source', 'unknown'),
                        'has_ocr': p.get('has_ocr', False),
                        'has_text': p.get('has_text', False)
                    }
                }
                for p in paragraphs[para_index:] if p.get('text', '').strip()
            ]
            if remaining_paras:
                chunks.extend(await self._chunk_text_list_with_metadata(remaining_paras, 'paragraph'))
        
        return chunks
    
    async def _chunk_by_paragraphs(self, doc: Dict[str, Any]) -> List[Chunk]:
        """Chunk document by paragraphs with overlap for better context, preserving metadata."""
        paragraphs = doc.get('paragraphs', [])
        
        # Preservar metadata de cada párrafo (página, source, etc.)
        para_data = [
            {
                'text': p.get('text', ''),
                'metadata': {
                    'page': p.get('page'),
                    'source': p.get('source', 'unknown'),
                    'has_ocr': p.get('has_ocr', False),
                    'has_text': p.get('has_text', False)
                }
            }
            for p in paragraphs if p.get('text', '').strip()
        ]
        
        return await self._chunk_text_list_with_metadata(para_data, 'paragraph')
    
    async def _chunk_text_list(self, texts: List[str], chunk_type: str) -> List[Chunk]:
        """Chunk a list of texts with overlap."""
        # Wrapper para mantener compatibilidad
        para_data = [{'text': text, 'metadata': {}} for text in texts]
        return await self._chunk_text_list_with_metadata(para_data, chunk_type)
    
    async def _chunk_text_list_with_metadata(self, para_data: List[Dict[str, Any]], chunk_type: str) -> List[Chunk]:
        """Chunk a list of texts with overlap, preserving metadata."""
        chunks = []
        current_chunk = []
        current_metadata = []  # Metadata de los párrafos en el chunk actual
        current_size = 0
        overlap_buffer = []  # For overlap
        overlap_metadata = []  # Metadata del overlap
        
        for para in para_data:
            text = para.get('text', '')
            para_metadata = para.get('metadata', {})
            text_size = len(text)  # Character count (more accurate than tokens)
            
            # If adding this text would exceed max size, finalize current chunk
            if current_size + text_size > self.config['max_chunk_size'] and current_chunk:
                # Create chunk with overlap
                chunk_content = '\n\n'.join(current_chunk)
                if len(chunk_content) >= self.config['min_chunk_size']:
                    # Combinar metadata: página (primera y última), source, etc.
                    combined_metadata = {
                        'token_count': len(chunk_content.split()),
                        'char_count': len(chunk_content)
                    }
                    
                    # Preservar metadata de páginas/sheets/slides
                    pages = [m.get('page') for m in current_metadata if m.get('page')]
                    if pages:
                        combined_metadata['page'] = pages[0]  # Primera página
                        if len(pages) > 1 and pages[-1] != pages[0]:
                            combined_metadata['page_end'] = pages[-1]  # Última página
                    
                    # Preservar metadata de sheets (Excel)
                    sheets = [m.get('sheet') for m in current_metadata if m.get('sheet')]
                    sheet_numbers = [m.get('sheet_number') for m in current_metadata if m.get('sheet_number')]
                    if sheets:
                        combined_metadata['sheet'] = sheets[0]  # Primera hoja
                        if sheet_numbers:
                            combined_metadata['sheet_number'] = sheet_numbers[0]
                            # Si no hay page pero hay sheet_number, usar sheet_number como page
                            if not combined_metadata.get('page') and sheet_numbers[0]:
                                combined_metadata['page'] = sheet_numbers[0]
                    
                    # Preservar metadata de slides (PowerPoint)
                    slides = [m.get('slide') for m in current_metadata if m.get('slide')]
                    if slides:
                        combined_metadata['slide'] = slides[0]  # Primera slide
                        # Si no hay page pero hay slide, usar slide como page
                        if not combined_metadata.get('page') and slides[0]:
                            combined_metadata['page'] = slides[0]
                    
                    # Preservar source (pdf-text, pdf-ocr, pdf-hybrid, etc.)
                    sources = [m.get('source') for m in current_metadata if m.get('source')]
                    if sources:
                        # Si hay múltiples sources, usar el más común o 'hybrid'
                        if len(set(sources)) > 1:
                            combined_metadata['source'] = 'pdf-hybrid'
                        else:
                            combined_metadata['source'] = sources[0]
                    
                    # Preservar flags de OCR
                    combined_metadata['has_ocr'] = any(m.get('has_ocr', False) for m in current_metadata)
                    combined_metadata['has_text'] = any(m.get('has_text', False) for m in current_metadata)
                    
                    chunks.append(Chunk(
                        content=chunk_content,
                        chunk_index=len(chunks),
                        chunk_type=chunk_type,
                        metadata=combined_metadata
                    ))
                
                # Keep last N paragraphs for overlap
                overlap_size = self.config['chunk_overlap']
                overlap_buffer = []
                overlap_metadata = []
                overlap_chars = 0
                for i in range(len(current_chunk) - 1, -1, -1):
                    para_text = current_chunk[i]
                    if overlap_chars + len(para_text) <= overlap_size:
                        overlap_buffer.insert(0, para_text)
                        overlap_metadata.insert(0, current_metadata[i])
                        overlap_chars += len(para_text)
                    else:
                        break
                
                # Start new chunk with overlap
                current_chunk = overlap_buffer.copy()
                current_metadata = overlap_metadata.copy()
                current_size = sum(len(p) for p in current_chunk)
            
            current_chunk.append(text)
            current_metadata.append(para_metadata)
            current_size += text_size
        
        # Add remaining chunk
        if current_chunk:
            chunk_content = '\n\n'.join(current_chunk)
            if len(chunk_content) >= self.config['min_chunk_size']:
                # Combinar metadata para el último chunk
                combined_metadata = {
                    'token_count': len(chunk_content.split()),
                    'char_count': len(chunk_content)
                }
                
                pages = [m.get('page') for m in current_metadata if m.get('page')]
                if pages:
                    combined_metadata['page'] = pages[0]
                    if len(pages) > 1 and pages[-1] != pages[0]:
                        combined_metadata['page_end'] = pages[-1]
                
                sources = [m.get('source') for m in current_metadata if m.get('source')]
                if sources:
                    if len(set(sources)) > 1:
                        combined_metadata['source'] = 'pdf-hybrid'
                    else:
                        combined_metadata['source'] = sources[0]
                
                combined_metadata['has_ocr'] = any(m.get('has_ocr', False) for m in current_metadata)
                combined_metadata['has_text'] = any(m.get('has_text', False) for m in current_metadata)
                
                chunks.append(Chunk(
                    content=chunk_content,
                    chunk_index=len(chunks),
                    chunk_type=chunk_type,
                    metadata=combined_metadata
                ))
        
        return chunks
    
    async def _chunk_tables(self, tables: List[Dict[str, Any]]) -> List[Chunk]:
        """
        Chunk tables con formato Markdown de alta calidad.
        
        ✅ Mejora: Convierte tablas a formato Markdown estándar para mejor preservación.
        """
        chunks = []
        for table_idx, table in enumerate(tables):
            rows = table.get('rows', [])
            headers = table.get('headers', [])
            sheet = table.get('sheet', '')
            
            if not rows:
                continue
            
            # ✅ Formato Markdown para tablas
            table_markdown = []
            
            if sheet:
                table_markdown.append(f"**Hoja: {sheet}**\n")
            
            # Headers
            if headers:
                # Limpiar headers (convertir a string, eliminar None)
                headers_clean = [str(h).strip() if h is not None else "" for h in headers]
                table_markdown.append("| " + " | ".join(headers_clean) + " |")
                # Separador markdown
                table_markdown.append("| " + " | ".join(["---"] * len(headers_clean)) + " |")
            
            # Data rows (limitar para no hacer chunks enormes)
            max_rows = min(len(rows), self.config['table_max_rows'])
            for row in rows[:max_rows]:
                # Limpiar y convertir a string
                row_clean = [str(cell).strip().replace('\n', ' ') if cell is not None else "" for cell in row]
                # Asegurar mismo número de columnas que headers
                if headers:
                    while len(row_clean) < len(headers):
                        row_clean.append("")
                    row_clean = row_clean[:len(headers)]
                
                table_markdown.append("| " + " | ".join(row_clean) + " |")
            
            table_md_text = "\n".join(table_markdown)
            
            # Si la tabla es muy grande, dividirla
            if len(table_md_text) > self.config['max_chunk_size']:
                # Dividir en múltiples chunks preservando formato markdown
                chunk_texts = []
                current_chunk = []
                current_size = 0
                
                # Incluir headers en cada chunk
                header_lines = table_markdown[:2] if headers else []
                
                for line in table_markdown[2:] if headers else table_markdown:  # Saltar headers
                    line_size = len(line) + 1  # +1 por \n
                    if current_size + line_size > self.config['max_chunk_size'] and current_chunk:
                        # Crear chunk con headers + filas actuales
                        chunk_content = "\n".join(header_lines + current_chunk) if header_lines else "\n".join(current_chunk)
                        chunk_texts.append(chunk_content)
                        current_chunk = [line]
                        current_size = line_size
                    else:
                        current_chunk.append(line)
                        current_size += line_size
                
                # Último chunk
                if current_chunk:
                    chunk_content = "\n".join(header_lines + current_chunk) if header_lines else "\n".join(current_chunk)
                    chunk_texts.append(chunk_content)
                
                for chunk_idx, chunk_text in enumerate(chunk_texts):
                    chunks.append(Chunk(
                        content=chunk_text,
                        chunk_index=len(chunks),
                        chunk_type='table',
                        metadata={
                            'table_index': table_idx,
                            'has_headers': bool(headers),
                            'table_part': chunk_idx + 1,
                            'total_parts': len(chunk_texts),
                            'format': 'markdown'
                        }
                    ))
            else:
                chunks.append(Chunk(
                    content=table_md_text,
                    chunk_index=len(chunks),
                    chunk_type='table',
                    metadata={
                        'table_index': table_idx,
                        'has_headers': bool(headers),
                        'rows': len(rows),
                        'format': 'markdown'
                    }
                ))
        
        return chunks
    
    async def _chunk_lists(self, lists: List[Dict[str, Any]]) -> List[Chunk]:
        """Chunk lists with proper formatting."""
        chunks = []
        for list_item in lists:
            list_text = list_item.get('text', str(list_item))
            
            if not list_text.strip():
                continue
            
            # Format as list item
            formatted_text = f"• {list_text}"
            
            chunks.append(Chunk(
                content=formatted_text,
                chunk_index=len(chunks),
                chunk_type='list',
                metadata={'item_length': len(list_text)}
            ))
        
        return chunks
    
    def chunk_text(self, text: str) -> List[Dict[str, Any]]:
        """
        Chunk plain text string into chunks.
        
        This is a synchronous wrapper that accepts plain text.
        Used by connector providers that extract text directly from APIs.
        
        Args:
            text: Plain text string to chunk
        
        Returns:
            List of chunk dictionaries with keys:
            - content: str
            - chunk_index: int
            - chunk_type: str
            - metadata: dict
            - content_hash: str
        """
        if not text or not text.strip():
            return []
        
        # Convert plain text to paragraphs
        paragraphs = []
        for para in text.split('\n\n'):
            para = para.strip()
            if para:
                # Further split by single newlines if too long
                if len(para) > self.config['max_chunk_size']:
                    for line in para.split('\n'):
                        if line.strip():
                            paragraphs.append({
                                'text': line.strip(),
                                'metadata': {}
                            })
                else:
                    paragraphs.append({
                        'text': para,
                        'metadata': {}
                    })
        
        if not paragraphs:
            return []
        
        # Simple synchronous chunking approach
        chunks = []
        current_chunk = []
        current_size = 0
        chunk_index = 0
        
        for para in paragraphs:
            para_text = para['text']
            para_size = len(para_text)
            
            # If adding this paragraph would exceed max size, finalize current chunk
            if current_size + para_size > self.config['max_chunk_size'] and current_chunk:
                chunk_content = '\n\n'.join(current_chunk)
                if len(chunk_content) >= self.config['min_chunk_size']:
                    chunk_obj = Chunk(
                        content=chunk_content,
                        chunk_index=chunk_index,
                        chunk_type='paragraph',
                        metadata={
                            'token_count': len(chunk_content.split()),
                            'char_count': len(chunk_content)
                        }
                    )
                    chunk_dict = chunk_obj.to_dict()
                    # Ensure content_hash is included
                    if 'content_hash' not in chunk_dict:
                        chunk_dict['content_hash'] = chunk_obj._calculate_hash()
                    chunks.append(chunk_dict)
                    chunk_index += 1
                
                # Start new chunk with overlap
                overlap_size = min(self.config['chunk_overlap'], current_size)
                overlap_text = chunk_content[-overlap_size:] if chunk_content else ''
                current_chunk = [overlap_text] if overlap_text else []
                current_size = len(overlap_text)
            
            current_chunk.append(para_text)
            current_size += para_size
        
        # Add remaining chunk
        if current_chunk:
            chunk_content = '\n\n'.join(current_chunk)
            if len(chunk_content) >= self.config['min_chunk_size']:
                chunk_obj = Chunk(
                    content=chunk_content,
                    chunk_index=chunk_index,
                    chunk_type='paragraph',
                    metadata={
                        'token_count': len(chunk_content.split()),
                        'char_count': len(chunk_content)
                    }
                )
                chunks.append(chunk_obj.to_dict())
        
        return chunks

