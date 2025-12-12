import React, { useState, useEffect } from 'react'
import axios from 'axios'

function HealthCheck() {
  const [health, setHealth] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    checkHealth()
  }, [])

  const checkHealth = async () => {
    try {
      setLoading(true)
      setError(null)
      const response = await axios.get('/api/healthcheck')
      setHealth(response.data)
    } catch (err) {
      setError(err.message)
      setHealth(null)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="card">
      <h2>Health Check</h2>
      
      <button className="btn btn-primary" onClick={checkHealth} disabled={loading}>
        {loading ? 'Verificando...' : 'Verificar Estado'}
      </button>

      {error && (
        <div className="error">
          <strong>Error:</strong> {error}
        </div>
      )}

      {health && (
        <div style={{ marginTop: '20px' }}>
          <div className="success">
            <strong>Estado:</strong> {health.status}
          </div>
          <div style={{ marginTop: '15px' }}>
            <h3>Servicios:</h3>
            <ul className="list">
              {Object.entries(health.services || {}).map(([service, status]) => (
                <li key={service} className="list-item">
                  <span><strong>{service}:</strong></span>
                  <span className={`badge ${status === 'connected' ? 'badge-success' : 'badge-error'}`}>
                    {status}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  )
}

export default HealthCheck

