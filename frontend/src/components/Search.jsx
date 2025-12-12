import React, { useState } from 'react'
import axios from 'axios'

function Search() {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [topK, setTopK] = useState(10)

  const handleSearch = async () => {
    if (!query.trim()) {
      setError('Ingresa una búsqueda')
      return
    }

    try {
      setLoading(true)
      setError(null)
      // TODO: Implementar cuando el endpoint esté listo
      // const response = await axios.post('/api/query', {
      //   query: query,
      //   top_k: topK,
      //   score_threshold: 0.7
      // }, {
      //   headers: { 'Authorization': `Bearer ${getToken()}` }
      // })
      // setResults(response.data.results || [])
      
      // Simulación de resultados para testing
      setResults([
        {
          chunk_id: 'test-1',
          document_id: 'doc-1',
          content: 'Resultado de ejemplo para la búsqueda: ' + query,
          score: 0.85,
          metadata: { chunk_type: 'paragraph' },
          document_metadata: { title: 'Documento de Prueba' }
        }
      ])
    } catch (err) {
      setError(err.message)
      setResults([])
    } finally {
      setLoading(false)
    }
  }

  const handleKeyPress = (e) => {
    if (e.key === 'Enter') {
      handleSearch()
    }
  }

  return (
    <div>
      <div className="card">
        <h2>Búsqueda Vectorial</h2>
        
        <textarea
          className="textarea"
          placeholder="Ingresa tu búsqueda..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyPress={handleKeyPress}
        />

        <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
          <input
            type="number"
            className="input"
            placeholder="Top K"
            value={topK}
            onChange={(e) => setTopK(parseInt(e.target.value) || 10)}
            style={{ width: '100px' }}
          />
          <button
            className="btn btn-primary"
            onClick={handleSearch}
            disabled={loading}
          >
            {loading ? 'Buscando...' : 'Buscar'}
          </button>
        </div>

        {error && (
          <div className="error">
            <strong>Error:</strong> {error}
          </div>
        )}
      </div>

      {results.length > 0 && (
        <div className="card">
          <h2>Resultados ({results.length})</h2>
          {results.map((result, index) => (
            <div key={result.chunk_id || index} className="card" style={{ marginBottom: '15px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '10px' }}>
                <strong>{result.document_metadata?.title || 'Sin título'}</strong>
                <span className={`badge ${result.score > 0.8 ? 'badge-success' : 'badge-warning'}`}>
                  Score: {result.score?.toFixed(3) || 'N/A'}
                </span>
              </div>
              <p style={{ marginBottom: '10px', lineHeight: '1.6' }}>
                {result.content}
              </p>
              <small style={{ color: '#6b7280' }}>
                Tipo: {result.metadata?.chunk_type || 'N/A'} | 
                Chunk ID: {result.chunk_id}
              </small>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default Search

