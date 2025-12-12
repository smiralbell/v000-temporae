import React from 'react'

const SignalModal = ({ signal, onClose }) => {
  if (!signal) return null

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-xl max-w-4xl w-full mx-4 max-h-[90vh] overflow-hidden flex flex-col">
        <div className="px-6 py-4 border-b border-gray-200 flex justify-between items-center">
          <h2 className="text-xl font-semibold text-gray-900">
            Detalles de la Señal
          </h2>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-600"
          >
            <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        
        <div className="px-6 py-4 overflow-y-auto flex-1">
          <div className="space-y-4">
            <div>
              <h3 className="text-sm font-medium text-gray-500 mb-1">ID</h3>
              <p className="text-sm text-gray-900 font-mono">{signal.id}</p>
            </div>
            
            <div>
              <h3 className="text-sm font-medium text-gray-500 mb-1">Tipo de Señal</h3>
              <p className="text-sm text-gray-900">{signal.tipo_senal}</p>
            </div>
            
            <div>
              <h3 className="text-sm font-medium text-gray-500 mb-1">Contenido</h3>
              <pre className="bg-gray-50 p-4 rounded text-xs overflow-x-auto">
                {JSON.stringify(signal.contenido, null, 2)}
              </pre>
            </div>
            
            <div>
              <h3 className="text-sm font-medium text-gray-500 mb-1">Metadata</h3>
              <pre className="bg-gray-50 p-4 rounded text-xs overflow-x-auto">
                {JSON.stringify(signal.metadata, null, 2)}
              </pre>
            </div>
            
            <div>
              <h3 className="text-sm font-medium text-gray-500 mb-1">JSON Completo</h3>
              <pre className="bg-gray-50 p-4 rounded text-xs overflow-x-auto max-h-96">
                {JSON.stringify(signal, null, 2)}
              </pre>
            </div>
          </div>
        </div>
        
        <div className="px-6 py-4 border-t border-gray-200 flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 bg-gray-200 text-gray-800 rounded hover:bg-gray-300"
          >
            Cerrar
          </button>
        </div>
      </div>
    </div>
  )
}

export default SignalModal

