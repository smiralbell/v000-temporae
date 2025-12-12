import React, { useState } from 'react'

/**
 * Componente para visualizar JSON con capacidad de colapsar/expandir niveles
 * @param {Object} data - Datos JSON a mostrar
 * @param {string} title - Título opcional
 */
const SignalJsonViewerCollapsible = ({ data, title = null }) => {
  const [copied, setCopied] = useState(false)
  const [expandedPaths, setExpandedPaths] = useState(new Set(['root']))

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

  const togglePath = (path) => {
    const newExpanded = new Set(expandedPaths)
    if (newExpanded.has(path)) {
      newExpanded.delete(path)
    } else {
      newExpanded.add(path)
    }
    setExpandedPaths(newExpanded)
  }

  const renderValue = (value, path = 'root', level = 0) => {
    const indent = level * 20
    const isExpanded = expandedPaths.has(path)

    if (value === null) {
      return <span className="text-gray-500">null</span>
    }

    if (typeof value === 'string') {
      return <span className="text-green-700">"{value}"</span>
    }

    if (typeof value === 'number') {
      return <span className="text-blue-600">{value}</span>
    }

    if (typeof value === 'boolean') {
      return <span className="text-purple-600">{value ? 'true' : 'false'}</span>
    }

    if (Array.isArray(value)) {
      return (
        <div>
          <button
            onClick={() => togglePath(path)}
            className="text-gray-600 hover:text-gray-800 focus:outline-none"
            style={{ marginLeft: `${indent}px` }}
          >
            {isExpanded ? '▼' : '▶'} [
          </button>
          {isExpanded && (
            <div style={{ marginLeft: `${indent + 20}px` }}>
              {value.map((item, index) => (
                <div key={index} className="my-1">
                  {renderValue(item, `${path}[${index}]`, level + 1)}
                  {index < value.length - 1 && <span className="text-gray-400">,</span>}
                </div>
              ))}
              <span style={{ marginLeft: `${indent}px` }}>]</span>
            </div>
          )}
          {!isExpanded && <span className="text-gray-400">... {value.length} items]</span>}
        </div>
      )
    }

    if (typeof value === 'object') {
      const keys = Object.keys(value)
      return (
        <div>
          <button
            onClick={() => togglePath(path)}
            className="text-gray-600 hover:text-gray-800 focus:outline-none"
            style={{ marginLeft: `${indent}px` }}
          >
            {isExpanded ? '▼' : '▶'} {'{'}
          </button>
          {isExpanded && (
            <div style={{ marginLeft: `${indent + 20}px` }}>
              {keys.map((key, index) => (
                <div key={key} className="my-1">
                  <span className="text-purple-700">"{key}"</span>
                  <span className="text-gray-600">: </span>
                  {renderValue(value[key], `${path}.${key}`, level + 1)}
                  {index < keys.length - 1 && <span className="text-gray-400">,</span>}
                </div>
              ))}
              <span style={{ marginLeft: `${indent}px` }}>{'}'}</span>
            </div>
          )}
          {!isExpanded && <span className="text-gray-400">... {keys.length} keys{'}'}</span>}
        </div>
      )
    }

    return <span>{String(value)}</span>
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
            onClick={() => {
              // Expandir todo
              const allPaths = new Set()
              const collectPaths = (obj, path = 'root') => {
                allPaths.add(path)
                if (typeof obj === 'object' && obj !== null) {
                  if (Array.isArray(obj)) {
                    obj.forEach((item, index) => collectPaths(item, `${path}[${index}]`))
                  } else {
                    Object.keys(obj).forEach(key => collectPaths(obj[key], `${path}.${key}`))
                  }
                }
              }
              collectPaths(data)
              setExpandedPaths(allPaths)
            }}
            className="px-3 py-1.5 text-xs font-medium text-gray-700 bg-white border border-gray-300 rounded hover:bg-gray-50"
          >
            Expandir Todo
          </button>
          <button
            onClick={() => setExpandedPaths(new Set(['root']))}
            className="px-3 py-1.5 text-xs font-medium text-gray-700 bg-white border border-gray-300 rounded hover:bg-gray-50"
          >
            Colapsar Todo
          </button>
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

      {/* JSON Viewer Colapsable */}
      <div className="p-4 bg-gray-50 overflow-auto max-h-[70vh]">
        <div className="text-sm font-mono text-gray-800 leading-relaxed">
          {renderValue(data)}
        </div>
      </div>
    </div>
  )
}

export default SignalJsonViewerCollapsible

