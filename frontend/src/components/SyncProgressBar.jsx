import React, { useState, useEffect, useRef } from 'react'
import axios from 'axios'

/**
 * Componente de barra de progreso avanzada para sincronizaciones.
 * 
 * Características:
 * - Progreso en tiempo real con Server-Sent Events
 * - Barra de progreso visual con animaciones
 * - Tiempo estimado (ETA) dinámico
 * - Logs en tiempo real con scroll automático
 * - Métricas detalladas (documentos, chunks, embeddings, vectores)
 * - Estados visuales (running, completed, failed)
 */
function SyncProgressBar({ connectorId, onComplete, onError, onCancel }) {
  const [progress, setProgress] = useState(null)
  const [syncMessage, setSyncMessage] = useState('🔄 Iniciando...')
  const [logs, setLogs] = useState([
    // Logs iniciales para mostrar INMEDIATAMENTE
    {
      id: Date.now(),
      timestamp: new Date().toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
      message: '🎬 Sincronización iniciada',
      level: 'info'
    }
  ])
  const [isActive, setIsActive] = useState(true) // Empezar como activo INMEDIATAMENTE
  const [status, setStatus] = useState('initializing') // initializing, running, completed, failed
  const [isCancelling, setIsCancelling] = useState(false) // ✅ Estado para prevenir múltiples clics
  const eventSourceRef = useRef(null)
  const logsEndRef = useRef(null)

  // Auto scroll logs to bottom
  const scrollToBottom = () => {
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [logs])

  useEffect(() => {
    if (connectorId) {
      // MOSTRAR LOGS INMEDIATAMENTE antes de conectar
      addLog('🚀 Preparando sincronización...', 'info')
      addLog('📡 Estableciendo conexión con el servidor...', 'info')
      
      // Pequeño delay para que el usuario vea los logs iniciales
      setTimeout(() => {
        startSync()
      }, 100)
    }

    return () => {
      stopSync()
    }
  }, [connectorId])

  const startSync = () => {
    setIsActive(true)
    setStatus('running')
    setSyncMessage('🔄 Iniciando...')
    
    // Close existing EventSource if any
    if (eventSourceRef.current) {
      eventSourceRef.current.close()
    }

    try {
      addLog('⚡ Iniciando conexión SSE...', 'info')
      
      // ⚡ CRITICAL: EventSource NO puede enviar headers personalizados
      // Solución: Enviar token en la URL como query parameter
      const token = localStorage.getItem('token')
      const url = token 
        ? `/api/sync/stream/${connectorId}?token=${encodeURIComponent(token)}`
        : `/api/sync/stream/${connectorId}`
      
      console.log('🔐 [SSE] Conectando con token:', token ? 'presente' : 'ausente')
      
      const eventSource = new EventSource(url)
      eventSourceRef.current = eventSource

      eventSource.onopen = () => {
        setSyncMessage('🔄 Iniciando...')
        addLog('✅ Conectado al servidor de progreso', 'success')
        addLog('🔍 Esperando inicio de sincronización...', 'info')
      }
      
      // Manejar eventos de tipo "error" o "timeout"
      eventSource.addEventListener('error', (event) => {
        try {
          const errorData = JSON.parse(event.data)
          console.error('SSE error event:', errorData)
          addLog(`❌ Error: ${errorData.error || 'Error desconocido'}`, 'error')
          setStatus('failed')
          setIsActive(false)
        } catch (e) {
          console.error('Error parsing SSE error event:', e)
        }
      })
      
      eventSource.addEventListener('timeout', (event) => {
        try {
          const timeoutData = JSON.parse(event.data)
          console.warning('SSE timeout event:', timeoutData)
          addLog('⏱️ Timeout: No se encontró progreso en el servidor', 'warning')
          setSyncMessage('⏱️ No se encontró progreso. Verifica que la sincronización se inició correctamente.')
        } catch (e) {
          console.error('Error parsing SSE timeout event:', e)
        }
      })

      eventSource.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          
          // Update progress state
          setProgress({
            processed: data.processed_documents || 0,
            total: data.total_documents || 0,
            percentage: Math.round(data.percent || 0),
            eta_seconds: data.eta_seconds,
            step: data.step,
            current_message: data.current_message,
            status: data.status,
            
            // Extended metrics
            chunks_created: data.chunks_created || 0,
            embeddings_generated: data.embeddings_generated || 0,
            vectors_inserted: data.vectors_inserted || 0,
            signals_extracted: data.signals_extracted || 0,
          })

          // Update main message - SOLO ESTADOS SIMPLES fuera de la ventanita
          // Los logs detallados van dentro de la ventanita
          if (data.current_message) {
            // Agregar log detallado dentro de la ventanita
            addLog(data.current_message, 'info')
            
            // Solo actualizar syncMessage con estados simples
            const simpleStatus = getSimpleStatus(data.status, data.step, data.current_message)
            if (simpleStatus) {
              setSyncMessage(simpleStatus)
            }
          } else {
            // Si no hay mensaje, usar estado simple basado en step/status
            const simpleStatus = getSimpleStatus(data.status, data.step)
            if (simpleStatus) {
              setSyncMessage(simpleStatus)
            }
          }

          // ✅ VERIFICAR CANCELACIÓN: tanto por status como por flag cancelled
          if (data.status === 'cancelled' || data.cancelled === true) {
            setStatus('cancelled')
            setSyncMessage('🛑 Cancelado')
            setIsCancelling(false) // ✅ Resetear estado de cancelación
            addLog('🛑 Sincronización cancelada por el usuario', 'warning')
            eventSource.close()
            eventSourceRef.current = null
            setIsActive(false)
            
            if (onCancel) {
              onCancel()
            }
          } else if (data.status === 'completed') {
            setStatus('completed')
            setSyncMessage('✅ Completado')
            addLog('✅ Sincronización completada', 'success')
            eventSource.close()
            eventSourceRef.current = null
            setIsActive(false)
            
            if (onComplete) {
              onComplete(data)
            }
          } else if (data.status === 'failed') {
            setStatus('failed')
            setSyncMessage('❌ Error')
            addLog('❌ La sincronización falló', 'error')
            eventSource.close()
            eventSourceRef.current = null
            setIsActive(false)
            
            if (onError) {
              onError(data)
            }
          }
        } catch (err) {
          console.error('Error parsing SSE data:', err)
          addLog(`⚠️ Error procesando datos: ${err.message}`, 'warning')
        }
      }

      eventSource.onerror = (err) => {
        console.error('EventSource error:', err)
        setStatus('failed')
        setSyncMessage('❌ Error en la conexión')
        addLog('❌ Se perdió la conexión con el servidor', 'error')
        eventSource.close()
        eventSourceRef.current = null
        setIsActive(false)
        
        if (onError) {
          onError({ error: 'Connection lost' })
        }
      }

      console.log(`✅ EventSource started for connector ${connectorId}`)
      addLog(`🔄 Iniciando sincronización del conector ${connectorId.slice(0, 8)}...`, 'info')
      
    } catch (err) {
      console.error('Failed to start EventSource:', err)
      setStatus('failed')
      setSyncMessage('❌ No se pudo iniciar la sincronización')
      addLog(`❌ Error al iniciar: ${err.message}`, 'error')
      setIsActive(false)
      
      if (onError) {
        onError({ error: err.message })
      }
    }
  }

  const stopSync = () => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close()
      eventSourceRef.current = null
    }
    setIsActive(false)
  }

  const addLog = (message, level = 'info') => {
    const timestamp = new Date().toLocaleTimeString('es-ES', { 
      hour: '2-digit', 
      minute: '2-digit', 
      second: '2-digit' 
    })
    
    setLogs(prevLogs => [
      ...prevLogs,
      {
        id: Date.now() + Math.random(),
        timestamp,
        message,
        level
      }
    ])
  }

  const formatTime = (seconds) => {
    if (!seconds || seconds < 0) return '--'
    
    if (seconds < 60) {
      return `${Math.ceil(seconds)}s`
    } else if (seconds < 3600) {
      const minutes = Math.floor(seconds / 60)
      const secs = Math.ceil(seconds % 60)
      return `${minutes}m ${secs}s`
    } else {
      const hours = Math.floor(seconds / 3600)
      const minutes = Math.floor((seconds % 3600) / 60)
      return `${hours}h ${minutes}m`
    }
  }

  const getStatusColor = () => {
    switch (status) {
      case 'completed':
        return '#10b981'
      case 'failed':
        return '#ef4444'
      case 'cancelled':
        return '#f59e0b'
      case 'running':
        return '#3b82f6'
      default:
        return '#64748b'
    }
  }

  const getStatusIcon = () => {
    switch (status) {
      case 'completed':
        return '✓'
      case 'failed':
        return '✗'
      case 'cancelled':
        return '🛑'
      case 'running':
        return '⟳'
      default:
        return '◷'
    }
  }

  // Función para convertir estados complejos a mensajes simples
  const getSimpleStatus = (status, step, currentMessage) => {
    if (status === 'completed') return '✅ Completado'
    if (status === 'failed') return '❌ Error'
    if (status === 'cancelled') return '🛑 Cancelado'
    if (status === 'initializing') return '🔄 Iniciando...'
    
    // Estados simples basados en el paso
    if (step) {
      const stepMap = {
        'initializing': '🔄 Iniciando...',
        'counting_documents': '🔍 Buscando archivos...',
        'processing_documents': '⚙️ Procesando...',
        'generating_embeddings': '🧮 Generando embeddings...',
        'inserting_vectors': '💾 Guardando en Qdrant...',
        'completed': '✅ Completado',
        'failed': '❌ Error'
      }
      return stepMap[step] || '⚙️ Procesando...'
    }
    
    return '⚙️ Procesando...'
  }

  return (
    <div style={{
      background: '#ffffff',
      border: `2px solid ${getStatusColor()}`,
      borderRadius: '16px',
      padding: '24px',
      boxShadow: '0 8px 16px rgba(0, 0, 0, 0.1)'
    }}>
      {/* Header con estado */}
      <div style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        marginBottom: '20px'
      }}>
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: '12px'
        }}>
          {isActive && (
            <div style={{
              width: '32px',
              height: '32px',
              border: `4px solid ${getStatusColor()}`,
              borderTop: '4px solid transparent',
              borderRadius: '50%',
              animation: 'spin 1s linear infinite'
            }}></div>
          )}
          {!isActive && (
            <div style={{
              width: '32px',
              height: '32px',
              borderRadius: '50%',
              background: getStatusColor(),
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: '#ffffff',
              fontSize: '18px',
              fontWeight: 'bold'
            }}>
              {getStatusIcon()}
            </div>
          )}
          <div>
            <div style={{
              fontSize: '18px',
              fontWeight: '700',
              color: '#1a202c',
              marginBottom: '4px'
            }}>
              {syncMessage}
            </div>
            {progress && progress.step && (
              <div style={{
                fontSize: '13px',
                color: '#64748b',
                textTransform: 'capitalize'
              }}>
                Paso: {progress.step.replace(/_/g, ' ')}
              </div>
            )}
          </div>
        </div>
        
          <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
            {progress && progress.eta_seconds > 0 && (
              <div style={{
                background: '#eff6ff',
                padding: '8px 16px',
                borderRadius: '8px',
                fontSize: '14px',
                fontWeight: '600',
                color: '#1e40af'
              }}>
                ⏱️ ETA: {formatTime(progress.eta_seconds)}
              </div>
            )}
            
            {isActive && status === 'running' && !isCancelling && (
              <button
                onClick={async () => {
                  // ✅ PREVENIR MÚLTIPLES CLICS: deshabilitar inmediatamente
                  if (isCancelling) {
                    return // Ya está cancelando, ignorar clic
                  }
                  
                  // ✅ FEEDBACK INMEDIATO: cambiar estado ANTES de la llamada
                  setIsCancelling(true)
                  addLog('🛑 Solicitando cancelación...', 'warning')
                  
                  try {
                    const response = await axios.post(`/api/connectors/${connectorId}/cancel`)
                    if (response.data.status === 'cancelled') {
                      setStatus('cancelled')
                      setIsActive(false)
                      setSyncMessage('🛑 Cancelado')
                      addLog('🛑 Sincronización cancelada por el usuario', 'warning')
                      stopSync()
                      if (onCancel) {
                        onCancel()
                      }
                    }
                  } catch (err) {
                    console.error('Error cancelando sincronización:', err)
                    addLog('❌ Error al cancelar: ' + (err.response?.data?.detail || err.message), 'error')
                    // ✅ Si falla, permitir intentar de nuevo
                    setIsCancelling(false)
                  }
                }}
                disabled={isCancelling}
                style={{
                  background: isCancelling ? '#f3f4f6' : '#fee2e2',
                  border: `1px solid ${isCancelling ? '#d1d5db' : '#fecaca'}`,
                  padding: '8px 16px',
                  borderRadius: '8px',
                  fontSize: '14px',
                  fontWeight: '600',
                  color: isCancelling ? '#6b7280' : '#991b1b',
                  cursor: isCancelling ? 'not-allowed' : 'pointer',
                  transition: 'all 0.2s',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '8px',
                  opacity: isCancelling ? 0.6 : 1
                }}
                onMouseEnter={(e) => {
                  if (!isCancelling) {
                    e.currentTarget.style.background = '#fecaca'
                  }
                }}
                onMouseLeave={(e) => {
                  if (!isCancelling) {
                    e.currentTarget.style.background = '#fee2e2'
                  }
                }}
              >
                {isCancelling ? (
                  <>
                    <div style={{
                      width: '14px',
                      height: '14px',
                      border: '2px solid #6b7280',
                      borderTop: '2px solid transparent',
                      borderRadius: '50%',
                      animation: 'spin 0.8s linear infinite'
                    }}></div>
                    Cancelando...
                  </>
                ) : (
                  '🛑 Cancelar'
                )}
              </button>
            )}
          </div>
      </div>

      {/* Progress bar con porcentaje */}
      {progress && progress.total > 0 ? (
        <div style={{ marginBottom: '24px' }}>
          <div style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            marginBottom: '8px'
          }}>
            <div style={{
              fontSize: '14px',
              color: '#64748b',
              fontWeight: '600'
            }}>
              {progress.processed} / {progress.total} documentos procesados
            </div>
            <div style={{
              fontSize: '20px',
              fontWeight: '700',
              color: getStatusColor()
            }}>
              {progress.percentage}%
            </div>
          </div>
          
          {/* Progress bar */}
          <div style={{
            width: '100%',
            height: '16px',
            background: '#e2e8f0',
            borderRadius: '8px',
            overflow: 'hidden',
            position: 'relative',
            boxShadow: 'inset 0 2px 4px rgba(0,0,0,0.1)'
          }}>
            <div style={{
              height: '100%',
              background: `linear-gradient(90deg, ${getStatusColor()} 0%, ${getStatusColor()}dd 100%)`,
              width: `${progress.percentage}%`,
              transition: 'width 0.5s cubic-bezier(0.4, 0, 0.2, 1)',
              borderRadius: '8px',
              position: 'relative',
              overflow: 'hidden'
            }}>
              {/* Shimmer effect */}
              {isActive && (
                <div style={{
                  position: 'absolute',
                  top: 0,
                  left: '-100%',
                  width: '100%',
                  height: '100%',
                  background: 'linear-gradient(90deg, transparent, rgba(255,255,255,0.3), transparent)',
                  animation: 'shimmer 2s infinite'
                }}></div>
              )}
            </div>
          </div>
        </div>
      ) : (
        /* Barra de progreso indeterminada cuando aún no hay datos */
        status !== 'completed' && status !== 'failed' && status !== 'cancelled' && (
          <div style={{ marginBottom: '24px' }}>
            <div style={{
              fontSize: '14px',
              color: '#64748b',
              fontWeight: '600',
              marginBottom: '8px',
              textAlign: 'center'
            }}>
              {syncMessage || '🔄 Iniciando sincronización...'}
            </div>
            
            {/* Barra de progreso indeterminada */}
            <div style={{
              width: '100%',
              height: '16px',
              background: '#e2e8f0',
              borderRadius: '8px',
              overflow: 'hidden',
              position: 'relative',
              boxShadow: 'inset 0 2px 4px rgba(0,0,0,0.1)'
            }}>
              <div style={{
                position: 'absolute',
                top: 0,
                left: '-50%',
                width: '50%',
                height: '100%',
                background: `linear-gradient(90deg, transparent, ${getStatusColor()}, transparent)`,
                animation: 'indeterminate 1.5s ease-in-out infinite',
                borderRadius: '8px'
              }}></div>
            </div>
          </div>
        )
      )}

      {/* Métricas detalladas */}
      {progress && (
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(4, 1fr)',
          gap: '12px',
          marginBottom: '20px'
        }}>
          <div style={{
            background: '#f8fafc',
            padding: '12px',
            borderRadius: '8px',
            textAlign: 'center'
          }}>
            <div style={{
              fontSize: '24px',
              fontWeight: '700',
              color: '#3b82f6'
            }}>
              {progress.chunks_created || 0}
            </div>
            <div style={{
              fontSize: '11px',
              color: '#64748b',
              fontWeight: '600',
              textTransform: 'uppercase',
              marginTop: '4px'
            }}>
              Chunks
            </div>
          </div>
          
          <div style={{
            background: '#f8fafc',
            padding: '12px',
            borderRadius: '8px',
            textAlign: 'center'
          }}>
            <div style={{
              fontSize: '24px',
              fontWeight: '700',
              color: '#8b5cf6'
            }}>
              {progress.embeddings_generated || 0}
            </div>
            <div style={{
              fontSize: '11px',
              color: '#64748b',
              fontWeight: '600',
              textTransform: 'uppercase',
              marginTop: '4px'
            }}>
              Embeddings
            </div>
          </div>
          
          <div style={{
            background: '#f8fafc',
            padding: '12px',
            borderRadius: '8px',
            textAlign: 'center'
          }}>
            <div style={{
              fontSize: '24px',
              fontWeight: '700',
              color: '#10b981'
            }}>
              {progress.vectors_inserted || 0}
            </div>
            <div style={{
              fontSize: '11px',
              color: '#64748b',
              fontWeight: '600',
              textTransform: 'uppercase',
              marginTop: '4px'
            }}>
              Vectores
            </div>
          </div>
          
          <div style={{
            background: '#f8fafc',
            padding: '12px',
            borderRadius: '8px',
            textAlign: 'center'
          }}>
            <div style={{
              fontSize: '24px',
              fontWeight: '700',
              color: '#f59e0b'
            }}>
              {progress.signals_extracted || 0}
            </div>
            <div style={{
              fontSize: '11px',
              color: '#64748b',
              fontWeight: '600',
              textTransform: 'uppercase',
              marginTop: '4px'
            }}>
              Señales
            </div>
          </div>
        </div>
      )}

      {/* Logs en tiempo real */}
      <div style={{
        background: '#0f172a',
        borderRadius: '8px',
        padding: '16px',
        maxHeight: '200px',
        overflowY: 'auto',
        fontFamily: 'monospace',
        fontSize: '12px',
        color: '#e2e8f0',
        lineHeight: '1.6'
      }}>
        {logs.length === 0 ? (
          <div style={{ color: '#64748b', textAlign: 'center', padding: '20px' }}>
            Esperando logs...
          </div>
        ) : (
          <>
            {logs.map((log) => (
              <div 
                key={log.id}
                style={{
                  marginBottom: '4px',
                  display: 'flex',
                  gap: '8px',
                  alignItems: 'flex-start'
                }}
              >
                <span style={{ 
                  color: '#64748b',
                  flexShrink: 0,
                  fontSize: '11px'
                }}>
                  [{log.timestamp}]
                </span>
                <span style={{
                  color: log.level === 'error' ? '#ef4444' : 
                         log.level === 'warning' ? '#f59e0b' :
                         log.level === 'success' ? '#10b981' : '#e2e8f0',
                  flex: 1
                }}>
                  {log.message}
                </span>
              </div>
            ))}
            <div ref={logsEndRef} />
          </>
        )}
      </div>

      {/* CSS Animations */}
      <style>
        {`
          @keyframes spin {
            0% { transform: rotate(0deg); }
            100% { transform: rotate(360deg); }
          }
          
          @keyframes shimmer {
            0% { left: -100%; }
            100% { left: 100%; }
          }
          
          @keyframes indeterminate {
            0% { left: -50%; }
            100% { left: 150%; }
          }
        `}
      </style>
    </div>
  )
}

export default SyncProgressBar

