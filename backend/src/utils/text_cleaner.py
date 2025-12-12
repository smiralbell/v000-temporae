"""
Utilidades para limpiar y convertir texto a Markdown estructurado.

Este módulo proporciona funciones para:
1. Limpiar texto bruto de saltos de línea, espacios y caracteres corruptos
2. Convertir texto limpio a Markdown estructurado con títulos, listas y secciones
"""
import re
from typing import List, Optional


def clean_extracted_text(raw_text: str) -> str:
    """
    Limpia el texto bruto eliminando saltos de línea innecesarios, espacios sueltos
    y caracteres corruptos.
    
    Args:
        raw_text: Texto bruto con saltos \n \n y espacios
        
    Returns:
        Texto limpio con saltos de línea normalizados
        
    Ejemplo:
        Entrada: "Hola\n \nque\n \ntal"
        Salida: "Hola\n\nque tal"
    """
    if not raw_text:
        return ""
    
    # 1. Normalizar saltos de línea: \r\n -> \n
    text = raw_text.replace('\r\n', '\n').replace('\r', '\n')
    
    # 2. Eliminar espacios sueltos antes de saltos de línea: " \n" -> "\n"
    text = re.sub(r' +\n', '\n', text)
    
    # 3. Eliminar saltos de línea múltiples con espacios: "\n \n" -> "\n\n"
    text = re.sub(r'\n\s+\n', '\n\n', text)
    
    # 4. Eliminar espacios al inicio y final de cada línea
    lines = text.split('\n')
    cleaned_lines = [line.strip() for line in lines]
    text = '\n'.join(cleaned_lines)
    
    # 5. Normalizar múltiples saltos de línea consecutivos (máximo 2)
    text = re.sub(r'\n{3,}', '\n\n', text)
    
    # 6. Eliminar líneas completamente vacías al inicio y final
    text = text.strip()
    
    # 7. Eliminar caracteres corruptos o no imprimibles (excepto saltos de línea y tabs)
    text = ''.join(char for char in text if char.isprintable() or char in '\n\t')
    
    return text


def convert_to_markdown(clean_text: str) -> str:
    """
    Convierte texto limpio a Markdown estructurado.
    
    Detecta:
    - Títulos (palabras solas en una línea o líneas cortas en mayúsculas)
    - Listas con bullets (●, •, -, *, etc.)
    - Enumeraciones (1), 2), etc.)
    - Secciones y subtítulos
    
    Args:
        clean_text: Texto limpio sin saltos de línea corruptos
        
    Returns:
        Texto en formato Markdown estructurado
        
    Ejemplo:
        Entrada: "Ethical\n\nGovernance\n\nIntegrity\n\nDepartamento:\nAI Governance"
        Salida: "# Ethical Governance Integrity\n\n## Departamento\n\nAI Governance"
    """
    if not clean_text:
        return ""
    
    lines = clean_text.split('\n')
    markdown_lines: List[str] = []
    i = 0
    in_list = False  # Track si estamos en una lista
    
    while i < len(lines):
        line = lines[i].strip()
        
        if not line:
            # Línea vacía: mantener como separador, pero cerrar listas
            if in_list:
                in_list = False
            if markdown_lines and markdown_lines[-1] != '':
                markdown_lines.append('')
            i += 1
            continue
        
        # Detectar listas con bullets (prioridad alta)
        bullet_match = re.match(r'^[\s]*[●•\-\*\+]\s+(.+)$', line)
        if bullet_match:
            content = bullet_match.group(1).strip()
            if not in_list and markdown_lines and markdown_lines[-1] != '':
                # Añadir línea vacía antes de empezar lista
                markdown_lines.append('')
            markdown_lines.append(f"- {content}")
            in_list = True
            i += 1
            continue
        
        # Detectar enumeraciones: 1), 2), etc.
        enum_match = re.match(r'^[\s]*(\d+)[\.\)]\s+(.+)$', line)
        if enum_match:
            num = enum_match.group(1)
            content = enum_match.group(2).strip()
            if not in_list and markdown_lines and markdown_lines[-1] != '':
                markdown_lines.append('')
            # Convertir a heading de nivel 3 con número
            markdown_lines.append(f"### {num}) {content}")
            in_list = False
            i += 1
            continue
        
        # Detectar secciones con dos puntos al final: "Departamento:" -> "## Departamento"
        section_match = re.match(r'^([A-Z][a-zA-Z\s]+):\s*$', line)
        if section_match:
            section_name = section_match.group(1).strip()
            if in_list:
                in_list = False
                markdown_lines.append('')
            markdown_lines.append(f"## {section_name}")
            markdown_lines.append('')
            i += 1
            continue
        
        # Detectar separadores: líneas con solo guiones o iguales
        if re.match(r'^[\-\=]{3,}$', line):
            if in_list:
                in_list = False
            markdown_lines.append('---')
            markdown_lines.append('')
            i += 1
            continue
        
        # Detectar títulos: líneas cortas (menos de 60 chars) que son palabras solas o en mayúsculas
        is_short_line = len(line) < 60
        is_all_caps = line.isupper() and len(line.split()) <= 6
        is_single_word = len(line.split()) == 1 and line and line[0].isupper()
        is_title_pattern = re.match(r'^[A-Z][a-zA-Z\s\(\)]+$', line) and len(line.split()) <= 6
        
        # Detectar si es un título seguido de contenido
        next_line = lines[i + 1].strip() if i + 1 < len(lines) else ""
        has_content_after = next_line and len(next_line) > 15
        
        if (is_short_line and (is_all_caps or is_single_word or is_title_pattern)) and has_content_after:
            # Es un título: convertir a heading
            # Si la siguiente línea también es corta, puede ser parte del título
            title_parts = [line]
            j = i + 1
            while j < len(lines) and j < i + 4:  # Máximo 4 líneas para título
                next_line_check = lines[j].strip()
                if not next_line_check:
                    break
                if len(next_line_check) < 60 and (next_line_check.isupper() or len(next_line_check.split()) <= 4):
                    title_parts.append(next_line_check)
                    j += 1
                else:
                    break
            
            # Unir partes del título
            full_title = ' '.join(title_parts)
            if in_list:
                in_list = False
                markdown_lines.append('')
            
            # Determinar nivel de heading basado en contexto
            if markdown_lines and markdown_lines[-1].startswith('#'):
                # Ya hay un heading, este es un subheading
                markdown_lines.append(f"## {full_title}")
            else:
                markdown_lines.append(f"# {full_title}")
            
            markdown_lines.append('')  # Línea vacía después del título
            i = j
            continue
        
        # Línea normal: mantener como párrafo
        if in_list:
            in_list = False
            markdown_lines.append('')
        
        # Si la línea anterior no es un párrafo, añadir línea vacía
        if markdown_lines and not markdown_lines[-1].startswith('#') and not markdown_lines[-1].startswith('-') and markdown_lines[-1] != '':
            # Añadir línea vacía antes del nuevo párrafo
            markdown_lines.append('')
        
        markdown_lines.append(line)
        i += 1
    
    # Unir todas las líneas
    result = '\n'.join(markdown_lines)
    
    # Limpiar múltiples líneas vacías consecutivas (máximo 2)
    result = re.sub(r'\n{3,}', '\n\n', result)
    
    # Eliminar líneas vacías al inicio y final
    result = result.strip()
    
    return result


def clean_and_convert_to_markdown(raw_text: str) -> str:
    """
    Función combinada que limpia el texto y lo convierte a Markdown.
    
    Args:
        raw_text: Texto bruto con saltos de línea corruptos
        
    Returns:
        Texto en formato Markdown limpio y estructurado
    """
    if not raw_text:
        return ""
    
    # Primero limpiar
    clean_text = clean_extracted_text(raw_text)
    
    # Luego convertir a Markdown
    markdown_text = convert_to_markdown(clean_text)
    
    return markdown_text
