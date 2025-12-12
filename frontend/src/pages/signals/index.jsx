import React, { useState, useEffect } from 'react'
import axios from 'axios'
import SignalsSidebar from '../../components/signals/SignalsSidebar'
import SignalJsonViewer from '../../components/signals/SignalJsonViewer'

const SignalsPage = ({ onBack }) => {
  const [signalTypes, setSignalTypes] = useState([
    { id: 'processed', label: 'Señales Procesadas', count: 0, status: 'active' },
    { id: 'signals_json', label: 'Signals.json', count: 0, status: 'active' },
    { id: 'events', label: 'Events / Triggers', count: 0, status: 'active' },
    { id: 'batches', label: 'Signal Batches', count: 0, status: 'active' },
    { id: 'raw', label: 'Raw Signals', count: 0, status: 'active' }
  ])
  const [selectedType, setSelectedType] = useState('processed')
  const [signals, setSignals] = useState([])
  const [selectedSignal, setSelectedSignal] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [sidebarVisible, setSidebarVisible] = useState(true)

  // Fetch signals when type changes
  useEffect(() => {
    fetchSignals()
  }, [selectedType])

  const fetchSignals = async () => {
    try {
      setLoading(true)
      setError(null)

      // Ajustar endpoint según el tipo seleccionado
      let endpoint = '/api/signals'
      const params = {
        limit: 100,
        offset: 0
      }

      // Si hay un tipo específico, agregarlo como filtro
      if (selectedType !== 'processed') {
        // Para otros tipos, podrías usar diferentes endpoints
        // Por ahora usamos el mismo endpoint con filtros
        if (selectedType === 'raw') {
          params.raw = true
        }
      }

      const response = await axios.get(endpoint, { params })
      
      const signalsData = response.data.signals || []
      setSignals(signalsData)
      
      // Actualizar contadores
      setSignalTypes(prev => prev.map(type => ({
        ...type,
        count: type.id === selectedType ? signalsData.length : type.count
      })))

      // Seleccionar la primera señal automáticamente
      if (signalsData.length > 0) {
        setSelectedSignal(signalsData[0])
      } else {
        setSelectedSignal(null)
      }
    } catch (err) {
      console.error('[SignalsPage] Error fetching signals:', err)
      
      if (err.response) {
        if (err.response.status === 404) {
          setError('El endpoint de señales no está disponible.')
        } else if (err.response.status === 401) {
          setError('No autorizado. Por favor, inicia sesión nuevamente.')
        } else {
          setError(err.response?.data?.error || err.response?.data?.detail || `Error ${err.response.status}`)
        }
      } else if (err.request) {
        setError('No se ha podido conectar con el servidor.')
      } else {
        setError(err.message || 'Error desconocido al cargar señales')
      }
      
      setSignals([])
      setSelectedSignal(null)
    } finally {
      setLoading(false)
    }
  }

  const handleSelectType = (typeId) => {
    setSelectedType(typeId)
  }

  const handleSelectSignal = (signal) => {
    setSelectedSignal(signal)
  }

  const formatSignalLabel = (signal) => {
    const tipo = signal.tipo_senal || 'Sin tipo'
    const timestamp = signal.timestamp 
      ? new Date(signal.timestamp).toLocaleString('es-ES', {
          year: 'numeric',
          month: 'short',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit'
        })
      : 'Sin fecha'
    return `${tipo} - ${timestamp}`
  }

  return (
    <div style={{ 
      display: 'flex', 
      height: '100vh', 
      background: '#ffffff',
      position: 'fixed',
      top: 0,
      left: 0,
      right: 0,
      bottom: 0,
      zIndex: 1000
    }}>
      {/* Left Sidebar */}
      {sidebarVisible && (
        <SignalsSidebar
          signalTypes={signalTypes}
          selectedType={selectedType}
          onSelectType={handleSelectType}
          onBack={onBack}
        />
      )}

      {/* Button to show sidebar when hidden */}
      {!sidebarVisible && (
        <button
          onClick={() => setSidebarVisible(true)}
          style={{
            position: 'fixed',
            left: '20px',
            top: '20px',
            width: '44px',
            height: '44px',
            borderRadius: '8px',
            background: '#ffffff',
            border: '1px solid #e2e8f0',
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            boxShadow: '0 2px 8px rgba(0, 0, 0, 0.1)',
            transition: 'all 0.2s',
            zIndex: 1001
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.background = '#f8f9fa'
            e.currentTarget.style.borderColor = '#cbd5e1'
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.background = '#ffffff'
            e.currentTarget.style.borderColor = '#e2e8f0'
          }}
        >
          <svg width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
      )}

      {/* Main Panel */}
      <main style={{
        flex: 1,
        display: 'flex',
        flexDirection: 'column',
        background: '#F4F6F9',
        overflow: 'hidden'
      }}>
        {/* Breadcrumb */}
        <div style={{
          padding: '20px 24px',
          background: '#ffffff',
          borderBottom: '1px solid #e2e8f0',
          display: 'flex',
          alignItems: 'center',
          gap: '8px'
        }}>
          <button
            onClick={() => setSidebarVisible(!sidebarVisible)}
            style={{
              padding: '8px',
              background: 'transparent',
              border: 'none',
              cursor: 'pointer',
              borderRadius: '6px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              transition: 'all 0.2s'
            }}
            onMouseEnter={(e) => {
              e.currentTarget.style.background = '#f1f5f9'
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.background = 'transparent'
            }}
          >
            <svg width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>
          <span style={{ color: '#64748b', fontSize: '14px' }}>Señales</span>
          <span style={{ color: '#cbd5e1' }}>/</span>
          <span style={{ color: '#1a202c', fontSize: '14px', fontWeight: '500' }}>
            {signalTypes.find(t => t.id === selectedType)?.label || selectedType}
          </span>
        </div>

        {/* Content Area */}
        <div style={{
          flex: 1,
          overflow: 'auto',
          padding: '24px'
        }}>
          {loading ? (
            <div style={{
              display: 'flex',
              justifyContent: 'center',
              alignItems: 'center',
              height: '100%',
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
              <p style={{ color: '#64748b', fontSize: '14px' }}>Cargando señales...</p>
            </div>
          ) : error ? (
            <div style={{
              background: '#fef2f2',
              border: '1px solid #fecaca',
              color: '#991b1b',
              padding: '16px',
              borderRadius: '8px',
              display: 'flex',
              alignItems: 'start',
              gap: '12px'
            }}>
              <svg width="20" height="20" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
              </svg>
              <div>
                <strong>Error:</strong> {error}
              </div>
            </div>
          ) : signals.length === 0 ? (
            <div style={{
              background: '#eff6ff',
              border: '1px solid #bfdbfe',
              color: '#1e40af',
              padding: '24px',
              borderRadius: '8px',
              textAlign: 'center'
            }}>
              <p style={{ fontWeight: '500', marginBottom: '8px' }}>No hay señales disponibles</p>
              <p style={{ fontSize: '14px', color: '#3b82f6' }}>
                Las señales se generan automáticamente cuando subes y procesas documentos.
              </p>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '24px', height: '100%' }}>
              {/* Signal Selector */}
              {signals.length > 1 && (
                <div style={{
                  background: '#ffffff',
                  padding: '16px',
                  borderRadius: '8px',
                  border: '1px solid #e2e8f0',
                  boxShadow: '0 1px 3px rgba(0, 0, 0, 0.05)'
                }}>
                  <label style={{
                    display: 'block',
                    fontSize: '14px',
                    fontWeight: '500',
                    color: '#374151',
                    marginBottom: '8px'
                  }}>
                    Seleccionar Señal ({signals.length} disponibles)
                  </label>
                  <select
                    value={selectedSignal?.id || ''}
                    onChange={(e) => {
                      const signal = signals.find(s => s.id === e.target.value)
                      handleSelectSignal(signal)
                    }}
                    style={{
                      width: '100%',
                      padding: '10px 12px',
                      border: '1px solid #d1d5db',
                      borderRadius: '6px',
                      fontSize: '14px',
                      background: '#ffffff',
                      color: '#1a202c',
                      cursor: 'pointer',
                      outline: 'none',
                      transition: 'all 0.2s'
                    }}
                    onFocus={(e) => {
                      e.target.style.borderColor = '#3b82f6'
                      e.target.style.boxShadow = '0 0 0 3px rgba(59, 130, 246, 0.1)'
                    }}
                    onBlur={(e) => {
                      e.target.style.borderColor = '#d1d5db'
                      e.target.style.boxShadow = 'none'
                    }}
                  >
                    {signals.map((signal) => (
                      <option key={signal.id} value={signal.id}>
                        {formatSignalLabel(signal)}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              {/* Info cuando hay una sola señal */}
              {signals.length === 1 && selectedSignal && (
                <div style={{
                  background: '#eff6ff',
                  border: '1px solid #bfdbfe',
                  padding: '12px 16px',
                  borderRadius: '8px',
                  fontSize: '14px',
                  color: '#1e40af'
                }}>
                  Mostrando la única señal disponible
                </div>
              )}

              {/* JSON Viewer */}
              {selectedSignal && (
                <div style={{ flex: 1, minHeight: 0 }}>
                  <SignalJsonViewer 
                    data={selectedSignal} 
                    title={`Señal: ${selectedSignal.tipo_senal || 'Sin tipo'}`}
                  />
                </div>
              )}
            </div>
          )}
        </div>
      </main>

      <style>{`
        @keyframes spin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  )
}

export default SignalsPage

