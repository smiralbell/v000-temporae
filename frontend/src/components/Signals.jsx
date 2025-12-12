import React, { useState, useEffect } from 'react'
import axios from 'axios'
import SignalJsonViewer from './SignalJsonViewer'

const Signals = () => {
  const [signals, setSignals] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [selectedSignalId, setSelectedSignalId] = useState(null)
  const [filters, setFilters] = useState({
    tipo_senal: '',
    criticidad: ''
  })
  const [pagination, setPagination] = useState({
    limit: 100,
    offset: 0,
    total: 0,
    has_more: false
  })

  /**
   * Fetch signals from the backend API.
   * 
   * Expected response format from backend:
   * {
   *   "signals": [
   *     {
   *       "id": "uuid",
   *       "tipo_senal": "string",
   *       "contenido": { ... },
   *       "metadata": {
   *         "timestamp": "ISO datetime",
   *         "fuente": "chunk",
   *         "document_id": "uuid",
   *         "chunk_id": "uuid",
   *         "criticidad": "baja|media|alta",
   *         "area": "string|null",
   *         "persona": "string|null"
   *       },
   *       "timestamp": "ISO datetime"
   *     }
   *   ],
   *   "pagination": {
   *     "total": 0,
   *     "limit": 100,
   *     "offset": 0,
   *     "has_more": false
   *   }
   * }
   */
  const fetchSignals = async (reset = false) => {
    try {
      setLoading(true)
      setError(null)

      const offset = reset ? 0 : pagination.offset
      const params = {
        limit: pagination.limit,
        offset: offset
      }

      if (filters.tipo_senal) {
        params.tipo_senal = filters.tipo_senal
      }
      if (filters.criticidad) {
        params.criticidad = filters.criticidad
      }

      console.log('[Signals] Fetching signals with params:', params)
      const response = await axios.get('/api/signals', { params })
      console.log('[Signals] Response received:', response.status, response.data)
      
      // Validar estructura de respuesta
      if (!response.data) {
        throw new Error('Respuesta vacía del servidor')
      }
      
      // El backend devuelve { signals: [...], pagination: {...} }
      const signalsData = response.data.signals || []
      const paginationData = response.data.pagination || {
        total: 0,
        limit: pagination.limit,
        offset: offset,
        has_more: false
      }
      
      if (!Array.isArray(signalsData)) {
        console.error('[Signals] signals no es un array:', signalsData)
        throw new Error('Formato de respuesta inválido: signals debe ser un array')
      }
      
      if (reset) {
        setSignals(signalsData)
        // Seleccionar la primera señal automáticamente si hay señales
        if (signalsData.length > 0) {
          setSelectedSignalId(signalsData[0].id)
        } else {
          setSelectedSignalId(null)
        }
      } else {
        setSignals(prev => [...prev, ...signalsData])
      }
      
      setPagination(paginationData)
    } catch (err) {
      console.error('[Signals] Error fetching signals:', err)
      
      // Manejo robusto de errores
      if (err.response) {
        // Error de respuesta HTTP (4xx, 5xx)
        if (err.response.status === 404) {
          setError('El endpoint de señales no está disponible. Verifica que el backend esté corriendo.')
        } else if (err.response.status === 401) {
          setError('No autorizado. Por favor, inicia sesión nuevamente.')
        } else if (err.response.status >= 500) {
          setError('Error del servidor. Por favor, intenta más tarde.')
        } else {
          setError(err.response?.data?.error || err.response?.data?.detail || `Error ${err.response.status}: ${err.response.statusText}`)
        }
      } else if (err.request) {
        // Error de red (sin respuesta)
        setError('No se ha podido conectar con el servidor. Verifica que el backend esté corriendo en http://localhost:8000')
      } else {
        // Error de configuración
        setError(err.message || 'Error desconocido al cargar señales')
      }
      
      // En caso de error, resetear señales y paginación
      if (reset) {
        setSignals([])
        setSelectedSignalId(null)
        setPagination(prev => ({ ...prev, total: 0, has_more: false }))
      }
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchSignals(true)
  }, [filters.tipo_senal, filters.criticidad])

  const handleLoadMore = () => {
    if (!loading && pagination.has_more) {
      setPagination(prev => ({
        ...prev,
        offset: prev.offset + prev.limit
      }))
      fetchSignals(false)
    }
  }

  const handleFilterChange = (field, value) => {
    setFilters(prev => ({
      ...prev,
      [field]: value
    }))
    setPagination(prev => ({
      ...prev,
      offset: 0
    }))
  }

  const selectedSignal = signals.find(s => s.id === selectedSignalId)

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
    <div className="container mx-auto px-4 py-8">
      <div className="mb-6">
        <h1 className="text-3xl font-bold text-gray-900 mb-2">Señales</h1>
        <p className="text-gray-600">
          Señales relevantes extraídas automáticamente de los documentos procesados
        </p>
      </div>

      {/* Filtros */}
      <div className="bg-white p-4 rounded-lg shadow mb-6">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Tipo de Señal
            </label>
            <input
              type="text"
              value={filters.tipo_senal}
              onChange={(e) => handleFilterChange('tipo_senal', e.target.value)}
              placeholder="Filtrar por tipo..."
              className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
            />
          </div>
          
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Criticidad
            </label>
            <select
              value={filters.criticidad}
              onChange={(e) => handleFilterChange('criticidad', e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              <option value="">Todas</option>
              <option value="alta">Alta</option>
              <option value="media">Media</option>
              <option value="baja">Baja</option>
            </select>
          </div>
          
          <div className="flex items-end">
            <button
              onClick={() => {
                setFilters({ tipo_senal: '', criticidad: '' })
                setPagination(prev => ({ ...prev, offset: 0 }))
              }}
              className="w-full px-4 py-2 bg-gray-200 text-gray-800 rounded hover:bg-gray-300"
            >
              Limpiar Filtros
            </button>
          </div>
        </div>
      </div>

      {/* Estadísticas */}
      <div className="mb-4 text-sm text-gray-600">
        Total: {pagination.total} señales
        {filters.tipo_senal && ` | Filtro tipo: ${filters.tipo_senal}`}
        {filters.criticidad && ` | Filtro criticidad: ${filters.criticidad}`}
      </div>

      {/* Estados de carga y error */}
      {loading && signals.length === 0 ? (
        <div className="flex justify-center items-center py-12">
          <div className="text-center">
            <div className="inline-block animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600 mb-4"></div>
            <p className="text-gray-500">Cargando señales...</p>
          </div>
        </div>
      ) : error ? (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded">
          <div className="flex items-start">
            <svg className="w-5 h-5 mr-2 mt-0.5" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
            </svg>
            <div>
              <strong>Error:</strong> {error}
            </div>
          </div>
        </div>
      ) : signals.length === 0 ? (
        <div className="bg-blue-50 border border-blue-200 text-blue-700 px-4 py-3 rounded text-center">
          <p className="font-medium">No hay señales todavía</p>
          <p className="text-sm mt-1">Las señales se generan automáticamente cuando subes y procesas documentos.</p>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Selector de señales */}
          <div className="bg-white p-4 rounded-lg shadow">
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Seleccionar Señal
            </label>
            <select
              value={selectedSignalId || ''}
              onChange={(e) => setSelectedSignalId(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              {signals.map((signal) => (
                <option key={signal.id} value={signal.id}>
                  {formatSignalLabel(signal)}
                </option>
              ))}
            </select>
          </div>

          {/* JSON Viewer */}
          {selectedSignal && (
            <SignalJsonViewer 
              data={selectedSignal} 
              title={`Señal: ${selectedSignal.tipo_senal || 'Sin tipo'}`}
            />
          )}

          {/* Botón cargar más */}
          {pagination.has_more && (
            <div className="text-center">
              <button
                onClick={handleLoadMore}
                disabled={loading}
                className="px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50"
              >
                {loading ? 'Cargando...' : 'Cargar más señales'}
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export default Signals
