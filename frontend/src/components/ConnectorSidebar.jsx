import React from 'react'
import { connectorsDocs } from '../data/connectors-docs'

function ConnectorSidebar({ selectedConnectorId, onSelectConnector }) {
  const getStatusBadge = (status) => {
    const statusConfig = {
      'operativo': { color: '#10b981', bg: '#d1fae5', text: 'Operativo' },
      'en desarrollo': { color: '#f59e0b', bg: '#fef3c7', text: 'En desarrollo' },
      'pendiente': { color: '#6b7280', bg: '#f3f4f6', text: 'Pendiente' }
    }
    const config = statusConfig[status] || statusConfig['pendiente']
    return (
      <span style={{
        padding: '4px 12px',
        borderRadius: '12px',
        fontSize: '12px',
        fontWeight: '600',
        color: config.color,
        background: config.bg
      }}>
        {config.text}
      </span>
    )
  }

  return (
    <>
      {/* Temporae Card */}
      <div style={{
        margin: '20px',
        padding: '20px',
        background: '#ffffff',
        borderRadius: '12px',
        border: '1px solid #e2e8f0',
        boxShadow: '0 1px 3px rgba(0, 0, 0, 0.05)'
      }}>
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: '12px'
        }}>
          <img 
            src="http://www.temporae.com/wp-content/uploads/2025/10/cropped-logo_temporae_blue-scaled-1.png"
            alt="Temporae Logo"
            style={{
              width: '32px',
              height: '32px',
              objectFit: 'contain'
            }}
          />
          <div style={{
            fontSize: '16px',
            fontWeight: '700',
            color: '#1a202c'
          }}>
            Temporae
          </div>
        </div>
      </div>

      {/* Connectors List */}
      <div style={{
        flex: 1,
        overflowY: 'auto',
        padding: '0 20px 20px'
      }}>
        <h2 style={{
          fontSize: '14px',
          fontWeight: '600',
          color: '#64748b',
          textTransform: 'uppercase',
          letterSpacing: '0.5px',
          marginBottom: '16px',
          paddingLeft: '4px'
        }}>
          Conectores
        </h2>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
          {connectorsDocs.map((connector) => (
            <button
              key={connector.id}
              onClick={() => onSelectConnector(connector.id)}
              style={{
                padding: '12px 16px',
                borderRadius: '8px',
                border: 'none',
                background: selectedConnectorId === connector.id ? '#f1f5f9' : 'transparent',
                color: selectedConnectorId === connector.id ? '#1a202c' : '#64748b',
                fontSize: '14px',
                fontWeight: selectedConnectorId === connector.id ? '600' : '500',
                textAlign: 'left',
                cursor: 'pointer',
                transition: 'all 0.2s',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '12px'
              }}
              onMouseEnter={(e) => {
                if (selectedConnectorId !== connector.id) {
                  e.currentTarget.style.background = '#f8fafc'
                }
              }}
              onMouseLeave={(e) => {
                if (selectedConnectorId !== connector.id) {
                  e.currentTarget.style.background = 'transparent'
                }
              }}
            >
              <span style={{ flex: 1 }}>{connector.name}</span>
              {getStatusBadge(connector.status)}
            </button>
          ))}
        </div>
      </div>
    </>
  )
}

export default ConnectorSidebar

