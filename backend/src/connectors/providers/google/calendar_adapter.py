"""
FASE 2: Adaptador para Google Calendar API.

Convierte respuestas crudas de Google Calendar API a un modelo universal
consistente con document_metadata schema.
"""
from typing import Dict, Any, List, Optional
from datetime import datetime
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class GoogleCalendarAdapter:
    """
    Adaptador que normaliza respuestas de Google Calendar API.
    """
    
    def __init__(self, access_token: str):
        self.access_token = access_token
        self.api_base = 'https://www.googleapis.com/calendar/v3'
        self.headers = {
            'Authorization': f'Bearer {access_token}',
            'Accept': 'application/json'
        }
    
    def normalize_event(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Normaliza un evento de Google Calendar a modelo universal.
        
        Args:
            event_data: JSON crudo de Google Calendar API
        
        Returns:
            Dict normalizado con estructura consistente
        """
        event_id = event_data.get('id', '')
        summary = event_data.get('summary', 'Untitled Event')
        
        # Extraer fechas
        start = event_data.get('start', {})
        end = event_data.get('end', {})
        start_datetime = start.get('dateTime') or start.get('date', '')
        end_datetime = end.get('dateTime') or end.get('date', '')
        
        # Extraer descripción
        description = event_data.get('description', '')
        location = event_data.get('location', '')
        
        # Extraer organizador y attendees
        organizer = event_data.get('organizer', {})
        attendees = event_data.get('attendees', [])
        
        # Normalizar a modelo universal
        normalized = {
            # Identidad
            'event_id': event_id,
            'external_id': event_id,
            'title': summary,
            'mime_type': 'text/calendar',
            'file_type': 'event',
            'connector_type': 'google_calendar',
            'source': 'google_calendar',
            
            # Contenido
            'summary': summary,
            'description': description,
            'location': location,
            'content': self._build_event_content(summary, description, location, start_datetime, end_datetime),
            
            # Fechas
            'start_datetime': start_datetime,
            'end_datetime': end_datetime,
            'start_datetime_iso': self._parse_datetime(start_datetime),
            'end_datetime_iso': self._parse_datetime(end_datetime),
            'all_day': 'date' in start,  # Si tiene 'date' en lugar de 'dateTime', es all-day
            
            # Organizador
            'organizer': self._normalize_organizer(organizer),
            
            # Attendees
            'attendees': self._normalize_attendees(attendees),
            'attendees_count': len(attendees),
            
            # Estado
            'status': event_data.get('status', 'confirmed'),
            'visibility': event_data.get('visibility', 'default'),
            
            # Recurrencia
            'recurrence': event_data.get('recurrence', []),
            'recurring_event_id': event_data.get('recurringEventId'),
            
            # Calendar
            'calendar_id': event_data.get('organizer', {}).get('email', ''),
            
            # Metadata cruda
            'raw_metadata': event_data
        }
        
        return normalized
    
    def normalize_event_list(self, events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Normaliza una lista de eventos.
        
        Args:
            events: Lista de eventos crudos de Google Calendar API
        
        Returns:
            Lista de eventos normalizados
        """
        return [self.normalize_event(event) for event in events]
    
    def _build_event_content(
        self,
        summary: str,
        description: str,
        location: str,
        start: str,
        end: str
    ) -> str:
        """Construye contenido estructurado del evento."""
        parts = []
        parts.append(f"Event: {summary}")
        if start:
            parts.append(f"Start: {start}")
        if end:
            parts.append(f"End: {end}")
        if location:
            parts.append(f"Location: {location}")
        if description:
            parts.append("")
            parts.append(description)
        return '\n'.join(parts)
    
    def _parse_datetime(self, datetime_str: Optional[str]) -> Optional[str]:
        """Convierte datetime a ISO8601."""
        if not datetime_str:
            return None
        try:
            # Google Calendar usa formato ISO8601 o date
            if 'T' in datetime_str:
                dt = datetime.fromisoformat(datetime_str.replace('Z', '+00:00'))
                return dt.isoformat()
            else:
                # Date only (all-day event)
                return datetime_str
        except Exception as e:
            logger.warning(f"Error parsing datetime {datetime_str}: {e}")
            return datetime_str
    
    def _normalize_organizer(self, organizer: Dict[str, Any]) -> Dict[str, Any]:
        """Normaliza información del organizador."""
        if not organizer:
            return {}
        return {
            'email': organizer.get('email', ''),
            'name': organizer.get('displayName', ''),
            'self': organizer.get('self', False)
        }
    
    def _normalize_attendees(self, attendees: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Normaliza lista de attendees."""
        normalized = []
        for attendee in attendees:
            normalized.append({
                'email': attendee.get('email', ''),
                'name': attendee.get('displayName', ''),
                'response_status': attendee.get('responseStatus', 'needsAction'),
                'organizer': attendee.get('organizer', False),
                'self': attendee.get('self', False)
            })
        return normalized
    
    async def list_events(
        self,
        calendar_id: str = 'primary',
        time_min: Optional[str] = None,
        time_max: Optional[str] = None,
        max_results: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Lista eventos de Google Calendar.
        
        Args:
            calendar_id: ID del calendario (default: 'primary')
            time_min: Fecha mínima (ISO8601)
            time_max: Fecha máxima (ISO8601)
            max_results: Máximo de resultados
        
        Returns:
            Lista de eventos normalizados
        """
        import httpx
        
        events = []
        page_token = None
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            while True:
                params = {
                    'maxResults': min(max_results, 2500)
                }
                
                if time_min:
                    params['timeMin'] = time_min
                if time_max:
                    params['timeMax'] = time_max
                if page_token:
                    params['pageToken'] = page_token
                
                try:
                    response = await client.get(
                        f'{self.api_base}/calendars/{calendar_id}/events',
                        headers=self.headers,
                        params=params
                    )
                    response.raise_for_status()
                    data = response.json()
                    
                    event_list = data.get('items', [])
                    normalized_events = self.normalize_event_list(event_list)
                    events.extend(normalized_events)
                    
                    page_token = data.get('nextPageToken')
                    if not page_token or len(events) >= max_results:
                        break
                    
                except Exception as e:
                    logger.error(f"Error listing Google Calendar events: {e}", exc_info=True)
                    break
        
        return events[:max_results]
    
    async def get_event(self, calendar_id: str, event_id: str) -> Dict[str, Any]:
        """
        Obtiene evento completo de Google Calendar.
        
        Args:
            calendar_id: ID del calendario
            event_id: ID del evento
        
        Returns:
            Evento normalizado
        """
        import httpx
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.get(
                    f'{self.api_base}/calendars/{calendar_id}/events/{event_id}',
                    headers=self.headers
                )
                response.raise_for_status()
                event_data = response.json()
                return self.normalize_event(event_data)
            except Exception as e:
                logger.error(f"Error getting Google Calendar event {event_id}: {e}", exc_info=True)
                raise
