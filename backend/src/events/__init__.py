"""Events module - Sistema de eventos para procesamiento asíncrono."""
from backend.src.events.event_emitter import EventEmitter, event_emitter

__all__ = ["EventEmitter", "event_emitter"]

