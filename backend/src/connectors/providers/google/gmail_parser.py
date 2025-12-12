"""
FASE 2: Parser para emails de Gmail.

Extrae y estructura contenido de emails para ingestion.
"""
from typing import Dict, Any, Optional
import re
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class GmailParser:
    """
    Parser que estructura contenido de emails.
    """
    
    @staticmethod
    def parse_email_content(email_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parsea contenido de email para ingestion.
        
        Args:
            email_data: Datos normalizados del email
        
        Returns:
            Dict con content estructurado y metadata
        """
        subject = email_data.get('subject', '')
        from_email = email_data.get('from', '')
        to_emails = email_data.get('to', '')
        cc_emails = email_data.get('cc', '')
        bcc_emails = email_data.get('bcc', '')  # ⚡ Añadir BCC
        reply_to = email_data.get('reply_to', '')  # ⚡ Añadir Reply-To
        body_text = email_data.get('body_text', '')
        body_html = email_data.get('body_html', '')
        snippet = email_data.get('snippet', '')
        date_iso = email_data.get('date_iso', '')
        
        # Construir contenido estructurado (más rico)
        content_parts = []
        
        # Header del email (estructurado)
        content_parts.append(f"Subject: {subject}")
        content_parts.append(f"From: {from_email}")
        if to_emails:
            content_parts.append(f"To: {to_emails}")
        if cc_emails:
            content_parts.append(f"Cc: {cc_emails}")
        if bcc_emails:
            content_parts.append(f"Bcc: {bcc_emails}")
        if reply_to:
            content_parts.append(f"Reply-To: {reply_to}")
        if date_iso:
            content_parts.append(f"Date: {date_iso}")
        content_parts.append("")
        
        # ⚡ Body: Usar TODO el contenido disponible
        # Si hay texto plano, usarlo (es más limpio)
        # Si también hay HTML, añadirlo después (puede tener información adicional)
        # Si solo hay HTML, extraer todo el texto del HTML
        if body_text:
            # Usar texto plano como contenido principal
            content_parts.append(body_text)
            # Si también hay HTML, añadirlo al final (puede tener información adicional)
            if body_html and body_html != body_text:
                # Extraer texto del HTML de forma más completa
                try:
                    from bs4 import BeautifulSoup
                    soup = BeautifulSoup(body_html, 'html.parser')
                    # Extraer todo el texto, preservando estructura
                    html_text = soup.get_text(separator='\n', strip=True)
                    # Solo añadir si es diferente al body_text (para evitar duplicados)
                    if html_text and html_text.strip() != body_text.strip():
                        content_parts.append("\n--- Contenido HTML adicional ---\n")
                        content_parts.append(html_text)
                except ImportError:
                    # Fallback sin BeautifulSoup: extraer texto básico
                    import re
                    html_text = re.sub(r'<[^>]+>', '\n', body_html)
                    html_text = re.sub(r'\n{3,}', '\n\n', html_text)  # Limpiar múltiples saltos de línea
                    html_text = html_text.strip()
                    if html_text and html_text != body_text.strip():
                        content_parts.append("\n--- Contenido HTML adicional ---\n")
                        content_parts.append(html_text)
        elif body_html:
            # Solo hay HTML - extraer TODO el texto del HTML
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(body_html, 'html.parser')
                # Extraer todo el texto preservando estructura (párrafos, listas, etc.)
                html_text = soup.get_text(separator='\n', strip=True)
                # Limpiar múltiples saltos de línea consecutivos
                html_text = re.sub(r'\n{3,}', '\n\n', html_text)
                content_parts.append(html_text.strip())
            except ImportError:
                # Fallback sin BeautifulSoup
                html_text = re.sub(r'<[^>]+>', '\n', body_html)
                html_text = re.sub(r'\n{3,}', '\n\n', html_text)
                html_text = re.sub(r'[ \t]+', ' ', html_text)  # Limpiar espacios múltiples
                content_parts.append(html_text.strip())
        elif snippet:
            # Último recurso: usar snippet (pero esto es solo un resumen)
            content_parts.append(snippet)
            logger.warning(f"[GMAIL PARSER] Email sin body_text ni body_html, usando solo snippet (puede estar incompleto)")
        
        content = '\n'.join(content_parts)
        
        return {
            'content': content,
            'parsed_structure': {
                'type': 'email',
                'subject': subject,
                'from': from_email,
                'to': to_emails.split(',') if to_emails else [],
                'cc': cc_emails.split(',') if cc_emails else [],
                'bcc': bcc_emails.split(',') if bcc_emails else [],  # ⚡ Añadir BCC
                'reply_to': reply_to,  # ⚡ Añadir Reply-To
                'date': date_iso,
                'body_text': body_text,
                'body_html': body_html,
                'snippet': snippet
            },
            'metadata': {
                'email_type': 'email',
                'has_attachments': len(email_data.get('attachments', [])) > 0,
                'attachments_count': len(email_data.get('attachments', []))
            }
        }
