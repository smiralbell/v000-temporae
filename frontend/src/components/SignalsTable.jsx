import React, { useState } from 'react'
import SignalModal from './SignalModal'

const SignalsTable = ({ signals, loading, onLoadMore, hasMore }) => {
  const [selectedSignal, setSelectedSignal] = useState(null)
  const [showModal, setShowModal] = useState(false)

  const handleViewJSON = (signal) => {
    setSelectedSignal(signal)
    setShowModal(true)
  }

  const getCriticidadColor = (criticidad) => {
    switch (criticidad) {
      case 'alta':
        return 'bg-red-100 text-red-800'
      case 'media':
        return 'bg-yellow-100 text-yellow-800'
      case 'baja':
        return 'bg-green-100 text-green-800'
      default:
        return 'bg-gray-100 text-gray-800'
    }
  }

  const getResumen = (contenido) => {
    if (!contenido || typeof contenido !== 'object') {
      return 'Sin contenido'
    }
    
    // Obtener el primer campo con valor
    const firstKey = Object.keys(contenido)[0]
    if (firstKey) {
      const value = contenido[firstKey]
      if (typeof value === 'string') {
        return value.length > 100 ? value.substring(0, 100) + '...' : value
      }
      return String(value)
    }
    
    return 'Sin resumen'
  }

  const formatTimestamp = (timestamp) => {
    if (!timestamp) return 'N/A'
    try {
      const date = new Date(timestamp)
      return date.toLocaleString('es-ES', {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
      })
    } catch {
      return timestamp
    }
  }

  if (loading && signals.length === 0) {
    return (
      <div className="flex justify-center items-center py-12">
        <div className="text-gray-500">Cargando señales...</div>
      </div>
    )
  }

  if (signals.length === 0) {
    return (
      <div className="text-center py-12 text-gray-500">
        No hay señales disponibles
      </div>
    )
  }

  return (
    <>
      <div className="overflow-x-auto">
        <table className="min-w-full bg-white border border-gray-200">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                Timestamp
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                Tipo
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                Resumen
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                Criticidad
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                Fuente
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                Acciones
              </th>
            </tr>
          </thead>
          <tbody className="bg-white divide-y divide-gray-200">
            {signals.map((signal) => (
              <tr key={signal.id} className="hover:bg-gray-50">
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-900">
                  {formatTimestamp(signal.timestamp)}
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900">
                  {signal.tipo_senal}
                </td>
                <td className="px-6 py-4 text-sm text-gray-500 max-w-md truncate">
                  {getResumen(signal.contenido)}
                </td>
                <td className="px-6 py-4 whitespace-nowrap">
                  <span className={`px-2 py-1 text-xs font-semibold rounded-full ${getCriticidadColor(signal.metadata?.criticidad || 'baja')}`}>
                    {signal.metadata?.criticidad || 'baja'}
                  </span>
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500">
                  {signal.metadata?.fuente || 'chunk'}
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm font-medium">
                  <button
                    onClick={() => handleViewJSON(signal)}
                    className="text-blue-600 hover:text-blue-900"
                  >
                    Ver JSON
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {hasMore && (
        <div className="mt-4 text-center">
          <button
            onClick={onLoadMore}
            disabled={loading}
            className="px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? 'Cargando...' : 'Cargar más'}
          </button>
        </div>
      )}

      {showModal && selectedSignal && (
        <SignalModal
          signal={selectedSignal}
          onClose={() => {
            setShowModal(false)
            setSelectedSignal(null)
          }}
        />
      )}
    </>
  )
}

export default SignalsTable

