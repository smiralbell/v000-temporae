import React, { useState, useEffect } from 'react'
import axios from 'axios'

function Documents() {
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [syncing, setSyncing] = useState(false)
  const [selectedConnector, setSelectedConnector] = useState('')

  useEffect(() => {
    loadDocuments()
  }, [])

  const loadDocuments = async () => {
    try {
      setLoading(true)
      setError(null)
      // TODO: Implementar cuando el endpoint esté listo
      // const response = await axios.get('/api/sources/documents', {
      //   headers: { 'Authorization': `Bearer ${getToken()}` }
      // })
      // setDocuments(response.data.documents || [])
      setDocuments([])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const syncConnector = async () => {
    if (!selectedConnector) {
      setError('Selecciona un conector')
      return
    }

    try {
      setSyncing(true)
      setError(null)
      // TODO: Implementar cuando el endpoint esté listo
      // const response = await axios.post('/api/sources/sync', {
      //   connector_id: selectedConnector,
      //   sync_type: 'full'
      // })
      // alert(`Sincronización iniciada: ${response.data.sync_id}`)
      alert('Sincronización - Pendiente de implementación en backend')
    } catch (err) {
      setError(err.message)
    } finally {
      setSyncing(false)
    }
  }

  return (
    <div>
      <div className="card">
        <h2>Sincronizar Documentos</h2>
        
        <input
          type="text"
          className="input"
          placeholder="Connector ID"
          value={selectedConnector}
          onChange={(e) => setSelectedConnector(e.target.value)}
        />

        <button
          className="btn btn-primary"
          onClick={syncConnector}
          disabled={syncing}
        >
          {syncing ? 'Sincronizando...' : 'Sincronizar'}
        </button>
      </div>

      <div className="card">
        <h2>Documentos</h2>
        
        {error && (
          <div className="error">
            <strong>Error:</strong> {error}
          </div>
        )}

        {loading ? (
          <div className="loading">Cargando documentos...</div>
        ) : documents.length === 0 ? (
          <div className="loading">No hay documentos</div>
        ) : (
          <ul className="list">
            {documents.map((doc) => (
              <li key={doc.id} className="list-item">
                <div>
                  <strong>{doc.title || doc.source_id}</strong>
                  <br />
                  <small>
                    Tipo: {doc.source_type} | 
                    Estado: {doc.processing_status} |
                    Tamaño: {doc.file_size ? `${(doc.file_size / 1024).toFixed(2)} KB` : 'N/A'}
                  </small>
                </div>
                <span className={`badge ${
                  doc.processing_status === 'completed' ? 'badge-success' :
                  doc.processing_status === 'processing' ? 'badge-warning' :
                  'badge-error'
                }`}>
                  {doc.processing_status}
                </span>
              </li>
            ))}
          </ul>
        )}

        <button className="btn btn-secondary" onClick={loadDocuments} style={{ marginTop: '10px' }}>
          Actualizar
        </button>
      </div>
    </div>
  )
}

export default Documents

