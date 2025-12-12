import React, { useState, useEffect } from 'react'
import axios from 'axios'

const ConnectorDashboard = ({ connectorId, onBack }) => {
  const id = connectorId
  const [connector, setConnector] = useState(null)
  const [stats, setStats] = useState(null)
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(true)
  const [syncing, setSyncing] = useState(false)
  const [syncProgress, setSyncProgress] = useState(null)
  const [syncStatusMessage, setSyncStatusMessage] = useState(null)
  const [polling, setPolling] = useState(false)
  const [error, setError] = useState(null)
  const [pollInterval, setPollInterval] = useState(2000) // Start with 2 seconds
  const [consecutive429Errors, setConsecutive429Errors] = useState(0)
  const pollingTimeoutRef = React.useRef(null)
  const eventSourceRef = React.useRef(null) // For real-time SSE progress

  useEffect(() => {
    if (id) {
      loadDashboardData()
    }
    
    // Cleanup polling and EventSource on unmount
    return () => {
      stopPolling()
      stopEventSource()
    }
  }, [id])
  
  // Check if connector is syncing on mount and start polling if needed
  useEffect(() => {
    if (connector && connector.sync_status === 'syncing' && !polling) {
      startPolling()
    } else if (connector && connector.sync_status !== 'syncing' && polling) {
      stopPolling()
    }
  }, [connector])

  const loadDashboardData = async () => {
    try {
      setLoading(true)
      setError(null)

      // Load connector status
      const statusResponse = await axios.get(`/api/connectors/${id}/status`)
      setConnector(statusResponse.data)

      // Load stats
      try {
        const statsResponse = await axios.get(`/api/connectors/${id}/stats`)
        setStats(statsResponse.data)
      } catch (err) {
        // Stats might not exist yet
        setStats({
          documents_found: 0,
          documents_created: 0,
          documents_updated: 0,
          documents_deleted: 0,
          metadata_extracted: 0,
          signals_extracted: 0,
          last_sync_at: null,
          duration_ms: 0
        })
      }

      // Load recent documents
      try {
        const docsResponse = await axios.get(`/api/connectors/${id}/documents`)
        setDocuments(docsResponse.data.documents || [])
      } catch (err) {
        setDocuments([])
      }
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error cargando datos del conector')
    } finally {
      setLoading(false)
    }
  }

  const startPolling = () => {
    if (polling) return
    
    // Reset polling state
    setPollInterval(2000) // Start with 2 seconds
    setConsecutive429Errors(0)
    
    const poll = async () => {
      try {
        // Use CORRECT sync progress endpoint (fixed 2025-11-26)
        const syncProgressResponse = await axios.get(`/api/sync/status/${id}`).catch(() => ({ data: null }))
        const statusResponse = await axios.get(`/api/connectors/${id}/status`)
        const statsResponse = await axios.get(`/api/connectors/${id}/stats`)
        
        // Reset 429 error counter on success
        setConsecutive429Errors(0)
        setPollInterval(2000) // Reset to normal interval
        
        setConnector(statusResponse.data)
        setStats(statsResponse.data)
        
        // Update progress from REAL sync progress endpoint (/api/sync/status)
        if (syncProgressResponse.data) {
          const data = syncProgressResponse.data
          setSyncProgress({
            processed: data.processed_documents || 0,
            total: data.total_documents || 1,
            percentage: Math.round(data.percent || 0),
            eta_seconds: data.eta_seconds,
            step: data.step,
            current_message: data.current_message,
            metrics: data.metrics || {}
          })
        } else if (statsResponse.data && statusResponse.data.sync_status === 'syncing') {
          // Fallback: calculate from stats if /api/sync/status not available
          const processed = (statsResponse.data.documents_created || 0) + (statsResponse.data.documents_updated || 0)
          const found = statsResponse.data.documents_found || 1
          const percentage = Math.min((processed / found) * 100, 95) // Cap at 95% while syncing
          
          setSyncProgress({
            processed,
            total: found,
            percentage: Math.round(percentage)
          })
        }
        
        // Stop polling if sync is done
        if (statusResponse.data.sync_status !== 'syncing') {
          stopPolling()
          setSyncing(false)
          setSyncStatusMessage(null)
          setSyncProgress(null)
          
          if (statusResponse.data.sync_status === 'error') {
            setError('La sincronización terminó con errores. Revisa los logs del servidor.')
          } else {
            setSyncStatusMessage('Sincronización completada exitosamente.')
            setTimeout(() => setSyncStatusMessage(null), 5000)
          }
          
          // Reload all data
          loadDashboardData()
        } else {
          // Schedule next poll with current interval
          if (polling) {
            pollingTimeoutRef.current = setTimeout(poll, pollInterval)
          }
        }
      } catch (err) {
        // Handle 429 (Too Many Requests) with exponential backoff
        if (err.response?.status === 429) {
          const retryAfter = err.response?.data?.retry_after || 
                           parseInt(err.response?.headers?.['retry-after']) || 
                           5
          
          setConsecutive429Errors(prev => {
            const newCount = prev + 1
            // Exponential backoff: 5s, 10s, 20s, max 30s
            const backoffTime = Math.min(retryAfter * Math.pow(2, newCount - 1), 30) * 1000
            setPollInterval(backoffTime)
            
            console.warn(`Rate limited (429). Waiting ${backoffTime/1000}s before next poll.`, {
              retry_after: retryAfter,
              consecutive_errors: newCount
            })
            
            // Schedule next poll with backoff
            if (polling) {
              pollingTimeoutRef.current = setTimeout(poll, backoffTime)
            }
            
            return newCount
          })
        } else {
          // For other errors, use normal interval but log the error
          console.error('Error polling sync status:', err)
          if (polling) {
            pollingTimeoutRef.current = setTimeout(poll, pollInterval)
          }
        }
      }
    }
    
    // Start polling immediately
    poll()
    setPolling(true)
  }
  
  const stopPolling = () => {
    if (pollingTimeoutRef.current) {
      clearTimeout(pollingTimeoutRef.current)
      pollingTimeoutRef.current = null
    }
    setPolling(false)
    setPollInterval(2000) // Reset interval
    setConsecutive429Errors(0) // Reset error counter
  }
  
  const startEventSource = (connectionId) => {
    // Close existing connection if any
    stopEventSource()
    
    try {
      // Connect to SSE endpoint for real-time progress
      const eventSource = new EventSource(`/api/sync/stream/${connectionId}`)
      
      eventSource.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          
          // Update progress state in REAL TIME
          setSyncProgress({
            processed: data.processed_documents || 0,
            total: data.total_documents || 1,
            percentage: Math.round(data.percent || 0),
            eta_seconds: data.eta_seconds,
            step: data.step,
            current_message: data.current_message || '',
            metrics: data.metrics || {}
          })
          
          // If sync is completed or failed, close the connection
          if (data.status === 'completed' || data.status === 'failed') {
            stopEventSource()
            stopPolling()
            setSyncing(false)
            
            if (data.status === 'completed') {
              setSyncStatusMessage('✅ Sincronización completada exitosamente')
            } else {
              setError('❌ La sincronización terminó con errores')
            }
            
            setTimeout(() => {
              setSyncStatusMessage(null)
              loadDashboardData()
            }, 2000)
          }
        } catch (err) {
          console.error('Error parsing SSE message:', err)
        }
      }
      
      eventSource.onerror = (err) => {
        console.error('EventSource error:', err)
        // Don't stop polling - it will continue as fallback
        stopEventSource()
      }
      
      eventSourceRef.current = eventSource
      console.log(`✅ EventSource connected to /api/sync/stream/${connectionId}`)
    } catch (err) {
      console.error('Failed to start EventSource:', err)
      // Polling will continue as fallback
    }
  }
  
  const stopEventSource = () => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close()
      eventSourceRef.current = null
      console.log('EventSource closed')
    }
  }
  
  const handleDisconnect = async () => {
    if (!confirm('¿Estás seguro? Esto desactivará la conexión y eliminará las credenciales OAuth. Los documentos sincronizados NO se eliminarán.')) {
      return
    }
    
    try {
      setError(null)
      await axios.post(`/api/connectors/${id}/disconnect`)
      setSyncStatusMessage('🔌 Conexión desactivada. Credenciales eliminadas.')
      await loadDashboardData()
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error desconectando')
    }
  }

  const handleReconnect = async () => {
    try {
      setError(null)
      // Use the connect endpoint to re-authenticate
      const response = await axios.post('/api/connectors/connect', {
        type: connector.type,
        config: {}
      })
      
      if (response.data.oauth_url) {
        sessionStorage.setItem('oauth_state', response.data.state)
        sessionStorage.setItem('connector_id', response.data.connector_id)
        window.location.href = response.data.oauth_url
      }
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error reconectando')
    }
  }

  const handleSync = async (syncType = 'full') => {
    try {
      setSyncing(true)
      setError(null)
      setSyncStatusMessage('Iniciando sincronización...')

      // POST con sync_type en el body (default 'full' para generar embeddings)
      const response = await axios.post(`/api/connectors/${id}/sync`, {
        sync_type: syncType
      })

      // Handle new async response format
      if (response.data.status === 'started') {
        setSyncStatusMessage('✨ Sincronización iniciada - conectando progreso en tiempo real...')
        setSyncing(true)
        
        // Start REAL-TIME progress with EventSource (SSE)
        startEventSource(id)
        
        // Start polling as fallback (every 2s)
        startPolling()
      } else if (response.data.status === 'already_syncing') {
        setSyncStatusMessage('Ya hay una sincronización en curso. Esperando a que termine...')
        setSyncing(true)
        
        // Connect to existing sync progress
        startEventSource(id)
        startPolling()
      } else if (response.data.status === 'completed') {
        // Legacy synchronous response (shouldn't happen with new async endpoint)
        setSyncStatusMessage('Sincronización completada.')
        setTimeout(() => {
          loadDashboardData()
          setSyncStatusMessage(null)
        }, 1500)
      }
    } catch (err) {
      const errorMessage = err.response?.data?.detail || 
                          err.response?.data?.message || 
                          err.message || 
                          'Error sincronizando conector'
      setError(errorMessage)
      setSyncStatusMessage(null)
      setSyncing(false)
      console.error('Error en sincronización:', err.response?.data || err)
    }
  }

  const formatDate = (dateString) => {
    if (!dateString) return 'Nunca'
    const date = new Date(dateString)
    return date.toLocaleString('es-ES', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    })
  }

  const formatDuration = (ms) => {
    if (ms < 1000) return `${ms}ms`
    if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`
    return `${(ms / 60000).toFixed(1)}min`
  }

  if (loading) {
    return (
      <div style={{
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        height: '100vh',
        flexDirection: 'column',
        gap: '16px'
      }}>
        <div style={{
          width: '40px',
          height: '40px',
          border: '3px solid #e2e8f0',
          borderTop: '3px solid #3b82f6',
          borderRadius: '50%',
          animation: 'spin 1s linear infinite'
        }}></div>
        <p style={{ color: '#64748b', fontSize: '14px' }}>Cargando dashboard...</p>
      </div>
    )
  }

  if (error && !connector) {
    return (
      <div style={{
        padding: '48px 64px',
        background: '#f5f7fa',
        minHeight: '100vh'
      }}>
        <div style={{
          background: '#fef2f2',
          border: '1px solid #fecaca',
          color: '#991b1b',
          padding: '16px',
          borderRadius: '8px',
          marginBottom: '24px'
        }}>
          <strong>Error:</strong> {error}
        </div>
        <button
          onClick={onBack}
          style={{
            padding: '10px 20px',
            background: '#1a202c',
            color: '#ffffff',
            border: 'none',
            borderRadius: '8px',
            cursor: 'pointer',
            fontSize: '14px',
            fontWeight: '500'
          }}
        >
          Volver a Conectores
        </button>
      </div>
    )
  }

  return (
    <div style={{
      padding: '48px 64px',
      background: '#f5f7fa',
      minHeight: '100vh'
    }}>
      {/* Header */}
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginBottom: '32px'
      }}>
        <div>
          <button
            onClick={onBack}
            style={{
              padding: '8px 16px',
              background: 'transparent',
              border: '1px solid #d1d5db',
              borderRadius: '6px',
              cursor: 'pointer',
              fontSize: '14px',
              color: '#374151',
              marginBottom: '12px',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}
          >
            ← Volver
          </button>
          <h1 style={{
            fontSize: '28px',
            fontWeight: '700',
            color: '#1a202c',
            margin: 0
          }}>
            {connector?.name || 'Conector'}
          </h1>
          <p style={{
            fontSize: '14px',
            color: '#64748b',
            margin: '4px 0 0 0'
          }}>
            {connector?.type?.replace('_', ' ').replace(/\b\w/g, l => l.toUpperCase()) || ''}
          </p>
        </div>
        <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
          {/* Status Badge */}
          {connector && (
            <div style={{
              padding: '6px 14px',
              borderRadius: '20px',
              fontSize: '13px',
              fontWeight: '600',
              background: connector.is_active ? '#d1fae5' : '#fee2e2',
              color: connector.is_active ? '#065f46' : '#991b1b',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}>
              <div style={{
                width: '8px',
                height: '8px',
                borderRadius: '50%',
                background: connector.is_active ? '#10b981' : '#ef4444'
              }}></div>
              {connector.is_active ? 'Activo' : 'Desactivado'}
            </div>
          )}
          
          {connector?.is_active ? (
            <>
              <button
                onClick={() => handleSync('full')}
                disabled={syncing}
                style={{
                  padding: '10px 20px',
                  background: syncing ? '#9ca3af' : '#3b82f6',
                  color: '#ffffff',
                  border: 'none',
                  borderRadius: '8px',
                  cursor: syncing ? 'not-allowed' : 'pointer',
                  fontSize: '14px',
                  fontWeight: '500',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '8px'
                }}
              >
                {syncing ? (
                  <>
                    <div style={{
                      width: '16px',
                      height: '16px',
                      border: '2px solid #ffffff',
                      borderTop: '2px solid transparent',
                      borderRadius: '50%',
                      animation: 'spin 1s linear infinite'
                    }}></div>
                    Sincronizando...
                  </>
                ) : (
                  <>
                    <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                    </svg>
                    Sincronizar ahora
                  </>
                )}
              </button>
              <button
                onClick={handleDisconnect}
                disabled={syncing}
                style={{
                  padding: '10px 20px',
                  background: 'transparent',
                  color: '#dc2626',
                  border: '1px solid #dc2626',
                  borderRadius: '8px',
                  cursor: syncing ? 'not-allowed' : 'pointer',
                  fontSize: '14px',
                  fontWeight: '500',
                  opacity: syncing ? 0.5 : 1,
                  display: 'flex',
                  alignItems: 'center',
                  gap: '8px',
                  transition: 'all 0.2s'
                }}
                onMouseEnter={(e) => {
                  if (!syncing) {
                    e.currentTarget.style.background = '#dc2626'
                    e.currentTarget.style.color = '#ffffff'
                  }
                }}
                onMouseLeave={(e) => {
                  if (!syncing) {
                    e.currentTarget.style.background = 'transparent'
                    e.currentTarget.style.color = '#dc2626'
                  }
                }}
              >
                <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M18.364 18.364A9 9 0 005.636 5.636m12.728 12.728A9 9 0 015.636 5.636m12.728 12.728L5.636 5.636" />
                </svg>
                Desactivar
              </button>
            </>
          ) : (
            <button
              onClick={handleReconnect}
              style={{
                padding: '10px 20px',
                background: '#10b981',
                color: '#ffffff',
                border: 'none',
                borderRadius: '8px',
                cursor: 'pointer',
                fontSize: '14px',
                fontWeight: '500',
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                transition: 'all 0.2s'
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.background = '#059669'
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = '#10b981'
              }}
            >
              <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
              </svg>
              Reconectar
            </button>
          )}
        </div>
      </div>

      {error && (
        <div style={{
          background: '#fef2f2',
          border: '1px solid #fecaca',
          color: '#991b1b',
          padding: '16px',
          borderRadius: '8px',
          marginBottom: '24px'
        }}>
          <strong>Error:</strong> {error}
        </div>
      )}

      {/* Inactive Connector Warning */}
      {connector && !connector.is_active && (
        <div style={{
          background: '#fffbeb',
          border: '1px solid #fcd34d',
          color: '#92400e',
          padding: '16px',
          borderRadius: '8px',
          marginBottom: '24px',
          display: 'flex',
          flexDirection: 'column',
          gap: '8px'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <svg width="20" height="20" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
            </svg>
            <strong>Conexión desactivada</strong>
          </div>
          <p style={{ margin: 0, fontSize: '14px', lineHeight: '1.5' }}>
            Este conector está desactivado y sus credenciales OAuth han sido eliminadas por seguridad. 
            <strong> Todos los documentos, chunks y embeddings sincronizados anteriormente se mantienen guardados</strong> y no se han eliminado. 
            Para volver a sincronizar, haz clic en "Reconectar" y autoriza nuevamente el acceso.
          </p>
        </div>
      )}

      {/* Sync Status Message */}
      {syncStatusMessage && (
        <div style={{
          background: syncStatusMessage.includes('completada') || syncStatusMessage.includes('desactivada') ? '#d1fae5' : '#dbeafe',
          border: `1px solid ${syncStatusMessage.includes('completada') || syncStatusMessage.includes('desactivada') ? '#a7f3d0' : '#bfdbfe'}`,
          color: syncStatusMessage.includes('completada') || syncStatusMessage.includes('desactivada') ? '#065f46' : '#1e40af',
          padding: '16px',
          borderRadius: '8px',
          marginBottom: '24px',
          display: 'flex',
          alignItems: 'center',
          gap: '12px'
        }}>
          {syncStatusMessage.includes('completada') || syncStatusMessage.includes('desactivada') ? '✓' : '⏳'} {syncStatusMessage}
        </div>
      )}

      {/* Sync in Progress Banner */}
      {(syncing || connector?.sync_status === 'syncing') && (
        <div style={{
          background: '#eff6ff',
          border: '1px solid #bfdbfe',
          borderRadius: '8px',
          padding: '20px',
          marginBottom: '24px'
        }}>
          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: '12px',
            marginBottom: '12px'
          }}>
            <div style={{
              width: '20px',
              height: '20px',
              border: '2px solid #3b82f6',
              borderTop: '2px solid transparent',
              borderRadius: '50%',
              animation: 'spin 1s linear infinite'
            }}></div>
            <h3 style={{
              margin: 0,
              fontSize: '16px',
              fontWeight: '600',
              color: '#1e40af'
            }}>
              Sincronizando documentos
            </h3>
          </div>
          
          {syncProgress && syncProgress.percentage > 0 ? (
            <div>
              {/* Message and percentage */}
              <div style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                marginBottom: '8px',
                fontSize: '14px',
                color: '#64748b'
              }}>
                <span style={{ fontWeight: '500', color: '#475569' }}>
                  {syncProgress.current_message || syncProgress.step || 'Procesando documentos...'}
                </span>
                <span style={{ fontWeight: '600', color: '#1e40af', fontSize: '16px' }}>
                  {syncProgress.percentage}%
                </span>
              </div>
              
              {/* Progress bar */}
              <div style={{
                width: '100%',
                height: '10px',
                background: '#e5e7eb',
                borderRadius: '5px',
                overflow: 'hidden',
                boxShadow: 'inset 0 1px 2px rgba(0,0,0,0.1)'
              }}>
                <div style={{
                  width: `${syncProgress.percentage}%`,
                  height: '100%',
                  background: 'linear-gradient(90deg, #3b82f6, #2563eb)',
                  transition: 'width 0.4s ease',
                  boxShadow: '0 1px 3px rgba(59, 130, 246, 0.3)'
                }}></div>
              </div>
              <div style={{
                fontSize: '12px',
                color: '#64748b',
                marginTop: '8px',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center'
              }}>
                <span>{syncProgress.processed} de {syncProgress.total} documentos procesados</span>
                {syncProgress.eta_seconds > 0 && (
                  <span style={{ color: '#9ca3af' }}>
                    ETA: {Math.round(syncProgress.eta_seconds)}s
                  </span>
                )}
              </div>
            </div>
          ) : (
            <div style={{
              fontSize: '14px',
              color: '#64748b',
              display: 'flex',
              alignItems: 'center',
              gap: '8px'
            }}>
              <div style={{
                width: '16px',
                height: '16px',
                border: '2px solid #3b82f6',
                borderTop: '2px solid transparent',
                borderRadius: '50%',
                animation: 'spin 1s linear infinite'
              }}></div>
              Procesando documentos desde Notion...
            </div>
          )}
          
          <div style={{
            marginTop: '16px',
            padding: '12px',
            background: '#ffffff',
            borderRadius: '6px',
            fontSize: '13px',
            color: '#475569',
            lineHeight: '1.6'
          }}>
            <strong>💡 Puedes seguir usando la aplicación con normalidad.</strong><br />
            Aunque cierres esta pestaña, la sincronización seguirá ejecutándose en segundo plano.
            El estado se actualizará automáticamente cuando termine.
          </div>
        </div>
      )}

      {/* Status Card */}
      <div style={{
        background: '#ffffff',
        border: '1px solid #e5e7eb',
        borderRadius: '12px',
        padding: '24px',
        marginBottom: '24px',
        boxShadow: '0 1px 3px rgba(0, 0, 0, 0.05)'
      }}>
        <h2 style={{
          fontSize: '18px',
          fontWeight: '600',
          color: '#1a202c',
          margin: '0 0 20px 0'
        }}>
          Estado del Conector
        </h2>
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
          gap: '16px'
        }}>
          <div>
            <div style={{ fontSize: '12px', color: '#64748b', marginBottom: '4px' }}>Estado</div>
            <div style={{
              display: 'inline-block',
              padding: '4px 12px',
              borderRadius: '16px',
              fontSize: '14px',
              fontWeight: '500',
              background: connector?.is_active ? '#d1fae5' : '#f3f4f6',
              color: connector?.is_active ? '#065f46' : '#6b7280'
            }}>
              {connector?.is_active ? '✓ Activo' : 'Inactivo'}
            </div>
          </div>
          <div>
            <div style={{ fontSize: '12px', color: '#64748b', marginBottom: '4px' }}>Estado de Sincronización</div>
            <div style={{
              fontSize: '16px',
              fontWeight: '500',
              color: '#1a202c'
            }}>
              {connector?.sync_status === 'syncing' ? 'Sincronizando...' :
               connector?.sync_status === 'error' ? 'Error' :
               connector?.sync_status === 'idle' ? 'Inactivo' : 'Desconocido'}
            </div>
          </div>
          <div>
            <div style={{ fontSize: '12px', color: '#64748b', marginBottom: '4px' }}>Última Sincronización</div>
            <div style={{
              fontSize: '16px',
              fontWeight: '500',
              color: '#1a202c'
            }}>
              {formatDate(connector?.last_sync_at || stats?.last_sync_at)}
            </div>
          </div>
          <div>
            <div style={{ fontSize: '12px', color: '#64748b', marginBottom: '4px' }}>OAuth</div>
            <div style={{
              display: 'inline-block',
              padding: '4px 12px',
              borderRadius: '16px',
              fontSize: '14px',
              fontWeight: '500',
              background: connector?.has_oauth && !connector?.oauth_expired ? '#d1fae5' : '#fef3c7',
              color: connector?.has_oauth && !connector?.oauth_expired ? '#065f46' : '#92400e'
            }}>
              {connector?.has_oauth && !connector?.oauth_expired ? '✓ Conectado' : 'No conectado'}
            </div>
          </div>
        </div>
      </div>

      {/* Statistics */}
      {stats && (
        <div style={{
          background: '#ffffff',
          border: '1px solid #e5e7eb',
          borderRadius: '12px',
          padding: '24px',
          marginBottom: '24px',
          boxShadow: '0 1px 3px rgba(0, 0, 0, 0.05)'
        }}>
          <h2 style={{
            fontSize: '18px',
            fontWeight: '600',
            color: '#1a202c',
            margin: '0 0 20px 0'
          }}>
            Estadísticas
          </h2>
          <div style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
            gap: '20px'
          }}>
            <div>
              <div style={{ fontSize: '12px', color: '#64748b', marginBottom: '4px' }}>Documentos Encontrados</div>
              <div style={{ fontSize: '24px', fontWeight: '700', color: '#1a202c' }}>
                {stats.documents_found || 0}
              </div>
            </div>
            <div>
              <div style={{ fontSize: '12px', color: '#64748b', marginBottom: '4px' }}>Documentos Creados</div>
              <div style={{ fontSize: '24px', fontWeight: '700', color: '#10b981' }}>
                {stats.documents_created || 0}
              </div>
            </div>
            <div>
              <div style={{ fontSize: '12px', color: '#64748b', marginBottom: '4px' }}>Documentos Actualizados</div>
              <div style={{ fontSize: '24px', fontWeight: '700', color: '#3b82f6' }}>
                {stats.documents_updated || 0}
              </div>
            </div>
            <div>
              <div style={{ fontSize: '12px', color: '#64748b', marginBottom: '4px' }}>Documentos Eliminados</div>
              <div style={{ fontSize: '24px', fontWeight: '700', color: '#ef4444' }}>
                {stats.documents_deleted || 0}
              </div>
            </div>
            <div>
              <div style={{ fontSize: '12px', color: '#64748b', marginBottom: '4px' }}>Metadatos Extraídos</div>
              <div style={{ fontSize: '24px', fontWeight: '700', color: '#8b5cf6' }}>
                {stats.metadata_extracted || 0}
              </div>
            </div>
            <div>
              <div style={{ fontSize: '12px', color: '#64748b', marginBottom: '4px' }}>Señales Detectadas</div>
              <div style={{ fontSize: '24px', fontWeight: '700', color: '#f59e0b' }}>
                {stats.signals_extracted || 0}
              </div>
            </div>
          </div>
          {stats.duration_ms > 0 && (
            <div style={{
              marginTop: '20px',
              padding: '12px',
              background: '#f9fafb',
              borderRadius: '8px',
              fontSize: '14px',
              color: '#64748b'
            }}>
              Duración de última sincronización: <strong>{formatDuration(stats.duration_ms)}</strong>
            </div>
          )}
        </div>
      )}

      {/* Recent Documents */}
      <div style={{
        background: '#ffffff',
        border: '1px solid #e5e7eb',
        borderRadius: '12px',
        padding: '24px',
        marginBottom: '24px',
        boxShadow: '0 1px 3px rgba(0, 0, 0, 0.05)'
      }}>
        <h2 style={{
          fontSize: '18px',
          fontWeight: '600',
          color: '#1a202c',
          margin: '0 0 20px 0'
        }}>
          Documentos Recientes
        </h2>
        {documents.length === 0 ? (
          <div style={{
            padding: '40px',
            textAlign: 'center',
            color: '#64748b'
          }}>
            No hay documentos procesados aún
          </div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{
              width: '100%',
              borderCollapse: 'collapse'
            }}>
              <thead>
                <tr style={{
                  borderBottom: '1px solid #e5e7eb'
                }}>
                  <th style={{
                    textAlign: 'left',
                    padding: '12px',
                    fontSize: '12px',
                    fontWeight: '600',
                    color: '#64748b',
                    textTransform: 'uppercase'
                  }}>Título</th>
                  <th style={{
                    textAlign: 'left',
                    padding: '12px',
                    fontSize: '12px',
                    fontWeight: '600',
                    color: '#64748b',
                    textTransform: 'uppercase'
                  }}>Source ID</th>
                  <th style={{
                    textAlign: 'left',
                    padding: '12px',
                    fontSize: '12px',
                    fontWeight: '600',
                    color: '#64748b',
                    textTransform: 'uppercase'
                  }}>Creado</th>
                  <th style={{
                    textAlign: 'left',
                    padding: '12px',
                    fontSize: '12px',
                    fontWeight: '600',
                    color: '#64748b',
                    textTransform: 'uppercase'
                  }}>Tipo</th>
                </tr>
              </thead>
              <tbody>
                {documents.map((doc) => (
                  <tr key={doc.id} style={{
                    borderBottom: '1px solid #f3f4f6'
                  }}>
                    <td style={{
                      padding: '12px',
                      fontSize: '14px',
                      color: '#1a202c'
                    }}>
                      {doc.title}
                    </td>
                    <td style={{
                      padding: '12px',
                      fontSize: '12px',
                      color: '#64748b',
                      fontFamily: 'monospace'
                    }}>
                      {doc.source_id?.substring(0, 20)}...
                    </td>
                    <td style={{
                      padding: '12px',
                      fontSize: '14px',
                      color: '#64748b'
                    }}>
                      {formatDate(doc.created_at)}
                    </td>
                    <td style={{
                      padding: '12px',
                      fontSize: '14px',
                      color: '#64748b'
                    }}>
                      {doc.metadata_summary?.file_type || doc.metadata_summary?.mime_type || 'N/A'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <style>{`
        @keyframes spin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  )
}

export default ConnectorDashboard

