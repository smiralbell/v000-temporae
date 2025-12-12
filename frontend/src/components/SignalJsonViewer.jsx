import React, { useState } from 'react'

/**
 * Componente para visualizar JSON de forma clara y legible
 * @param {Object} data - Datos JSON a mostrar
 * @param {string} title - Título opcional
 */
const SignalJsonViewer = ({ data, title = null }) => {
  const [copied, setCopied] = useState(false)

  if (!data) {
    return (
      <div className="bg-gray-50 border border-gray-200 rounded-lg p-4 text-center text-gray-500">
        No hay datos para mostrar
      </div>
    )
  }

  const jsonString = JSON.stringify(data, null, 2)

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(jsonString)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch (err) {
      console.error('Error copiando al portapapeles:', err)
    }
  }

  const handleDownload = () => {
    const blob = new Blob([jsonString], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `signal-${data.id || 'data'}-${Date.now()}.json`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  return (
    <div className="bg-white border border-gray-200 rounded-lg overflow-hidden">
      {/* Header con título y botones */}
      <div className="bg-gray-50 px-4 py-3 border-b border-gray-200 flex justify-between items-center">
        <div>
          {title && (
            <h3 className="text-sm font-medium text-gray-700">{title}</h3>
          )}
        </div>
        <div className="flex gap-2">
          <button
            onClick={handleCopy}
            className="px-3 py-1.5 text-xs font-medium text-gray-700 bg-white border border-gray-300 rounded hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {copied ? '✓ Copiado' : 'Copiar JSON'}
          </button>
          <button
            onClick={handleDownload}
            className="px-3 py-1.5 text-xs font-medium text-gray-700 bg-white border border-gray-300 rounded hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            Descargar JSON
          </button>
        </div>
      </div>

      {/* JSON Viewer */}
      <div className="p-4 bg-gray-50 overflow-auto">
        <pre className="text-sm font-mono text-gray-800 leading-relaxed whitespace-pre-wrap break-words">
          {jsonString}
        </pre>
      </div>
    </div>
  )
}

export default SignalJsonViewer

