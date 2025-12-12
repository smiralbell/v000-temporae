"""
FASE 2: Parser para eventos de Google Calendar.

Extrae y estructura contenido de eventos para ingestion.
"""
from typing import Dict, Any
from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


class GoogleCalendarParser:
    """
    Parser que estructura contenido de eventos.
    """
    
    @staticmethod
    def parse_event_content(event_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parsea contenido de evento para ingestion.
        
        Args:
            event_data: Datos normalizados del evento
        
        Returns:
            Dict con content estructurado y metadata
        """
        summary = event_data.get('summary', '')
        description = event_data.get('description', '')
        location = event_data.get('location', '')
        start = event_data.get('start_datetime', '')
        end = event_data.get('end_datetime', '')
        organizer = event_data.get('organizer', {})
        attendees = event_data.get('attendees', [])
        
        # Construir contenido estructurado (más rico)
        content_parts = []
        
        # Header del evento (estructurado)
        content_parts.append(f"Event: {summary}")
        if start:
            content_parts.append(f"Start: {start}")
        if end:
            content_parts.append(f"End: {end}")
        if location:
            content_parts.append(f"Location: {location}")
        if organizer.get('email'):
            content_parts.append(f"Organizer: {organizer.get('name', organizer.get('email', ''))} ({organizer.get('email', '')})")
        if attendees:
            attendee_list = []
            for a in attendees:
                name = a.get('name', '')
                email = a.get('email', '')
                status = a.get('response_status', '')
                if name and email:
                    attendee_list.append(f"{name} ({email}) - {status}")
                elif email:
                    attendee_list.append(f"{email} - {status}")
            if attendee_list:
                content_parts.append(f"Attendees: {', '.join(attendee_list)}")
        content_parts.append("")
        
        # Descripción
        if description:
            content_parts.append(description)
        
        content = '\n'.join(content_parts)
        
        return {
            'content': content,
            'parsed_structure': {
                'type': 'event',
                'summary': summary,
                'description': description,
                'location': location,
                'start': start,
                'end': end,
                'organizer': organizer,
                'attendees': attendees
            },
            'metadata': {
                'event_type': 'event',
                'attendees_count': len(attendees),
                'all_day': event_data.get('all_day', False)
            }
        }
