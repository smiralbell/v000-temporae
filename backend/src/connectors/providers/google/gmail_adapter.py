"""
FASE 2: Adaptador para Gmail API.

Convierte respuestas crudas de Gmail API a un modelo universal
consistente con document_metadata schema.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime
import base64
import email
from email.header import decode_header
import httpx  # ⚡ Import necesario para type hints y uso en métodos
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class GmailAdapter:
    """
    Adaptador que normaliza respuestas de Gmail API.
    """
    
    def __init__(self, access_token: str):
        self.access_token = access_token
        self.api_base = 'https://www.googleapis.com/gmail/v1'
        self.headers = {
            'Authorization': f'Bearer {access_token}',
            'Accept': 'application/json'
        }
    
    def normalize_message(self, message_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Normaliza un mensaje de Gmail a modelo universal.
        
        Args:
            message_data: JSON crudo de Gmail API
        
        Returns:
            Dict normalizado con estructura consistente
        """
        message_id = message_data.get('id', '')
        
        # Extraer headers
        headers = message_data.get('payload', {}).get('headers', [])
        headers_dict = {h['name'].lower(): h['value'] for h in headers}
        
        # Extraer todos los headers importantes
        subject = self._decode_header(headers_dict.get('subject', ''))
        from_email = headers_dict.get('from', '')
        to_emails = headers_dict.get('to', '')
        cc_emails = headers_dict.get('cc', '')
        bcc_emails = headers_dict.get('bcc', '')  # ⚡ Añadir BCC
        reply_to = headers_dict.get('reply-to', '')  # ⚡ Añadir Reply-To
        date_str = headers_dict.get('date', '')
        in_reply_to = headers_dict.get('in-reply-to', '')  # ⚡ Para threads
        references = headers_dict.get('references', '')  # ⚡ Para threads
        
        # Extraer body
        body_html, body_text = self._extract_body(message_data.get('payload', {}))
        
        # Normalizar a modelo universal
        normalized = {
            # Identidad
            'message_id': message_id,
            'external_id': message_id,
            'thread_id': message_data.get('threadId', ''),
            'title': subject or '(Sin asunto)',
            'mime_type': 'message/rfc822',
            'file_type': 'email',
            'connector_type': 'gmail',
            'source': 'gmail',
            
            # Contenido
            'subject': subject,
            'from': from_email,
            'to': to_emails,
            'cc': cc_emails,
            'bcc': bcc_emails,  # ⚡ Añadir BCC
            'reply_to': reply_to,  # ⚡ Añadir Reply-To
            'in_reply_to': in_reply_to,  # ⚡ Para threads
            'references': references,  # ⚡ Para threads
            'body_html': body_html,
            'body_text': body_text,
            'content': body_text or body_html,  # Usar texto plano como contenido principal
            
            # Timestamps
            'date': date_str,
            'date_iso': self._parse_email_date(date_str),
            'internal_date': message_data.get('internalDate', ''),
            
            # Labels
            'labels': message_data.get('labelIds', []),
            'snippet': message_data.get('snippet', ''),
            
            # Attachments (se procesarán en Fase 3)
            'attachments': self._extract_attachments(message_data.get('payload', {})),
            
            # Metadata cruda
            'raw_metadata': message_data
        }
        
        return normalized
    
    def normalize_message_list(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Normaliza una lista de mensajes.
        
        Args:
            messages: Lista de mensajes crudos de Gmail API
        
        Returns:
            Lista de mensajes normalizados
        """
        return [self.normalize_message(msg) for msg in messages]
    
    def _decode_header(self, header_value: str) -> str:
        """Decodifica header de email (puede estar en base64 o encoded)."""
        if not header_value:
            return ''
        try:
            decoded_parts = decode_header(header_value)
            decoded_string = ''
            for part, encoding in decoded_parts:
                if isinstance(part, bytes):
                    decoded_string += part.decode(encoding or 'utf-8', errors='ignore')
                else:
                    decoded_string += part
            return decoded_string
        except Exception as e:
            logger.warning(f"Error decoding header: {e}")
            return header_value
    
    def _extract_body(self, payload: Dict[str, Any]) -> tuple[str, str]:
        """
        Extrae body HTML y texto del payload de forma RECURSIVA.
        
        Maneja estructuras multipart anidadas y asegura que se extraiga TODO el contenido.
        
        Returns:
            Tuple (body_html, body_text) - contenido completo concatenado
        """
        body_html_parts: List[str] = []
        body_text_parts: List[str] = []
        
        def extract_from_part(part: Dict[str, Any], depth: int = 0):
            """Función recursiva para extraer contenido de partes anidadas."""
            if depth > 10:  # Protección contra loops infinitos
                logger.warning(f"[GMAIL] Profundidad máxima alcanzada al extraer body (depth={depth})")
                return
            
            mime_type = part.get('mimeType', '')
            
            # Si es multipart, procesar recursivamente las partes
            if mime_type.startswith('multipart/'):
                nested_parts = part.get('parts', [])
                if nested_parts:
                    for nested_part in nested_parts:
                        extract_from_part(nested_part, depth + 1)
                return
            
            # Si tiene partes anidadas, procesarlas primero
            nested_parts = part.get('parts', [])
            if nested_parts:
                for nested_part in nested_parts:
                    extract_from_part(nested_part, depth + 1)
            
            # Extraer contenido de esta parte
            body_data = part.get('body', {})
            data = body_data.get('data', '')
            size = body_data.get('size', 0)
            attachment_id = body_data.get('attachmentId', '')
            
            # ⚡ Si hay data, decodificarla directamente
            if data:
                try:
                    decoded = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                    if mime_type == 'text/html':
                        body_html_parts.append(decoded)
                    elif mime_type == 'text/plain':
                        body_text_parts.append(decoded)
                except Exception as e:
                    logger.warning(f"[GMAIL] Error decoding body part (mime={mime_type}): {e}")
            # ⚡ Si no hay data pero hay attachmentId y es texto, descargarlo
            # (Gmail API puede devolver bodies grandes como attachments)
            elif attachment_id and mime_type in ['text/html', 'text/plain']:
                # Nota: Esto requeriría el message_id, pero no lo tenemos aquí
                # Por ahora, loguear que hay contenido que necesita descarga
                logger.debug(
                    f"[GMAIL] Body part {mime_type} tiene attachmentId (size={size}), "
                    f"necesita descarga separada - esto se manejará en el conector"
                )
                # Guardar información para descarga posterior si es necesario
                # Por ahora, continuar - el contenido principal debería estar en data
        
        # Procesar payload principal
        parts = payload.get('parts', [])
        if parts:
            # Tiene partes - procesar recursivamente
            for part in parts:
                extract_from_part(part)
        else:
            # Body directo (sin partes)
            body_data = payload.get('body', {})
            data = body_data.get('data', '')
            mime_type = payload.get('mimeType', '')
            
            if data:
                try:
                    decoded = base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
                    if mime_type == 'text/html':
                        body_html_parts.append(decoded)
                    elif mime_type == 'text/plain':
                        body_text_parts.append(decoded)
                except Exception as e:
                    logger.warning(f"[GMAIL] Error decoding direct body: {e}")
        
        # Concatenar todas las partes encontradas
        body_html = '\n\n'.join(body_html_parts) if body_html_parts else ''
        body_text = '\n\n'.join(body_text_parts) if body_text_parts else ''
        
        # Log para debugging
        if body_html_parts or body_text_parts:
            logger.debug(
                f"[GMAIL] Body extraído: {len(body_html)} chars HTML, {len(body_text)} chars texto "
                f"({len(body_html_parts)} partes HTML, {len(body_text_parts)} partes texto)"
            )
        
        return body_html, body_text
    
    def _extract_attachments(self, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Extrae información de attachments."""
        attachments = []
        parts = payload.get('parts', [])
        
        def extract_from_part(part: Dict[str, Any]):
            """Recursivamente extraer attachments de partes anidadas."""
            filename = part.get('filename', '')
            if filename and part.get('body', {}).get('attachmentId'):
                attachments.append({
                    'filename': filename,
                    'mime_type': part.get('mimeType', ''),
                    'size': part.get('body', {}).get('size', 0),
                    'attachment_id': part.get('body', {}).get('attachmentId', '')
                })
            
            # Buscar en partes anidadas (para multipart)
            nested_parts = part.get('parts', [])
            for nested_part in nested_parts:
                extract_from_part(nested_part)
        
        for part in parts:
            extract_from_part(part)
        
        return attachments
    
    async def download_attachment(
        self,
        message_id: str,
        attachment_id: str
    ) -> bytes:
        """
        Descarga un adjunto de Gmail.
        
        Args:
            message_id: ID del mensaje
            attachment_id: ID del adjunto
            
        Returns:
            Contenido del adjunto como bytes
        """
        import httpx
        
        async with httpx.AsyncClient(timeout=120.0) as client:
            try:
                response = await client.get(
                    f'{self.api_base}/users/me/messages/{message_id}/attachments/{attachment_id}',
                    headers=self.headers
                )
                response.raise_for_status()
                data = response.json()
                
                # El contenido viene en base64
                attachment_data = data.get('data', '')
                if attachment_data:
                    return base64.urlsafe_b64decode(attachment_data)
                else:
                    raise ValueError(f"No data in attachment {attachment_id}")
            except Exception as e:
                logger.error(f"Error downloading attachment {attachment_id} from message {message_id}: {e}", exc_info=True)
                raise
    
    def _parse_email_date(self, date_str: Optional[str]) -> Optional[str]:
        """Convierte fecha de email a ISO8601."""
        if not date_str:
            return None
        try:
            # Parsear fecha de email (RFC 2822)
            parsed_date = email.utils.parsedate_to_datetime(date_str)
            return parsed_date.isoformat()
        except Exception as e:
            logger.warning(f"Error parsing email date {date_str}: {e}")
            return date_str
    
    async def list_messages(
        self,
        query: Optional[str] = None,
        max_results: int = 100,
        label_ids: Optional[List[str]] = None,
        exclude_spam_trash: bool = True,
    ) -> List[str]:
        """
        Lista IDs de mensajes de Gmail.
        
        Args:
            query: Query de búsqueda (ej: "from:example@gmail.com")
            max_results: Máximo de resultados
        
        Returns:
            Lista de message IDs
        """
        import httpx
        
        message_ids = []
        page_token = None
        
        # Sanitizar max_results (Gmail limita a 500 por request; aquí además
        # lo usamos como límite global de la función).
        if max_results <= 0:
            max_results = 1
        if max_results > 5000:
            max_results = 5000

        # Construir query aplicando exclusión de SPAM/TRASH si corresponde
        effective_query = query or ""
        spam_filter = "-in:spam -in:trash"
        if exclude_spam_trash:
            if effective_query.strip():
                effective_query = f"{effective_query} {spam_filter}"
            else:
                effective_query = spam_filter

        async with httpx.AsyncClient(timeout=60.0) as client:
            while True:
                params = {
                    'maxResults': min(max_results, 500)
                }
                
                if effective_query.strip():
                    params['q'] = effective_query
                if label_ids:
                    # httpx convertirá la lista en parámetros repetidos labelIds=...
                    params['labelIds'] = label_ids
                if page_token:
                    params['pageToken'] = page_token
                
                try:
                    response = await client.get(
                        f'{self.api_base}/users/me/messages',
                        headers=self.headers,
                        params=params
                    )
                    response.raise_for_status()
                    data = response.json()
                    
                    messages = data.get('messages', [])
                    message_ids.extend([msg['id'] for msg in messages])
                    
                    page_token = data.get('nextPageToken')
                    if not page_token or len(message_ids) >= max_results:
                        break
                    
                except Exception as e:
                    logger.error(f"Error listing Gmail messages: {e}", exc_info=True)
                    break
        
        return message_ids[:max_results]
    
    async def get_message(self, message_id: str) -> Dict[str, Any]:
        """
        Obtiene mensaje completo de Gmail.
        
        ⚡ Asegura que se obtenga TODO el contenido, incluso si el body es muy grande
        y necesita descargarse por separado.
        
        Args:
            message_id: ID del mensaje
        
        Returns:
            Mensaje normalizado con TODO el contenido extraído
        """
        import httpx
        
        async with httpx.AsyncClient(timeout=120.0) as client:  # ⚡ Timeout mayor para bodies grandes
            try:
                # ⚡ Obtener mensaje con format='full' para obtener todo el contenido
                response = await client.get(
                    f'{self.api_base}/users/me/messages/{message_id}',
                    headers=self.headers,
                    params={'format': 'full'}  # ⚡ 'full' obtiene todo el contenido, no solo metadata
                )
                response.raise_for_status()
                message_data = response.json()
                
                # ⚡ Verificar si hay partes del body que necesitan descarga separada
                # (Gmail API puede devolver bodies grandes como attachments)
                payload = message_data.get('payload', {})
                await self._download_large_body_parts(client, message_id, payload)
                
                return self.normalize_message(message_data)
            except Exception as e:
                logger.error(f"Error getting Gmail message {message_id}: {e}", exc_info=True)
                raise
    
    async def _download_large_body_parts(
        self,
        client: httpx.AsyncClient,
        message_id: str,
        payload: Dict[str, Any]
    ) -> None:
        """
        Descarga partes del body que son muy grandes y están como attachments.
        
        Gmail API puede devolver bodies grandes con attachmentId en lugar de data.
        Este método descarga esas partes y las reemplaza en el payload.
        """
        async def find_and_download_parts(part: Dict[str, Any], depth: int = 0):
            """Función recursiva async para encontrar y descargar partes grandes."""
            if depth > 10:
                return
            
            body_data = part.get('body', {})
            data = body_data.get('data', '')
            attachment_id = body_data.get('attachmentId', '')
            mime_type = part.get('mimeType', '')
            
            # Si no hay data pero hay attachmentId y es texto/html, descargarlo
            if not data and attachment_id and mime_type in ['text/html', 'text/plain']:
                try:
                    # Descargar el attachment de forma async
                    att_response = await client.get(
                        f'{self.api_base}/users/me/messages/{message_id}/attachments/{attachment_id}',
                        headers=self.headers
                    )
                    att_response.raise_for_status()
                    att_data = att_response.json()
                    
                    # Decodificar y reemplazar en el payload
                    if att_data.get('data'):
                        decoded = base64.urlsafe_b64decode(att_data['data']).decode('utf-8', errors='ignore')
                        # Reemplazar en el payload para que _extract_body lo encuentre
                        part['body']['data'] = base64.urlsafe_b64encode(decoded.encode('utf-8')).decode('utf-8')
                        logger.info(f"[GMAIL] ✅ Descargado body grande ({mime_type}, {len(decoded)} chars) para mensaje {message_id}")
                except Exception as e:
                    logger.warning(f"[GMAIL] Error descargando body grande ({mime_type}): {e}")
            
            # Procesar partes anidadas recursivamente
            nested_parts = part.get('parts', [])
            if nested_parts:
                for nested_part in nested_parts:
                    await find_and_download_parts(nested_part, depth + 1)
        
        # Procesar payload principal
        parts = payload.get('parts', [])
        if parts:
            for part in parts:
                await find_and_download_parts(part)
        else:
            # Body directo
            await find_and_download_parts(payload)
