import React from 'react'

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, error: null }
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error }
  }

  componentDidCatch(error, errorInfo) {
    console.error('Error capturado por ErrorBoundary:', error, errorInfo)
  }

  render() {
    if (this.state.hasError) {
      return (
        <div style={{
          minHeight: '100vh',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: '20px',
          background: '#f8fafc'
        }}>
          <h1 style={{ fontSize: '24px', color: '#dc2626', marginBottom: '16px' }}>
            Algo salió mal
          </h1>
          <p style={{ color: '#64748b', marginBottom: '24px', textAlign: 'center', maxWidth: '500px' }}>
            Ha ocurrido un error en la aplicación. Por favor, recarga la página.
          </p>
          <button
            onClick={() => {
              this.setState({ hasError: false, error: null })
              window.location.reload()
            }}
            style={{
              padding: '10px 20px',
              background: '#2563eb',
              color: 'white',
              border: 'none',
              borderRadius: '8px',
              fontSize: '14px',
              cursor: 'pointer'
            }}
          >
            Recargar Página
          </button>
          {this.state.error && (
            <details style={{ marginTop: '24px', maxWidth: '600px' }}>
              <summary style={{ cursor: 'pointer', color: '#64748b' }}>Detalles del error</summary>
              <pre style={{
                marginTop: '12px',
                padding: '12px',
                background: '#f1f5f9',
                borderRadius: '8px',
                fontSize: '12px',
                overflow: 'auto',
                color: '#dc2626'
              }}>
                {this.state.error.toString()}
                {this.state.error.stack && `\n\n${this.state.error.stack}`}
              </pre>
            </details>
          )}
        </div>
      )
    }

    return this.props.children
  }
}

export default ErrorBoundary

