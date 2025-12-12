import React, { useState } from 'react'

const SignalJsonViewer = ({ data, title = null }) => {
  const [copied, setCopied] = useState(false)
  const [expandedPaths, setExpandedPaths] = useState(new Set(['root']))

  if (!data) {
    return (
      <div style={{
        background: '#f9fafb',
        border: '1px solid #e5e7eb',
        borderRadius: '8px',
        padding: '16px',
        textAlign: 'center',
        color: '#6b7280'
      }}>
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

  const expandAll = () => {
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
  }

  const collapseAll = () => {
    setExpandedPaths(new Set(['root']))
  }

  const renderValue = (value, path = 'root', level = 0, key = null) => {
    const indent = level * 16
    const isExpanded = expandedPaths.has(path)

    if (value === null) {
      return <span style={{ color: '#9ca3af' }}>null</span>
    }

    if (typeof value === 'string') {
      return <span style={{ color: '#059669' }}>"{value}"</span>
    }

    if (typeof value === 'number') {
      return <span style={{ color: '#2563eb' }}>{value}</span>
    }

    if (typeof value === 'boolean') {
      return <span style={{ color: '#9333ea' }}>{value ? 'true' : 'false'}</span>
    }

    if (Array.isArray(value)) {
      return (
        <div>
          <button
            onClick={() => togglePath(path)}
            style={{
              background: 'transparent',
              border: 'none',
              color: '#6b7280',
              cursor: 'pointer',
              padding: '2px 4px',
              marginLeft: `${indent}px`,
              fontSize: '12px',
              fontFamily: 'monospace'
            }}
            onMouseEnter={(e) => {
              e.target.style.color = '#1f2937'
            }}
            onMouseLeave={(e) => {
              e.target.style.color = '#6b7280'
            }}
          >
            {isExpanded ? '▼' : '▶'} [
          </button>
          {isExpanded && (
            <div style={{ marginLeft: `${indent + 16}px` }}>
              {value.map((item, index) => (
                <div key={index} style={{ marginTop: '4px' }}>
                  {renderValue(item, `${path}[${index}]`, level + 1, index)}
                  {index < value.length - 1 && <span style={{ color: '#9ca3af' }}>,</span>}
                </div>
              ))}
              <span style={{ marginLeft: `${indent}px`, color: '#6b7280' }}>]</span>
            </div>
          )}
          {!isExpanded && (
            <span style={{ color: '#9ca3af', marginLeft: '4px' }}>
              ... {value.length} items]
            </span>
          )}
        </div>
      )
    }

    if (typeof value === 'object') {
      const keys = Object.keys(value)
      return (
        <div>
          <button
            onClick={() => togglePath(path)}
            style={{
              background: 'transparent',
              border: 'none',
              color: '#6b7280',
              cursor: 'pointer',
              padding: '2px 4px',
              marginLeft: `${indent}px`,
              fontSize: '12px',
              fontFamily: 'monospace'
            }}
            onMouseEnter={(e) => {
              e.target.style.color = '#1f2937'
            }}
            onMouseLeave={(e) => {
              e.target.style.color = '#6b7280'
            }}
          >
            {isExpanded ? '▼' : '▶'} {'{'}
          </button>
          {isExpanded && (
            <div style={{ marginLeft: `${indent + 16}px` }}>
              {keys.map((k, index) => (
                <div key={k} style={{ marginTop: '4px' }}>
                  <span style={{ color: '#9333ea' }}>"{k}"</span>
                  <span style={{ color: '#6b7280' }}>: </span>
                  {renderValue(value[k], `${path}.${k}`, level + 1, k)}
                  {index < keys.length - 1 && <span style={{ color: '#9ca3af' }}>,</span>}
                </div>
              ))}
              <span style={{ marginLeft: `${indent}px`, color: '#6b7280' }}>{'}'}</span>
            </div>
          )}
          {!isExpanded && (
            <span style={{ color: '#9ca3af', marginLeft: '4px' }}>
              ... {keys.length} keys{'}'}
            </span>
          )}
        </div>
      )
    }

    return <span>{String(value)}</span>
  }

  return (
    <div style={{
      background: '#ffffff',
      border: '1px solid #e5e7eb',
      borderRadius: '8px',
      overflow: 'hidden',
      boxShadow: '0 1px 3px rgba(0, 0, 0, 0.05)'
    }}>
      {/* Header con título y botones */}
      <div style={{
        background: '#f9fafb',
        padding: '12px 16px',
        borderBottom: '1px solid #e5e7eb',
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center'
      }}>
        <div>
          {title && (
            <h3 style={{
              fontSize: '14px',
              fontWeight: '500',
              color: '#374151',
              margin: 0
            }}>
              {title}
            </h3>
          )}
        </div>
        <div style={{ display: 'flex', gap: '8px' }}>
          <button
            onClick={expandAll}
            style={{
              padding: '6px 12px',
              fontSize: '12px',
              fontWeight: '500',
              color: '#374151',
              background: '#ffffff',
              border: '1px solid #d1d5db',
              borderRadius: '6px',
              cursor: 'pointer',
              transition: 'all 0.2s'
            }}
            onMouseEnter={(e) => {
              e.target.style.background = '#f3f4f6'
              e.target.style.borderColor = '#9ca3af'
            }}
            onMouseLeave={(e) => {
              e.target.style.background = '#ffffff'
              e.target.style.borderColor = '#d1d5db'
            }}
          >
            Expandir Todo
          </button>
          <button
            onClick={collapseAll}
            style={{
              padding: '6px 12px',
              fontSize: '12px',
              fontWeight: '500',
              color: '#374151',
              background: '#ffffff',
              border: '1px solid #d1d5db',
              borderRadius: '6px',
              cursor: 'pointer',
              transition: 'all 0.2s'
            }}
            onMouseEnter={(e) => {
              e.target.style.background = '#f3f4f6'
              e.target.style.borderColor = '#9ca3af'
            }}
            onMouseLeave={(e) => {
              e.target.style.background = '#ffffff'
              e.target.style.borderColor = '#d1d5db'
            }}
          >
            Colapsar Todo
          </button>
          <button
            onClick={handleCopy}
            style={{
              padding: '6px 12px',
              fontSize: '12px',
              fontWeight: '500',
              color: '#374151',
              background: '#ffffff',
              border: '1px solid #d1d5db',
              borderRadius: '6px',
              cursor: 'pointer',
              transition: 'all 0.2s'
            }}
            onMouseEnter={(e) => {
              e.target.style.background = '#f3f4f6'
              e.target.style.borderColor = '#9ca3af'
            }}
            onMouseLeave={(e) => {
              e.target.style.background = '#ffffff'
              e.target.style.borderColor = '#d1d5db'
            }}
          >
            {copied ? '✓ Copiado' : 'Copiar JSON'}
          </button>
          <button
            onClick={handleDownload}
            style={{
              padding: '6px 12px',
              fontSize: '12px',
              fontWeight: '500',
              color: '#374151',
              background: '#ffffff',
              border: '1px solid #d1d5db',
              borderRadius: '6px',
              cursor: 'pointer',
              transition: 'all 0.2s'
            }}
            onMouseEnter={(e) => {
              e.target.style.background = '#f3f4f6'
              e.target.style.borderColor = '#9ca3af'
            }}
            onMouseLeave={(e) => {
              e.target.style.background = '#ffffff'
              e.target.style.borderColor = '#d1d5db'
            }}
          >
            Descargar JSON
          </button>
        </div>
      </div>

      {/* JSON Viewer */}
      <div style={{
        padding: '16px',
        background: '#f9fafb',
        overflow: 'auto',
        maxHeight: 'calc(100vh - 200px)'
      }}>
        <div style={{
          fontFamily: 'monospace',
          fontSize: '13px',
          lineHeight: '1.6',
          color: '#1f2937'
        }}>
          {renderValue(data)}
        </div>
      </div>
    </div>
  )
}

export default SignalJsonViewer
