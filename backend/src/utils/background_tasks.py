"""Background task utilities with robust error handling."""
import asyncio
import logging
from typing import Callable, Coroutine, Any
from functools import wraps

from backend.src.utils.logging import get_logger

logger = get_logger(__name__)


def safe_background_task(
    func: Callable[..., Coroutine[Any, Any, Any]]
) -> Callable[..., None]:
    """
    Decorator para ejecutar funciones async en background con manejo robusto de errores.
    
    Captura y loguea todos los errores para evitar que fallen silenciosamente.
    
    Usage:
        @safe_background_task
        async def my_background_task(...):
            ...
        
        # En el endpoint:
        my_background_task(...)  # Se ejecuta en background automáticamente
    """
    @wraps(func)
    def wrapper(*args, **kwargs):
        """Wrapper que crea el task y maneja errores."""
        task = asyncio.create_task(_safe_execute(func, *args, **kwargs))
        logger.debug(f"Background task created: {func.__name__}, task={task}")
        return task
    
    return wrapper


async def _safe_execute(
    func: Callable[..., Coroutine[Any, Any, Any]],
    *args,
    **kwargs
):
    """
    Ejecutar función async de forma segura, capturando todos los errores.
    
    Args:
        func: Función async a ejecutar
        *args: Argumentos posicionales
        **kwargs: Argumentos nombrados
    """
    try:
        result = await func(*args, **kwargs)
        logger.debug(f"Background task {func.__name__} completed successfully")
        return result
    except asyncio.CancelledError:
        logger.warning(f"Background task {func.__name__} was cancelled")
        raise
    except Exception as e:
        logger.error(
            f"CRITICAL ERROR in background task {func.__name__}: {e}",
            exc_info=True,
            extra={
                "function": func.__name__,
                "args_count": len(args),
                "kwargs_keys": list(kwargs.keys())
            }
        )
        # NO re-lanzar la excepción - ya fue logueada
        # Esto previene que el error se propague y rompa el event loop


async def run_background_task(
    coro: Coroutine[Any, Any, Any],
    task_name: str = "background_task"
) -> asyncio.Task:
    """
    Ejecutar coroutine en background con manejo de errores.
    
    Args:
        coro: Coroutine a ejecutar
        task_name: Nombre descriptivo para logging
    
    Returns:
        Task creado
    """
    async def safe_wrapper():
        try:
            logger.info(f"[BACKGROUND TASK] Starting: {task_name}")
            result = await coro
            logger.info(f"[BACKGROUND TASK] Completed successfully: {task_name}")
            return result
        except asyncio.CancelledError:
            logger.warning(f"[BACKGROUND TASK] Cancelled: {task_name}")
            raise
        except Exception as e:
            logger.error(
                f"[BACKGROUND TASK] CRITICAL ERROR in {task_name}: {e}",
                exc_info=True,
                extra={"task_name": task_name, "error_type": type(e).__name__}
            )
            # NO re-lanzar - ya fue logueado
    
    task = asyncio.create_task(safe_wrapper())
    logger.info(f"[BACKGROUND TASK] Task created: {task_name}, task_id={id(task)}")
    return task

