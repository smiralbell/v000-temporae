import React, { useState, useEffect } from 'react'
import ConnectorSidebar from './ConnectorSidebar'
import ConnectorDetail from './ConnectorDetail'
import { connectorsDocs, getConnectorById } from '../data/connectors-docs'

function ConnectorDocsPage({ onBack }) {
  const [selectedConnectorId, setSelectedConnectorId] = useState(null)
  const [sidebarVisible, setSidebarVisible] = useState(true)

  // Initialize from URL parameter or default to first connector
  useEffect(() => {
    const urlParams = new URLSearchParams(window.location.search)
    const connectorParam = urlParams.get('connector')
    
    if (connectorParam) {
      const connector = getConnectorById(connectorParam)
      if (connector) {
        setSelectedConnectorId(connectorParam)
        return
      }
    }
    
    // Default to first connector if no parameter or invalid
    if (connectorsDocs.length > 0) {
      setSelectedConnectorId(connectorsDocs[0].id)
      // Update URL without reload
      const newUrl = new URL(window.location)
      newUrl.searchParams.set('connector', connectorsDocs[0].id)
      window.history.replaceState({}, '', newUrl)
    }
  }, [])

  const handleSelectConnector = (connectorId) => {
    setSelectedConnectorId(connectorId)
    // Update URL without reload
    const newUrl = new URL(window.location)
    newUrl.searchParams.set('connector', connectorId)
    window.history.replaceState({}, '', newUrl)
  }

  const selectedConnector = selectedConnectorId ? getConnectorById(selectedConnectorId) : null

  return (
    <div style={{ 
      display: 'flex', 
      height: '100vh', 
      background: '#ffffff',
      position: 'fixed',
      top: 0,
      left: 0,
      right: 0,
      bottom: 0,
      zIndex: 1000
    }}>
      {/* Left Sidebar */}
      {sidebarVisible && (
        <aside style={{
          width: '320px',
          background: '#f8f9fa',
          display: 'flex',
          flexDirection: 'column',
          borderRight: '1px solid #e2e8f0',
          transition: 'transform 0.3s ease'
        }}>
          {/* Top Buttons */}
          <div style={{
            padding: '20px',
            display: 'flex',
            gap: '8px',
            borderBottom: '1px solid #e2e8f0'
          }}>
            <button
              onClick={onBack}
              style={{
                flex: 1,
                padding: '10px 16px',
                background: '#ffffff',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                cursor: 'pointer',
                fontSize: '14px',
                fontWeight: '500',
                color: '#475569',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '6px'
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.background = '#f8f9fa'
                e.currentTarget.style.borderColor = '#cbd5e1'
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = '#ffffff'
                e.currentTarget.style.borderColor = '#e2e8f0'
              }}
            >
              <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6" />
              </svg>
              Home
            </button>
            <button
              onClick={() => setSidebarVisible(false)}
              style={{
                padding: '10px',
                background: '#ffffff',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center'
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.background = '#f8f9fa'
                e.currentTarget.style.borderColor = '#cbd5e1'
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = '#ffffff'
                e.currentTarget.style.borderColor = '#e2e8f0'
              }}
            >
              <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>

          <ConnectorSidebar 
            selectedConnectorId={selectedConnectorId}
            onSelectConnector={handleSelectConnector}
          />
        </aside>
      )}

      {/* Buttons to show sidebar when hidden */}
      {!sidebarVisible && (
        <div style={{
          position: 'fixed',
          left: '20px',
          top: '20px',
          display: 'flex',
          flexDirection: 'column',
          gap: '12px',
          zIndex: 1001
        }}>
          {/* Hamburger button */}
          <button
            onClick={() => setSidebarVisible(true)}
            style={{
              width: '44px',
              height: '44px',
              borderRadius: '8px',
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              boxShadow: '0 2px 8px rgba(0, 0, 0, 0.1)',
              transition: 'all 0.2s'
            }}
            onMouseEnter={(e) => {
              e.currentTarget.style.background = '#f8f9fa'
              e.currentTarget.style.borderColor = '#cbd5e1'
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.background = '#ffffff'
              e.currentTarget.style.borderColor = '#e2e8f0'
            }}
          >
            <svg width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>
          
          {/* Home button */}
          <button
            onClick={onBack}
            style={{
              width: '44px',
              height: '44px',
              borderRadius: '8px',
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              boxShadow: '0 2px 8px rgba(0, 0, 0, 0.1)',
              transition: 'all 0.2s'
            }}
            onMouseEnter={(e) => {
              e.currentTarget.style.background = '#f8f9fa'
              e.currentTarget.style.borderColor = '#cbd5e1'
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.background = '#ffffff'
              e.currentTarget.style.borderColor = '#e2e8f0'
            }}
          >
            <svg width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6" />
            </svg>
          </button>
        </div>
      )}

      {/* Main Content */}
      <ConnectorDetail connector={selectedConnector} />
    </div>
  )
}

export default ConnectorDocsPage

