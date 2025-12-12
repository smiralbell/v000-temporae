# 🛑 Cancelación de Sincronizaciones

Este documento explica cómo funciona la **cancelación de sincronizaciones** en el microservicio de conectores.

---

## 🧩 Idea General

Cuando un usuario hace clic en **"Cancelar"** durante una sincronización:

1. **Frontend** → Envía `POST /api/connectors/{id}/cancel` inmediatamente
2. **Backend** → Marca el progreso como `cancelled` en el `ProgressTracker`
3. **Procesos en background** → Verifican periódicamente si están cancelados y se detienen
4. **SSE Stream** → Envía el estado `cancelled` al frontend
5. **Frontend** → Muestra "Cancelado" y detiene el stream

---

## 🏗️ Arquitectura

### 1. ProgressTracker (`backend/src/services/progress_tracker.py`)

El `ProgressTracker` mantiene un flag `cancelled` en cada `ProgressState`:

```python
class ProgressState:
    def __init__(self, ...):
        # ...
        self.cancelled = False  # Flag de cancelación
        self.status = "running"  # running, completed, failed, cancelled
```

**Método `cancel_progress()`**:
- Marca `state.cancelled = True`
- Cambia `state.status = "cancelled"`
- Añade log: "🛑 Sincronización cancelada por el usuario"
- Guarda el estado actualizado

**Método `to_dict()`**:
- **✅ Incluye `"cancelled": self.cancelled`** para que el SSE lo envíe

---

### 2. Endpoint de Cancelación (`backend/src/api/routers/connectors_v2.py`)

```python
@router.post("/{connector_id}/cancel")
async def cancel_sync(...):
    # 1. Verificar permisos
    # 2. Llamar a tracker.cancel_progress()
    # 3. Actualizar conector.sync_status = 'idle'
    # 4. Retornar respuesta inmediata
```

**Respuesta inmediata**: El endpoint responde **inmediatamente** (no espera a que el proceso termine).

---

### 3. Verificaciones en Conectores

Todos los conectores verifican la cancelación en **2 momentos críticos**:

#### A) Antes de procesar cada documento (en loops paralelos)

```python
async def process_single_file(...):
    async with semaphore:
        # ✅ VERIFICAR CANCELACIÓN ANTES DE PROCESAR
        current_progress = await tracker.get_progress(tenant_id, connector_id)
        if current_progress and current_progress.cancelled:
            logger.info("Sincronización cancelada, deteniendo procesamiento")
            return {'created': 0, 'updated': 0, 'skipped': 0, 'error': 'cancelled'}
        
        # ... procesar documento ...
```

**Conectores con esta verificación**:
- ✅ `google_drive_connector.py` (v1)
- ✅ `google_drive_connector_v2.py` (v2)
- ✅ `google_gmail_connector.py`
- ✅ `google_calendar_connector.py`
- ✅ `notion_connector.py` (en loop secuencial)

#### B) Después de `asyncio.gather()` (procesamiento paralelo)

```python
results = await asyncio.gather(*tasks, return_exceptions=True)

# ✅ VERIFICAR CANCELACIÓN DESPUÉS DEL GATHER
current_progress = await tracker.get_progress(tenant_id, connector_id)
if current_progress and current_progress.cancelled:
    logger.info("Sincronización cancelada por el usuario")
    await tracker.append_log(..., "🛑 Sincronización cancelada por el usuario", level="warning")
    await tracker.finish_progress(..., status="cancelled")
    connector.sync_status = 'idle'
    await db.commit()
    return {'status': 'cancelled', ...}
```

**Conectores con esta verificación**:
- ✅ `google_drive_connector_v2.py`
- ✅ `google_gmail_connector.py`
- ✅ `google_calendar_connector.py`

---

### 4. SSE Stream (`backend/src/api/routers/sync_progress.py`)

El stream SSE verifica el estado cada 500ms y envía eventos:

```python
async def event_generator():
    while retry_count < max_retries:
        state = await tracker.get_progress(tenant_id, connection_id)
        if state:
            data = state.to_dict()  # ✅ Incluye "cancelled": True/False
            yield f"data: {json.dumps(data)}\n\n"
            
            # Si cancelado, enviar evento final y terminar
            if state.status in ["completed", "failed", "cancelled"]:
                yield f"event: end\ndata: {json.dumps({'status': state.status})}\n\n"
                break
```

**El frontend recibe**:
```json
{
  "status": "cancelled",
  "cancelled": true,
  "current_message": "Sincronización cancelada por el usuario",
  "logs": [
    {
      "message": "🛑 Sincronización cancelada por el usuario",
      "level": "warning"
    }
  ]
}
```

---

### 5. Frontend (`frontend/src/components/SyncProgressBar.jsx`)

**Botón de Cancelar**:
- ✅ Se deshabilita inmediatamente al hacer clic (`isCancelling = true`)
- ✅ Muestra "Cancelando..." con spinner
- ✅ Previene múltiples clics
- ✅ Llama a `POST /api/connectors/{id}/cancel`

**Manejo del evento SSE**:
```javascript
eventSource.onmessage = (event) => {
  const data = JSON.parse(event.data)
  
  if (data.status === 'cancelled') {
    setStatus('cancelled')
    setSyncMessage('🛑 Cancelado')
    addLog('🛑 Sincronización cancelada por el usuario', 'warning')
    eventSource.close()
    setIsActive(false)
    if (onCancel) {
      onCancel()
    }
  }
}
```

---

## 🔄 Flujo Completo

```
Usuario hace clic en "Cancelar"
    ↓
Frontend: setIsCancelling(true) + POST /cancel
    ↓
Backend: tracker.cancel_progress() → state.cancelled = True
    ↓
Backend: Respuesta inmediata (200 OK)
    ↓
Frontend: Botón muestra "Cancelando..." (deshabilitado)
    ↓
[Proceso en background sigue corriendo]
    ↓
Loop de procesamiento verifica: if current_progress.cancelled → break
    ↓
Conector detecta cancelación → tracker.finish_progress(status="cancelled")
    ↓
SSE Stream envía: {"status": "cancelled", "cancelled": true}
    ↓
Frontend recibe evento → setStatus('cancelled') → Cierra stream
    ↓
Frontend muestra: "🛑 Cancelado" en logs
```

---

## ⚠️ Notas Importantes

### Tiempo de Cancelación

- **Inmediato**: El botón se deshabilita y el backend marca como cancelado
- **Procesamiento**: Puede tardar unos segundos en detenerse porque:
  - Las tareas en paralelo (`asyncio.gather`) ya están ejecutándose
  - Cada tarea verifica la cancelación **antes** de procesar el siguiente documento
  - Si una tarea está procesando un documento grande, terminará ese documento antes de verificar

### Verificaciones Periódicas

Los conectores verifican la cancelación:
- **Antes de cada documento** en loops paralelos
- **Después de `asyncio.gather()`** para detener el procesamiento completo
- **En loops secuenciales** (Notion) en cada iteración

### Logs

Cuando se cancela, verás en los logs:
```
🛑 Solicitando cancelación...
🛑 Sincronización cancelada por el usuario
```

---

## 🧾 Resumen de Cambios

### Backend

1. **ProgressTracker.to_dict()** → Incluye `"cancelled": True/False`
2. **Todos los conectores** → Verifican cancelación antes/durante procesamiento
3. **Endpoint `/cancel`** → Responde inmediatamente y marca como cancelado
4. **SSE Stream** → Envía estado `cancelled` al frontend

### Frontend

1. **Botón Cancelar** → Feedback inmediato (deshabilitado + "Cancelando...")
2. **Prevención de múltiples clics** → Estado `isCancelling`
3. **Manejo de evento SSE** → Detecta `status === 'cancelled'` y actualiza UI

---

## ✅ Resultado

- ✅ El usuario ve feedback **inmediato** al hacer clic
- ✅ El proceso se detiene **gradualmente** (no mata procesos, los deja terminar)
- ✅ Los logs muestran claramente que fue cancelado
- ✅ El frontend muestra el estado correcto
- ✅ No se pueden hacer múltiples clics en "Cancelar"

---

**Última actualización**: 2025-01-XX
