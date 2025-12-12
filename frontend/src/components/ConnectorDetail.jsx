import React from 'react'

function ConnectorDetail({ connector }) {
  if (!connector) {
    return (
      <div style={{
        flex: 1,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '40px',
        textAlign: 'center',
        background: '#ffffff'
      }}>
        <svg width="64" height="64" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24" style={{ margin: '0 auto 24px', color: '#94a3b8' }}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
        </svg>
        <h3 style={{
          fontSize: '20px',
          fontWeight: '600',
          color: '#1a202c',
          marginBottom: '8px'
        }}>
          Selecciona un conector
        </h3>
        <p style={{
          fontSize: '14px',
          color: '#64748b'
        }}>
          Elige un conector de la lista para ver su documentación completa
        </p>
      </div>
    )
  }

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
    <main style={{
      flex: 1,
      display: 'flex',
      flexDirection: 'column',
      background: '#ffffff',
      overflowY: 'auto'
    }}>
      {/* Content */}
      <div style={{
        flex: 1,
        padding: '40px',
        maxWidth: '900px',
        margin: '0 auto',
        width: '100%'
      }}>
        {/* Header */}
        <div style={{ marginBottom: '32px', paddingBottom: '24px', borderBottom: '1px solid #e2e8f0' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '16px', marginBottom: '16px' }}>
            <h1 style={{
              fontSize: '32px',
              fontWeight: '700',
              color: '#1a202c'
            }}>
              {connector.name}
            </h1>
            {getStatusBadge(connector.status)}
          </div>
          <p style={{
            fontSize: '16px',
            color: '#64748b',
            lineHeight: '1.6',
            marginBottom: '16px'
          }}>
            {connector.description}
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '16px', fontSize: '14px', color: '#64748b' }}>
            <span><strong>Proveedor:</strong> {connector.provider}</span>
            <span><strong>API:</strong> {connector.api}</span>
            <a
              href={connector.docsUrl}
              target="_blank"
              rel="noopener noreferrer"
              style={{
                color: '#3b82f6',
                textDecoration: 'none'
              }}
              onMouseEnter={(e) => e.currentTarget.style.textDecoration = 'underline'}
              onMouseLeave={(e) => e.currentTarget.style.textDecoration = 'none'}
            >
              📖 Documentación oficial →
            </a>
          </div>
        </div>

        {/* Pasos de Configuración */}
        <section style={{ marginBottom: '32px' }}>
          <h2 style={{
            fontSize: '20px',
            fontWeight: '600',
            color: '#1a202c',
            marginBottom: '16px'
          }}>
            Pasos de Configuración
          </h2>
          <div style={{
            background: '#f8fafc',
            border: '1px solid #e2e8f0',
            borderRadius: '8px',
            padding: '20px'
          }}>
            <ol style={{
              margin: '0',
              paddingLeft: '24px',
              color: '#475569',
              lineHeight: '1.8'
            }}>
              {connector.steps.map((step, idx) => (
                <li key={idx} style={{ marginBottom: '8px' }}>{step}</li>
              ))}
            </ol>
            <div style={{ marginTop: '20px' }}>
              <a
                href={connector.setupUrl}
                target="_blank"
                rel="noopener noreferrer"
                style={{
                  display: 'inline-block',
                  padding: '10px 20px',
                  background: '#1a202c',
                  color: '#ffffff',
                  borderRadius: '8px',
                  textDecoration: 'none',
                  fontSize: '14px',
                  fontWeight: '500'
                }}
                onMouseEnter={(e) => e.currentTarget.style.background = '#2d3748'}
                onMouseLeave={(e) => e.currentTarget.style.background = '#1a202c'}
              >
                Ir a configuración →
              </a>
            </div>
          </div>
        </section>

        {/* Scopes Necesarios */}
        {connector.scopes && connector.scopes.length > 0 && (
          <section style={{ marginBottom: '32px' }}>
            <h2 style={{
              fontSize: '20px',
              fontWeight: '600',
              color: '#1a202c',
              marginBottom: '16px'
            }}>
              Scopes Necesarios
            </h2>
            <div style={{
              background: '#f8fafc',
              border: '1px solid #e2e8f0',
              borderRadius: '8px',
              padding: '20px'
            }}>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                {connector.scopes.map((scope, idx) => (
                  <code key={idx} style={{
                    padding: '6px 12px',
                    background: '#ffffff',
                    border: '1px solid #e2e8f0',
                    borderRadius: '6px',
                    fontSize: '13px',
                    color: '#1a202c',
                    fontFamily: 'monospace'
                  }}>
                    {scope}
                  </code>
                ))}
              </div>
              {connector.redirectUri && connector.redirectUri !== 'N/A (usa API keys)' && connector.redirectUri !== 'N/A (usa API token)' && (
                <div style={{ marginTop: '16px' }}>
                  <strong style={{ color: '#1a202c', display: 'block', marginBottom: '8px' }}>
                    Redirect URI:
                  </strong>
                  <code style={{
                    padding: '6px 12px',
                    background: '#ffffff',
                    border: '1px solid #e2e8f0',
                    borderRadius: '6px',
                    fontSize: '13px',
                    color: '#1a202c',
                    display: 'inline-block',
                    fontFamily: 'monospace'
                  }}>
                    {connector.redirectUri}
                  </code>
                </div>
              )}
            </div>
          </section>
        )}

        {/* Cómo Conectar */}
        <section style={{ marginBottom: '32px' }}>
          <h2 style={{
            fontSize: '20px',
            fontWeight: '600',
            color: '#1a202c',
            marginBottom: '16px'
          }}>
            Cómo Conectar
          </h2>
          <div style={{
            background: '#f8fafc',
            border: '1px solid #e2e8f0',
            borderRadius: '8px',
            padding: '20px'
          }}>
            <p style={{
              color: '#475569',
              lineHeight: '1.6',
              marginBottom: '16px'
            }}>
              Una vez configuradas las credenciales OAuth2 (o API keys según el caso), puedes conectar el conector desde el panel de administración.
            </p>
            <div style={{
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: '6px',
              padding: '16px',
              fontSize: '13px',
              color: '#1a202c',
              fontFamily: 'monospace'
            }}>
              {`1. Ir a "Configure Connections" en el menú
2. Seleccionar "${connector.name}"
3. Completar los campos de configuración
4. Hacer clic en "Conectar"
5. Autorizar en la ventana OAuth (si aplica)`}
            </div>
          </div>
        </section>

        {/* Cómo Usarlo */}
        <section style={{ marginBottom: '32px' }}>
          <h2 style={{
            fontSize: '20px',
            fontWeight: '600',
            color: '#1a202c',
            marginBottom: '16px'
          }}>
            Cómo Usarlo
          </h2>
          <div style={{
            background: '#f8fafc',
            border: '1px solid #e2e8f0',
            borderRadius: '8px',
            padding: '20px'
          }}>
            <p style={{
              color: '#475569',
              lineHeight: '1.6',
              marginBottom: '16px'
            }}>
              Una vez conectado, el conector sincronizará automáticamente el contenido según la configuración establecida.
            </p>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '16px' }}>
              <div>
                <strong style={{ color: '#1a202c', display: 'block', marginBottom: '4px' }}>
                  Full Sync:
                </strong>
                <span style={{ color: '#475569', fontSize: '14px' }}>{connector.sync.full}</span>
              </div>
              <div>
                <strong style={{ color: '#1a202c', display: 'block', marginBottom: '4px' }}>
                  Incremental:
                </strong>
                <span style={{ color: '#475569', fontSize: '14px' }}>{connector.sync.incremental}</span>
              </div>
              <div>
                <strong style={{ color: '#1a202c', display: 'block', marginBottom: '4px' }}>
                  Frecuencia:
                </strong>
                <span style={{ color: '#475569', fontSize: '14px' }}>{connector.sync.frequency}</span>
              </div>
            </div>
          </div>
        </section>

        {/* Variables de Entorno */}
        {connector.envVars && connector.envVars.length > 0 && (
          <section style={{ marginBottom: '32px' }}>
            <h2 style={{
              fontSize: '20px',
              fontWeight: '600',
              color: '#1a202c',
              marginBottom: '16px'
            }}>
              Variables de Entorno
            </h2>
            <div style={{
              background: '#f8fafc',
              border: '1px solid #e2e8f0',
              borderRadius: '8px',
              padding: '20px'
            }}>
              <pre style={{
                background: '#ffffff',
                border: '1px solid #e2e8f0',
                borderRadius: '6px',
                padding: '16px',
                overflow: 'auto',
                fontSize: '13px',
                color: '#1a202c',
                margin: 0,
                fontFamily: 'monospace'
              }}>
                {connector.envVars.map(envVar => `${envVar}=tu_valor_aqui`).join('\n')}
              </pre>
            </div>
          </section>
        )}

        {/* Ejemplos */}
        {connector.examples && connector.examples.length > 0 && (
          <section style={{ marginBottom: '32px' }}>
            <h2 style={{
              fontSize: '20px',
              fontWeight: '600',
              color: '#1a202c',
              marginBottom: '16px'
            }}>
              Ejemplos
            </h2>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              {connector.examples.map((example, idx) => (
                <div key={idx} style={{
                  background: '#f8fafc',
                  border: '1px solid #e2e8f0',
                  borderRadius: '8px',
                  padding: '20px'
                }}>
                  <h3 style={{
                    fontSize: '16px',
                    fontWeight: '600',
                    color: '#1a202c',
                    marginBottom: '12px'
                  }}>
                    {example.title}
                  </h3>
                  <pre style={{
                    background: '#ffffff',
                    border: '1px solid #e2e8f0',
                    borderRadius: '6px',
                    padding: '16px',
                    overflow: 'auto',
                    fontSize: '13px',
                    color: '#1a202c',
                    margin: 0,
                    fontFamily: 'monospace'
                  }}>
                    {example.code}
                  </pre>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Límites y Cuotas */}
        {connector.limits && (
          <section style={{ marginBottom: '32px' }}>
            <h2 style={{
              fontSize: '20px',
              fontWeight: '600',
              color: '#1a202c',
              marginBottom: '16px'
            }}>
              Límites y Cuotas
            </h2>
            <div style={{
              background: '#f8fafc',
              border: '1px solid #e2e8f0',
              borderRadius: '8px',
              padding: '20px'
            }}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
                {Object.entries(connector.limits).map(([key, value]) => (
                  <div key={key}>
                    <strong style={{ color: '#1a202c', display: 'block', marginBottom: '4px' }}>
                      {key.replace(/([A-Z])/g, ' $1').replace(/^./, str => str.toUpperCase())}:
                    </strong>
                    <span style={{ color: '#475569' }}>{value}</span>
                  </div>
                ))}
              </div>
            </div>
          </section>
        )}

        {/* Permisos y ACL */}
        {connector.permissions && (
          <section>
            <h2 style={{
              fontSize: '20px',
              fontWeight: '600',
              color: '#1a202c',
              marginBottom: '16px'
            }}>
              Permisos y ACL
            </h2>
            <div style={{
              background: '#f8fafc',
              border: '1px solid #e2e8f0',
              borderRadius: '8px',
              padding: '20px'
            }}>
              {connector.permissions.available && (
                <div style={{ marginBottom: '16px' }}>
                  <strong style={{ color: '#1a202c', display: 'block', marginBottom: '8px' }}>
                    Permisos Disponibles:
                  </strong>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                    {connector.permissions.available.map((perm, idx) => (
                      <span key={idx} style={{
                        padding: '4px 12px',
                        background: '#ffffff',
                        border: '1px solid #e2e8f0',
                        borderRadius: '12px',
                        fontSize: '12px',
                        color: '#475569'
                      }}>
                        {perm}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {connector.permissions.structure && (
                <div>
                  <strong style={{ color: '#1a202c', display: 'block', marginBottom: '8px' }}>
                    Estructura de Permisos:
                  </strong>
                  <pre style={{
                    background: '#ffffff',
                    border: '1px solid #e2e8f0',
                    borderRadius: '6px',
                    padding: '16px',
                    overflow: 'auto',
                    fontSize: '13px',
                    color: '#1a202c',
                    margin: 0,
                    fontFamily: 'monospace'
                  }}>
                    {JSON.stringify(connector.permissions.structure, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          </section>
        )}
      </div>
    </main>
  )
}

export default ConnectorDetail



