import React from 'react'

const SignalsSidebar = ({ signalTypes, selectedType, onSelectType, onBack }) => {
  return (
    <aside style={{
      width: '260px',
      background: '#1E242E',
      display: 'flex',
      flexDirection: 'column',
      borderRight: '1px solid #2d3748',
      transition: 'transform 0.3s ease',
      height: '100vh',
      overflowY: 'auto'
    }}>
      {/* Header */}
      <div style={{
        padding: '20px',
        borderBottom: '1px solid #2d3748',
        display: 'flex',
        gap: '8px',
        alignItems: 'center'
      }}>
        <button
          onClick={onBack}
          style={{
            flex: 1,
            padding: '10px 16px',
            background: '#2d3748',
            border: '1px solid #374151',
            borderRadius: '8px',
            cursor: 'pointer',
            fontSize: '14px',
            fontWeight: '500',
            color: '#e2e8f0',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '6px',
            transition: 'all 0.2s'
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.background = '#374151'
            e.currentTarget.style.borderColor = '#4b5563'
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.background = '#2d3748'
            e.currentTarget.style.borderColor = '#374151'
          }}
        >
          <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" d="M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6" />
          </svg>
          Home
        </button>
      </div>

      {/* Temporae Card */}
      <div style={{
        margin: '20px',
        padding: '20px',
        background: '#2d3748',
        borderRadius: '12px',
        border: '1px solid #374151'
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
            color: '#ffffff'
          }}>
            Temporae
          </div>
        </div>
      </div>

      {/* Signal Types List */}
      <div style={{
        flex: 1,
        overflowY: 'auto',
        padding: '0 20px 20px'
      }}>
        <div style={{
          fontSize: '12px',
          color: '#94a3b8',
          marginBottom: '12px',
          textTransform: 'uppercase',
          letterSpacing: '0.5px',
          fontWeight: '600',
          paddingLeft: '4px'
        }}>
          Tipos de Señales
        </div>
        
        {signalTypes.map((type) => (
          <div
            key={type.id}
            onClick={() => onSelectType(type.id)}
            style={{
              padding: '12px',
              marginBottom: '8px',
              borderRadius: '8px',
              cursor: 'pointer',
              background: selectedType === type.id ? '#3b82f6' : 'transparent',
              transition: 'all 0.2s',
              border: selectedType === type.id ? '1px solid #3b82f6' : '1px solid transparent'
            }}
            onMouseEnter={(e) => {
              if (selectedType !== type.id) {
                e.currentTarget.style.background = '#2d3748'
                e.currentTarget.style.borderColor = '#374151'
              }
            }}
            onMouseLeave={(e) => {
              if (selectedType !== type.id) {
                e.currentTarget.style.background = 'transparent'
                e.currentTarget.style.borderColor = 'transparent'
              }
            }}
          >
            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: '10px'
            }}>
              <div style={{
                width: '6px',
                height: '6px',
                borderRadius: '50%',
                background: selectedType === type.id ? '#ffffff' : (type.status === 'active' ? '#10b981' : '#94a3b8')
              }}></div>
              <div style={{ flex: 1 }}>
                <div style={{
                  fontSize: '14px',
                  fontWeight: '500',
                  color: selectedType === type.id ? '#ffffff' : '#e2e8f0',
                  marginBottom: '4px'
                }}>
                  {type.label}
                </div>
                {type.count !== undefined && (
                  <div style={{
                    fontSize: '12px',
                    color: selectedType === type.id ? '#bfdbfe' : '#94a3b8'
                  }}>
                    {type.count} señales
                  </div>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>
    </aside>
  )
}

export default SignalsSidebar

