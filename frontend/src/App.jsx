import React, { useState, useEffect } from 'react'
import Connectors from './components/Connectors'
import Chat from './components/Chat'
import Login from './components/Login'
import ConnectorDocs from './components/ConnectorDocs'
import ConnectorDocsPage from './components/ConnectorDocsPage'
import Settings from './components/Settings'
import Signals from './components/Signals'
import SignalsPage from './pages/signals/index'
import ConnectorDashboard from './components/ConnectorDashboard'
import axios from 'axios'
import './index.css'

function App() {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [activeTab, setActiveTab] = useState('connectors')
  const [darkMode, setDarkMode] = useState(false)
  const [connectorDashboardId, setConnectorDashboardId] = useState(null)
  
  // Exponer funciones globalmente para navegación desde Connectors
  useEffect(() => {
    window.setActiveTab = setActiveTab
    window.setConnectorId = setConnectorDashboardId
    return () => {
      delete window.setActiveTab
      delete window.setConnectorId
    }
  }, [])

  useEffect(() => {
    // CRITICAL: Configure axios token BEFORE rendering any component
    const initAuth = () => {
      // Manejar callback de Google OAuth
      const urlParams = new URLSearchParams(window.location.search)
      const token = urlParams.get('token')
      const userParam = urlParams.get('user')
      
      if (token && userParam) {
        try {
          const decodedUser = decodeURIComponent(userParam)
          const userData = JSON.parse(decodedUser)
          
          localStorage.setItem('token', token)
          localStorage.setItem('user', JSON.stringify(userData))
          // Configure axios IMMEDIATELY before anything else
          axios.defaults.headers.common['Authorization'] = `Bearer ${token}`
          
          setUser(userData)
          setActiveTab('connectors')
          
          window.history.replaceState({}, document.title, window.location.pathname)
          setLoading(false)
          return true
        } catch (e) {
          console.error('Error processing OAuth callback:', e)
          window.history.replaceState({}, document.title, window.location.pathname)
        }
      }
      
      // Si hay token guardado, configurarlo ANTES de renderizar
      const savedToken = localStorage.getItem('token')
      const savedUser = localStorage.getItem('user')
      
      if (savedToken && savedUser) {
        try {
          const userData = JSON.parse(savedUser)
          // Configure axios IMMEDIATELY before setting user
          axios.defaults.headers.common['Authorization'] = `Bearer ${savedToken}`
          
          setUser(userData)
          setActiveTab('connectors')
          setLoading(false)
          return true
        } catch (e) {
          console.error('Error parsing saved user:', e)
          localStorage.removeItem('token')
          localStorage.removeItem('user')
          delete axios.defaults.headers.common['Authorization']
        }
      }
      
      // No hay token válido - mostrar login
      setLoading(false)
      return false
    }
    
    initAuth()
  }, [])

  const handleLogin = (userData, token) => {
    if (!userData || !userData.role) {
      return
    }
    
    // Configure axios IMMEDIATELY before anything else
    if (token) {
      axios.defaults.headers.common['Authorization'] = `Bearer ${token}`
    }
    
    setUser(userData)
    setLoading(false)
    setActiveTab('connectors')
  }

  const handleLogout = () => {
    setUser(null)
    localStorage.removeItem('token')
    localStorage.removeItem('user')
    delete axios.defaults.headers.common['Authorization']
  }

  useEffect(() => {
    const token = localStorage.getItem('token')
    if (token && user) {
      axios.defaults.headers.common['Authorization'] = `Bearer ${token}`
    } else {
      delete axios.defaults.headers.common['Authorization']
    }
  }, [user])

  // Si está cargando, mostrar login de todas formas (no bloquear)
  if (loading && !user) {
    return <Login onLogin={handleLogin} />
  }

  // Si no hay usuario, mostrar login
  if (!user) {
    return <Login onLogin={handleLogin} />
  }

  const isAdmin = user.role === 'admin'

  const menuItems = [
    { id: 'connectors', label: 'Connections', icon: 'M13 10V3L4 14h7v7l9-11h-7z' },
    { id: 'chat', label: 'Chat', icon: 'M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z' },
    { id: 'signals', label: 'Señales', icon: 'M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z' }
  ]
  
  if (isAdmin) {
    menuItems.push(
      { id: 'connector-docs', label: 'Documentación Conectores', icon: 'M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253' }
    )
  }

  return (
    <div style={{ display: 'flex', minHeight: '100vh', background: '#f5f7fa' }}>
      {/* Sidebar - Hidden when chat, connector-docs, signals or connector-dashboard is active */}
      {activeTab !== 'chat' && activeTab !== 'connector-docs' && activeTab !== 'signals' && activeTab !== 'connector-dashboard' && (
        <aside style={{
          width: '280px',
          background: '#f8f9fa',
          display: 'flex',
          flexDirection: 'column',
          padding: '32px 24px',
          borderRight: '1px solid #e2e8f0',
          position: 'sticky',
          top: 0,
          height: '100vh',
          overflowY: 'auto'
        }}>
        {/* Logo */}
        <div style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          marginBottom: '48px',
          paddingLeft: '4px'
        }}>
          <img 
            src="http://www.temporae.com/wp-content/uploads/2025/10/cropped-logo_temporae_blue-scaled-1.png"
            alt="Temporae Logo"
            style={{
              height: '40px',
              width: 'auto',
              maxWidth: '200px',
              objectFit: 'contain'
            }}
          />
        </div>

        {/* Navigation */}
        <nav style={{ flex: 1 }}>
          {menuItems.map((item) => (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              style={{
                width: '100%',
                display: 'flex',
                alignItems: 'center',
                gap: '14px',
                padding: '14px 16px',
                marginBottom: '2px',
                background: activeTab === item.id ? '#1a202c' : 'transparent',
                color: activeTab === item.id ? '#ffffff' : '#475569',
                border: 'none',
                borderRadius: '10px',
                cursor: 'pointer',
                fontSize: '15px',
                fontWeight: '500',
                transition: 'all 0.2s',
                textAlign: 'left'
              }}
              onMouseEnter={(e) => {
                if (activeTab !== item.id) {
                  e.currentTarget.style.background = '#f1f5f9'
                  e.currentTarget.style.color = '#1a202c'
                }
              }}
              onMouseLeave={(e) => {
                if (activeTab !== item.id) {
                  e.currentTarget.style.background = 'transparent'
                  e.currentTarget.style.color = '#475569'
                }
              }}
            >
              <svg width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d={item.icon} />
              </svg>
              <span>{item.label}</span>
            </button>
          ))}
        </nav>
        
        {/* Dark Mode Toggle */}
        <div style={{ borderTop: '1px solid #e2e8f0', paddingTop: '20px', marginTop: 'auto' }}>
          <button
            onClick={() => setDarkMode(!darkMode)}
            style={{
              width: '100%',
              display: 'flex',
              alignItems: 'center',
              gap: '14px',
              padding: '14px 16px',
              background: 'transparent',
              color: '#475569',
              border: 'none',
              borderRadius: '10px',
              cursor: 'pointer',
              fontSize: '15px',
              fontWeight: '500',
              transition: 'all 0.2s',
              textAlign: 'left',
              marginBottom: '8px'
            }}
            onMouseEnter={(e) => {
              e.currentTarget.style.background = '#f1f5f9'
              e.currentTarget.style.color = '#1a202c'
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.background = 'transparent'
              e.currentTarget.style.color = '#475569'
            }}
          >
            <svg width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z" />
            </svg>
            <span>Dark Mode</span>
          </button>
          
          {/* Settings Button */}
          <button
            onClick={() => setActiveTab('settings')}
            style={{
              width: '100%',
              display: 'flex',
              alignItems: 'center',
              gap: '14px',
              padding: '14px 16px',
              background: activeTab === 'settings' ? '#1a202c' : 'transparent',
              color: activeTab === 'settings' ? '#ffffff' : '#475569',
              border: 'none',
              borderRadius: '10px',
              cursor: 'pointer',
              fontSize: '15px',
              fontWeight: '500',
              transition: 'all 0.2s',
              textAlign: 'left'
            }}
            onMouseEnter={(e) => {
              if (activeTab !== 'settings') {
                e.currentTarget.style.background = '#f1f5f9'
                e.currentTarget.style.color = '#1a202c'
              }
            }}
            onMouseLeave={(e) => {
              if (activeTab !== 'settings') {
                e.currentTarget.style.background = 'transparent'
                e.currentTarget.style.color = '#475569'
              }
            }}
          >
            <svg width="22" height="22" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
            </svg>
            <span>Settings</span>
          </button>
        </div>
        </aside>
      )}

      {/* Main Content */}
      {activeTab === 'chat' ? (
        <Chat onBack={() => setActiveTab('connectors')} />
      ) : activeTab === 'signals' ? (
        <SignalsPage onBack={() => setActiveTab('connectors')} />
      ) : activeTab === 'connector-dashboard' && connectorDashboardId ? (
        <ConnectorDashboard 
          connectorId={connectorDashboardId} 
          onBack={() => {
            setActiveTab('connectors')
            setConnectorDashboardId(null)
          }} 
        />
      ) : activeTab === 'connector-docs' && isAdmin ? (
        <ConnectorDocsPage onBack={() => setActiveTab('connectors')} />
      ) : (
        <main style={{
          flex: 1,
          background: '#f5f7fa',
          padding: '48px 64px',
          overflowY: 'auto'
        }}>
          <div className="tab-content active">
            {activeTab === 'connectors' && <Connectors user={user} />}
            {activeTab === 'settings' && (
              <Settings 
                user={user} 
                onLogout={handleLogout}
                onUserUpdate={(updatedUser) => {
                  setUser(updatedUser)
                  localStorage.setItem('user', JSON.stringify(updatedUser))
                }}
              />
            )}
          </div>
        </main>
      )}
    </div>
  )
}

export default App
