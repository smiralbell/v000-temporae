"""Structured Indexer - Indexación estructurada con metadata rica."""
from typing import Dict, Any, List, Optional
import hashlib
import json
from datetime import datetime


class StructuredIndexer:
    """
    Indexador estructurado que crea "unidades inteligentes" con metadata rica
    en lugar de chunks planos.
    
    Cada documento se analiza para extraer:
    - Secciones y jerarquías
    - Tablas
    - Títulos y headings
    - Páginas
    - Conceptos clave
    - Resúmenes semánticos
    """
    
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
    
    def create_intelligent_units(
        self,
        parsed_document: Dict[str, Any],
        document_id: str,
        document_metadata: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Crea unidades inteligentes a partir de un documento parseado.
        
        Args:
            parsed_document: Documento parseado con estructura (headings, paragraphs, tables, etc.)
            document_id: ID del documento
            document_metadata: Metadata adicional del documento
        
        Returns:
            Lista de unidades inteligentes con metadata rica
        """
        units = []
        
        # Extraer estructura del documento
        headings = parsed_document.get('headings', [])
        paragraphs = parsed_document.get('paragraphs', [])
        tables = parsed_document.get('tables', [])
        lists = parsed_document.get('lists', [])
        
        # Crear unidades por secciones (basadas en headings)
        section_units = self._create_section_units(
            headings, paragraphs, document_id, document_metadata
        )
        units.extend(section_units)
        
        # Crear unidades para tablas
        table_units = self._create_table_units(
            tables, document_id, document_metadata
        )
        units.extend(table_units)
        
        # Crear unidades para listas importantes
        list_units = self._create_list_units(
            lists, document_id, document_metadata
        )
        units.extend(list_units)
        
        # Crear unidades para párrafos sin sección
        orphan_paragraphs = self._find_orphan_paragraphs(paragraphs, headings)
        if orphan_paragraphs:
            paragraph_units = self._create_paragraph_units(
                orphan_paragraphs, document_id, document_metadata
            )
            units.extend(paragraph_units)
        
        # Enriquecer con conceptos clave y resúmenes
        for unit in units:
            unit = self._enrich_unit(unit)
        
        # Ordenar por posición en documento
        units.sort(key=lambda u: u.get('position', {}).get('start_char', 0))
        
        # Asignar índices
        for i, unit in enumerate(units):
            unit['unit_index'] = i
            unit['unit_id'] = self._generate_unit_id(document_id, i, unit)
        
        return units
    
    def _create_section_units(
        self,
        headings: List[Dict[str, Any]],
        paragraphs: List[Dict[str, Any]],
        document_id: str,
        document_metadata: Optional[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Crea unidades inteligentes basadas en secciones (headings)."""
        units = []
        
        if not headings:
            return units
        
        # Agrupar párrafos por sección
        current_section = None
        current_paragraphs = []
        heading_index = 0
        
        for para in paragraphs:
            para_text = para.get('text', '')
            para_pos = para.get('position', {})
            
            # Verificar si este párrafo pertenece a una nueva sección
            # (simplificado: asumimos orden secuencial)
            if heading_index < len(headings):
                heading = headings[heading_index]
                heading_text = heading.get('text', '')
                heading_level = heading.get('level', 1)
                
                # Si el párrafo está después del heading, crear sección
                if current_section is None:
                    current_section = {
                        'heading': heading_text,
                        'heading_level': heading_level,
                        'heading_index': heading_index
                    }
                    heading_index += 1
                
                current_paragraphs.append(para)
            else:
                current_paragraphs.append(para)
        
        # Crear unidad para la sección actual
        if current_section and current_paragraphs:
            content = "\n\n".join([p.get('text', '') for p in current_paragraphs])
            
            unit = {
                'type': 'section',
                'content': content,
                'document_id': document_id,
                'heading': current_section['heading'],
                'heading_level': current_section['heading_level'],
                'position': {
                    'start_char': current_paragraphs[0].get('position', {}).get('start_char', 0),
                    'end_char': current_paragraphs[-1].get('position', {}).get('end_char', 0)
                },
                'metadata': {
                    'section_type': 'heading_section',
                    'heading_text': current_section['heading'],
                    'heading_level': current_section['heading_level'],
                    'paragraph_count': len(current_paragraphs),
                    'char_count': len(content),
                    'document_metadata': document_metadata or {}
                }
            }
            units.append(unit)
        
        return units
    
    def _create_table_units(
        self,
        tables: List[Dict[str, Any]],
        document_id: str,
        document_metadata: Optional[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Crea unidades inteligentes para tablas."""
        units = []
        
        for table_idx, table in enumerate(tables):
            rows = table.get('rows', [])
            headers = table.get('headers', [])
            sheet = table.get('sheet', '')
            position = table.get('position', {})
            
            if not rows:
                continue
            
            # Formatear tabla como texto estructurado
            table_lines = []
            if sheet:
                table_lines.append(f"Hoja: {sheet}")
            
            if headers:
                table_lines.append(" | ".join(str(h) for h in headers))
                table_lines.append("-" * 50)
            
            # Limitar filas para evitar unidades muy grandes
            max_rows = min(len(rows), 20)
            for row in rows[:max_rows]:
                table_lines.append(" | ".join(str(cell) for cell in row))
            
            content = "\n".join(table_lines)
            
            unit = {
                'type': 'table',
                'content': content,
                'document_id': document_id,
                'position': position,
                'metadata': {
                    'table_index': table_idx,
                    'has_headers': bool(headers),
                    'row_count': len(rows),
                    'column_count': len(headers) if headers else (len(rows[0]) if rows else 0),
                    'sheet': sheet,
                    'document_metadata': document_metadata or {}
                }
            }
            units.append(unit)
        
        return units
    
    def _create_list_units(
        self,
        lists: List[Dict[str, Any]],
        document_id: str,
        document_metadata: Optional[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Crea unidades inteligentes para listas importantes."""
        units = []
        
        for list_item in lists:
            list_text = list_item.get('text', '')
            position = list_item.get('position', {})
            
            if not list_text.strip() or len(list_text) < 20:
                continue  # Ignorar listas muy cortas
            
            unit = {
                'type': 'list',
                'content': f"• {list_text}",
                'document_id': document_id,
                'position': position,
                'metadata': {
                    'list_type': 'bulleted',
                    'item_length': len(list_text),
                    'document_metadata': document_metadata or {}
                }
            }
            units.append(unit)
        
        return units
    
    def _create_paragraph_units(
        self,
        paragraphs: List[Dict[str, Any]],
        document_id: str,
        document_metadata: Optional[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Crea unidades para párrafos huérfanos (sin sección)."""
        units = []
        
        # Agrupar párrafos cercanos
        current_group = []
        for para in paragraphs:
            para_text = para.get('text', '')
            if not para_text.strip() or len(para_text) < 50:
                continue
            
            current_group.append(para)
            
            # Si el grupo es suficientemente grande, crear unidad
            if len(current_group) >= 2 or len(para_text) > 500:
                content = "\n\n".join([p.get('text', '') for p in current_group])
                
                unit = {
                    'type': 'paragraph_group',
                    'content': content,
                    'document_id': document_id,
                    'position': {
                        'start_char': current_group[0].get('position', {}).get('start_char', 0),
                        'end_char': current_group[-1].get('position', {}).get('end_char', 0)
                    },
                    'metadata': {
                        'paragraph_count': len(current_group),
                        'char_count': len(content),
                        'document_metadata': document_metadata or {}
                    }
                }
                units.append(unit)
                current_group = []
        
        # Agregar grupo restante
        if current_group:
            content = "\n\n".join([p.get('text', '') for p in current_group])
            unit = {
                'type': 'paragraph_group',
                'content': content,
                'document_id': document_id,
                'position': {
                    'start_char': current_group[0].get('position', {}).get('start_char', 0),
                    'end_char': current_group[-1].get('position', {}).get('end_char', 0)
                },
                'metadata': {
                    'paragraph_count': len(current_group),
                    'char_count': len(content),
                    'document_metadata': document_metadata or {}
                }
            }
            units.append(unit)
        
        return units
    
    def _find_orphan_paragraphs(
        self,
        paragraphs: List[Dict[str, Any]],
        headings: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Encuentra párrafos que no pertenecen a ninguna sección."""
        # Simplificado: asumimos que todos los párrafos son huérfanos si no hay headings
        if not headings:
            return paragraphs
        
        # En una implementación real, se verificaría la posición de los párrafos
        # respecto a los headings. Por ahora, retornamos vacío si hay headings.
        return []
    
    def _enrich_unit(self, unit: Dict[str, Any]) -> Dict[str, Any]:
        """Enriquece una unidad con conceptos clave y resúmenes."""
        content = unit.get('content', '')
        
        # Extraer conceptos clave simples (palabras importantes)
        concepts = self._extract_key_concepts(content)
        
        # Crear resumen simple (primeras 200 caracteres)
        summary = content[:200] + "..." if len(content) > 200 else content
        
        # Agregar a metadata
        unit['metadata']['key_concepts'] = concepts
        unit['metadata']['summary'] = summary
        unit['metadata']['enriched_at'] = datetime.utcnow().isoformat()
        
        return unit
    
    def _extract_key_concepts(self, text: str, max_concepts: int = 10) -> List[str]:
        """Extrae conceptos clave de un texto."""
        import re
        from collections import Counter
        
        # Tokenizar y filtrar stop words
        words = re.findall(r'\b\w+\b', text.lower())
        stop_words = {
            'que', 'es', 'de', 'la', 'el', 'un', 'una', 'y', 'o', 'en', 'con', 'por', 'para',
            'del', 'las', 'los', 'un', 'una', 'cuanto', 'cuesta', 'precio', 'cual', 'como',
            'son', 'tiene', 'tienen', 'ser', 'estar', 'haber', 'este', 'esta', 'estos', 'estas'
        }
        
        # Filtrar palabras cortas y stop words
        filtered_words = [w for w in words if len(w) > 3 and w not in stop_words]
        
        # Contar frecuencia
        word_freq = Counter(filtered_words)
        
        # Obtener top conceptos
        top_concepts = [word for word, count in word_freq.most_common(max_concepts)]
        
        return top_concepts
    
    def _generate_unit_id(
        self,
        document_id: str,
        unit_index: int,
        unit: Dict[str, Any]
    ) -> str:
        """Genera un ID único para la unidad."""
        content_hash = hashlib.sha256(
            f"{document_id}_{unit_index}_{unit.get('content', '')[:100]}".encode()
        ).hexdigest()[:16]
        
        return f"{document_id}_{unit_index}_{content_hash}"
    
    def prepare_for_storage(
        self,
        units: List[Dict[str, Any]],
        acl_users: List[str],
        acl_groups: List[str] = None,
        acl_roles: List[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Prepara unidades para almacenamiento en Qdrant y PostgreSQL.
        
        Separa:
        - Embeddings y metadata ligera → Qdrant
        - Texto completo y estructura → PostgreSQL
        """
        prepared = []
        
        for unit in units:
            # Metadata ligera para Qdrant
            qdrant_metadata = {
                'unit_id': unit.get('unit_id'),
                'unit_index': unit.get('unit_index'),
                'document_id': unit.get('document_id'),
                'type': unit.get('type'),
                'heading': unit.get('heading'),
                'heading_level': unit.get('heading_level'),
                'key_concepts': unit.get('metadata', {}).get('key_concepts', []),
                'summary': unit.get('metadata', {}).get('summary', ''),
                'char_count': len(unit.get('content', '')),
                'position': unit.get('position', {})
            }
            
            # Contenido completo para PostgreSQL
            full_content = unit.get('content', '')
            
            prepared.append({
                'unit_id': unit.get('unit_id'),
                'document_id': unit.get('document_id'),
                'content': full_content,  # Para embedding
                'content_full': full_content,  # Para PostgreSQL
                'metadata': qdrant_metadata,
                'metadata_full': unit.get('metadata', {}),  # Metadata completa para PostgreSQL
                'acl_users': acl_users,
                'acl_groups': acl_groups or [],
                'acl_roles': acl_roles or []
            })
        
        return prepared

