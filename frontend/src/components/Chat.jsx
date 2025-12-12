import React, { useState, useRef, useEffect } from 'react'
import axios from 'axios'

function Chat({ onBack }) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [currentChatId, setCurrentChatId] = useState(null)
  const [sidebarVisible, setSidebarVisible] = useState(true)
  const [rightPanelVisible, setRightPanelVisible] = useState(true) // Panel derecho visible
  const [recentChats, setRecentChats] = useState([])
  const [loadingChats, setLoadingChats] = useState(true)
  const [ragInfo, setRagInfo] = useState(null) // Información del proceso RAG
  const messagesEndRef = useRef(null)

  // Load chats on mount
  useEffect(() => {
    loadChats()
  }, [])

  const loadChats = async () => {
    try {
      setLoadingChats(true)
      const response = await axios.get('/api/chats/')
      setRecentChats(response.data || [])
    } catch (error) {
      console.error('Error loading chats:', error)
      setRecentChats([])
    } finally {
      setLoadingChats(false)
    }
  }

  const formatDate = (dateString) => {
    const date = new Date(dateString)
    const now = new Date()
    const diffTime = Math.abs(now - date)
    const diffDays = Math.floor(diffTime / (1000 * 60 * 60 * 24))
    
    if (diffDays === 0) return 'Hoy'
    if (diffDays === 1) return 'Ayer'
    if (diffDays < 7) return `${diffDays} días`
    if (diffDays < 30) return `${Math.floor(diffDays / 7)} semanas`
    return `${Math.floor(diffDays / 30)} meses`
  }

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  const handleSend = async (e) => {
    e.preventDefault()
    if (!input.trim() || loading) return

    const userMessage = input.trim()
    setInput('')
    
    // Create chat if it doesn't exist
    let chatId = currentChatId
    if (!chatId) {
      try {
        const chatResponse = await axios.post('/api/chats/', {})
        chatId = chatResponse.data.id
        setCurrentChatId(chatId)
        await loadChats()
      } catch (error) {
        setMessages(prev => [...prev, { 
          role: 'assistant', 
          content: `Error al crear el chat: ${error.response?.data?.detail || error.message}. Por favor, intenta de nuevo.`
        }])
        return
      }
    }

    // Add user message to UI immediately
    const userMsg = { role: 'user', content: userMessage }
    setMessages(prev => [...prev, userMsg])
    
    // Save user message to backend
    try {
      await axios.post(`/api/chats/${chatId}/messages`, {
        content: userMessage
      })
    } catch (error) {
      // Continuar aunque falle guardar el mensaje
    }

    setLoading(true)

    try {
      // Get AI response (modo inteligente activado por defecto)
      const response = await axios.post('/api/query/chat/modern', {
        query: userMessage,
        top_k: 10,
        use_reranking: true,
        use_compression: true,
        use_web_search: false,
        fast_mode: false,
        intelligent_mode: true,  // Activar detección inteligente de RAG
        conversation_history: messages.slice(-6).map(msg => ({
          role: msg.role,
          content: msg.content
        }))
      }, {
        timeout: 60000 // 60 segundos timeout para respuestas del LLM
      })

      // Guardar información del RAG si está disponible
      if (response.data.mode === 'rag' && response.data.pipeline_metadata) {
        const metadata = response.data.pipeline_metadata
        const pipelineMeta = metadata.pipeline_metadata || {}
        
        setRagInfo({
          mode: 'rag',
          totalTime: pipelineMeta.total_time_ms || 0,
          reasoningTime: pipelineMeta.reasoning_time_ms || 0,
          retrievalTime: pipelineMeta.retrieval_stats?.time_ms || 0,
          rerankingTime: pipelineMeta.reranking_stats?.time_ms || 0,
          compressionTime: pipelineMeta.compression_stats?.time_ms || 0,
          responseTime: pipelineMeta.response_generation_time_ms || 0,
          documentsRetrieved: pipelineMeta.retrieval_stats?.total_retrieved || 0,
          documentsReranked: pipelineMeta.reranking_stats?.output_count || pipelineMeta.retrieval_stats?.total_retrieved || 0,
          chunksUsed: response.data.sources?.length || 0,
          confidence: response.data.confidence || 0,
          sources: response.data.sources || [],
          citations: response.data.citations || [],
          keyConcepts: response.data.key_concepts_used || [],
          reasoning: response.data.reasoning || {}
        })
      } else {
        // Limpiar info RAG si es conversacional
        setRagInfo({
          mode: 'conversational',
          totalTime: response.data.pipeline_metadata?.total_time_ms || 0
        })
      }

      let assistantMessage = ''
      
      if (response.data.response && response.data.response.trim()) {
        assistantMessage = response.data.response
      } else {
        assistantMessage = 'No encontré información relevante en los documentos subidos. ¿Puedes reformular tu pregunta o asegúrate de que hay documentos procesados?'
      }

      // Add assistant message to UI
      const assistantMsg = { 
        role: 'assistant', 
        content: assistantMessage,
        sources: response.data.sources || [],
        confidence: response.data.confidence,
        citations: response.data.citations || []
      }
      setMessages(prev => [...prev, assistantMsg])

      // Save assistant message to backend
      try {
        await axios.post(`/api/chats/${chatId}/messages/assistant`, {
          content: assistantMessage,
          metadata: {
            sources: response.data.sources || [],
            confidence: response.data.confidence,
            citations: response.data.citations || []
          }
        })
      } catch (error) {
        // Continuar aunque falle guardar
      }

      // Reload chats to update the list
      await loadChats()
    } catch (error) {
      let errorMessage = 'Lo siento, hubo un error al procesar tu pregunta.'
      
      if (error.code === 'ECONNABORTED' || error.message.includes('timeout')) {
        errorMessage = 'La consulta está tardando demasiado. Por favor, intenta con una pregunta más específica o espera unos momentos.'
      } else if (error.response?.status === 401) {
        errorMessage = 'Error de autenticación. Por favor, recarga la página e inicia sesión de nuevo.'
      } else if (error.response?.status === 500) {
        errorMessage = `Error del servidor: ${error.response?.data?.detail || 'Error desconocido'}. Revisa los logs del backend.`
      } else if (error.response?.data?.detail) {
        errorMessage = error.response.data.detail
      } else if (error.message) {
        errorMessage = error.message
      }
      
      setMessages(prev => [...prev, { 
        role: 'assistant', 
        content: errorMessage
      }])
    } finally {
      setLoading(false)
    }
  }

  const handleNewChat = async () => {
    setMessages([])
    setCurrentChatId(null)
    setInput('')
  }

  const handleSelectChat = async (chatId) => {
    try {
      setCurrentChatId(chatId)
      const response = await axios.get(`/api/chats/${chatId}`)
      const chatMessages = response.data.messages.map(msg => ({
        role: msg.role,
        content: msg.content,
        sources: msg.metadata?.sources || [],
        confidence: msg.metadata?.confidence,
        citations: msg.metadata?.citations || []
      }))
      setMessages(chatMessages)
    } catch (error) {
      setMessages([{
        role: 'assistant',
        content: `Error al cargar el chat: ${error.response?.data?.detail || error.message}`
      }])
    }
  }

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
      {/* Left Sidebar - Chats */}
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
            >
              <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>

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

        {/* New Chat Button */}
        <div style={{ padding: '0 20px', marginBottom: '20px' }}>
          <button
            onClick={handleNewChat}
            style={{
              width: '100%',
              padding: '12px 16px',
              background: '#1a202c',
              color: '#ffffff',
              border: 'none',
              borderRadius: '10px',
              cursor: 'pointer',
              fontSize: '14px',
              fontWeight: '600',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '8px'
            }}
          >
            <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 4v16m8-8H4" />
            </svg>
            Nuevo chat
          </button>
        </div>

        {/* Recent Chats */}
        <div style={{
          flex: 1,
          overflowY: 'auto',
          padding: '0 20px 20px'
        }}>
          {loadingChats ? (
            <div style={{
              padding: '20px',
              textAlign: 'center',
              color: '#94a3b8',
              fontSize: '14px'
            }}>
              Cargando chats...
            </div>
          ) : recentChats.length === 0 ? (
            <div style={{
              padding: '20px',
              textAlign: 'center',
              color: '#94a3b8',
              fontSize: '14px'
            }}>
              No hay chats aún
            </div>
          ) : (
            recentChats.map((chat) => (
              <div
                key={chat.id}
                onClick={() => handleSelectChat(chat.id)}
                style={{
                  padding: '12px',
                  marginBottom: '8px',
                  borderRadius: '8px',
                  cursor: 'pointer',
                  background: currentChatId === chat.id ? '#f1f5f9' : 'transparent',
                  transition: 'all 0.2s'
                }}
                onMouseEnter={(e) => {
                  if (currentChatId !== chat.id) {
                    e.currentTarget.style.background = '#f8fafc'
                  }
                }}
                onMouseLeave={(e) => {
                  if (currentChatId !== chat.id) {
                    e.currentTarget.style.background = 'transparent'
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
                    background: '#94a3b8'
                  }}></div>
                  <div style={{ flex: 1 }}>
                    <div style={{
                      fontSize: '14px',
                      fontWeight: '500',
                      color: '#1a202c',
                      marginBottom: '4px'
                    }}>
                      {chat.title || 'Chat sin título'}
                    </div>
                    <div style={{
                      fontSize: '12px',
                      color: '#94a3b8'
                    }}>
                      {formatDate(chat.updated_at)}
                    </div>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
        </aside>
      )}

      {/* Buttons to show sidebar and go home when hidden */}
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

      {/* Central Chat Area */}
      <main style={{
        flex: 1,
        display: 'flex',
        flexDirection: 'column',
        background: '#ffffff'
      }}>
        {/* Empty State / Welcome */}
        {messages.length === 0 && (
          <div style={{
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '40px',
            textAlign: 'center'
          }}>
            <img 
              src="http://www.temporae.com/wp-content/uploads/2025/10/cropped-logo_temporae_blue-scaled-1.png"
              alt="Temporae Logo"
              style={{
                height: '64px',
                width: 'auto',
                maxWidth: '200px',
                objectFit: 'contain',
                marginBottom: '24px'
              }}
            />
            <h2 style={{
              fontSize: '28px',
              fontWeight: '700',
              color: '#1a202c',
              marginBottom: '12px'
            }}>
              Temporae
            </h2>
            <p style={{
              fontSize: '16px',
              color: '#64748b',
              maxWidth: '500px',
              lineHeight: '1.6',
              marginBottom: '40px'
            }}>
              Resume informes mensuales en insights clave.
            </p>
            
            {/* Input en el empty state - centrado debajo del logo */}
            <form onSubmit={handleSend} style={{
              display: 'flex',
              gap: '12px',
              alignItems: 'center',
              width: '600px',
              maxWidth: '800px'
            }}>
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Escribe tu mensaje aqui..."
                disabled={loading}
                style={{
                  flex: 1,
                  padding: '14px 20px',
                  border: '1px solid #e2e8f0',
                  borderRadius: '12px',
                  fontSize: '15px',
                  outline: 'none',
                  background: '#f8f9fa',
                  color: '#1a202c',
                  transition: 'all 0.2s',
                  boxShadow: 'none'
                }}
                onFocus={(e) => {
                  e.target.style.borderColor = '#cbd5e1'
                  e.target.style.background = '#ffffff'
                  e.target.style.boxShadow = '0 2px 8px rgba(0, 0, 0, 0.05)'
                }}
                onBlur={(e) => {
                  e.target.style.borderColor = '#e2e8f0'
                  e.target.style.background = '#f8f9fa'
                  e.target.style.boxShadow = 'none'
                }}
              />
              <button
                type="submit"
                disabled={!input.trim() || loading}
                style={{
                  width: '44px',
                  height: '44px',
                  borderRadius: '50%',
                  background: '#1a202c',
                  color: '#ffffff',
                  border: 'none',
                  cursor: !input.trim() || loading ? 'not-allowed' : 'pointer',
                  opacity: !input.trim() || loading ? 0.5 : 1,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  transition: 'all 0.2s',
                  flexShrink: 0
                }}
                onMouseEnter={(e) => {
                  if (input.trim() && !loading) {
                    e.currentTarget.style.background = '#2d3748'
                  }
                }}
                onMouseLeave={(e) => {
                  if (input.trim() && !loading) {
                    e.currentTarget.style.background = '#1a202c'
                  }
                }}
              >
                <svg width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
                </svg>
              </button>
            </form>
          </div>
        )}

        {/* Messages */}
        {messages.length > 0 && (
          <div style={{
            flex: 1,
            overflowY: 'auto',
            padding: '40px 20px',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: '24px'
          }}>
            <div style={{
              width: '100%',
              maxWidth: '800px',
              display: 'flex',
              flexDirection: 'column',
              gap: '24px'
            }}>
              {messages.map((message, index) => (
                <div
                  key={index}
                  style={{
                    display: 'flex',
                    justifyContent: message.role === 'user' ? 'flex-end' : 'flex-start',
                    width: '100%'
                  }}
                >
                  <div style={{
                    padding: '16px 20px',
                    borderRadius: '16px',
                    background: message.role === 'user' ? '#1a202c' : '#f1f5f9',
                    color: message.role === 'user' ? '#ffffff' : '#1a202c',
                    fontSize: '15px',
                    lineHeight: '1.6',
                    whiteSpace: 'pre-wrap',
                    wordBreak: 'break-word',
                    maxWidth: '75%',
                    boxShadow: 'none',
                    border: 'none'
                  }}>
                    {message.content}
                  </div>
                </div>
              ))}
              
              {loading && (
                <div style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '8px',
                  color: '#64748b',
                  fontSize: '14px',
                  alignSelf: 'flex-start'
                }}>
                  <div style={{
                    width: '16px',
                    height: '16px',
                    border: '2px solid #e2e8f0',
                    borderTop: '2px solid #1a202c',
                    borderRadius: '50%',
                    animation: 'spin 1s linear infinite'
                  }}></div>
                  <span>Pensando...</span>
                </div>
              )}
              
              <div ref={messagesEndRef} />
            </div>
          </div>
        )}

        {/* Input Area - Solo se muestra cuando hay mensajes */}
        {messages.length > 0 && (
          <div style={{
            padding: '24px 20px',
            background: '#ffffff',
            display: 'flex',
            justifyContent: 'center'
          }}>
            <form onSubmit={handleSend} style={{
              display: 'flex',
              gap: '12px',
              alignItems: 'center',
              width: '100%',
              maxWidth: '800px'
            }}>
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Escribe tu mensaje aqui..."
                disabled={loading}
                style={{
                  flex: 1,
                  padding: '14px 20px',
                  border: '1px solid #e2e8f0',
                  borderRadius: '12px',
                  fontSize: '15px',
                  outline: 'none',
                  background: '#f8f9fa',
                  color: '#1a202c',
                  transition: 'all 0.2s',
                  boxShadow: 'none'
                }}
                onFocus={(e) => {
                  e.target.style.borderColor = '#cbd5e1'
                  e.target.style.background = '#ffffff'
                  e.target.style.boxShadow = '0 2px 8px rgba(0, 0, 0, 0.05)'
                }}
                onBlur={(e) => {
                  e.target.style.borderColor = '#e2e8f0'
                  e.target.style.background = '#f8f9fa'
                  e.target.style.boxShadow = 'none'
                }}
              />
              <button
                type="submit"
                disabled={!input.trim() || loading}
                style={{
                  width: '44px',
                  height: '44px',
                  borderRadius: '50%',
                  background: '#1a202c',
                  color: '#ffffff',
                  border: 'none',
                  cursor: !input.trim() || loading ? 'not-allowed' : 'pointer',
                  opacity: !input.trim() || loading ? 0.5 : 1,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  transition: 'all 0.2s',
                  flexShrink: 0
                }}
                onMouseEnter={(e) => {
                  if (input.trim() && !loading) {
                    e.currentTarget.style.background = '#2d3748'
                  }
                }}
                onMouseLeave={(e) => {
                  if (input.trim() && !loading) {
                    e.currentTarget.style.background = '#1a202c'
                  }
                }}
              >
                <svg width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
                </svg>
              </button>
            </form>
          </div>
        )}
      </main>

      {/* Right Panel - Metrics & RAG Info */}
      {rightPanelVisible && (
        <aside style={{
          width: '320px',
          background: '#f8f9fa',
          borderLeft: '1px solid #e2e8f0',
          padding: '24px',
          overflowY: 'auto',
          transition: 'transform 0.3s ease'
        }}>
          {/* Cerrar Panel Button */}
          <button
            onClick={() => setRightPanelVisible(false)}
            style={{
              width: '100%',
              padding: '12px 16px',
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: '10px',
              cursor: 'pointer',
              fontSize: '14px',
              fontWeight: '500',
              color: '#475569',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '8px',
              marginBottom: '32px'
            }}
            onMouseEnter={(e) => {
              e.currentTarget.style.background = '#f1f5f9'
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
            Cerrar panel
          </button>

        {/* RAG Process Info - Solo se muestra cuando hay info RAG */}
        {ragInfo && ragInfo.mode === 'rag' && (
          <div style={{ marginBottom: '32px' }}>
            <h3 style={{
              fontSize: '16px',
              fontWeight: '600',
              color: '#1a202c',
              marginBottom: '20px',
              display: 'flex',
              alignItems: 'center',
              gap: '8px'
            }}>
              <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              Proceso RAG
            </h3>
            
            {/* Tiempos */}
            <div style={{ marginBottom: '20px' }}>
              <div style={{
                fontSize: '12px',
                color: '#94a3b8',
                marginBottom: '12px',
                textTransform: 'uppercase',
                letterSpacing: '0.5px',
                fontWeight: '600'
              }}>
                Tiempos de Procesamiento
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                {[
                  { label: 'Total', value: `${(ragInfo.totalTime / 1000).toFixed(2)}s`, color: '#1a202c' },
                  { label: 'Análisis', value: `${(ragInfo.reasoningTime / 1000).toFixed(2)}s`, color: '#64748b' },
                  { label: 'Búsqueda', value: `${(ragInfo.retrievalTime / 1000).toFixed(2)}s`, color: '#64748b' },
                  { label: 'Re-ordenamiento', value: ragInfo.rerankingTime ? `${(ragInfo.rerankingTime / 1000).toFixed(2)}s` : 'N/A', color: '#64748b' },
                  { label: 'Compresión', value: ragInfo.compressionTime ? `${(ragInfo.compressionTime / 1000).toFixed(2)}s` : 'N/A', color: '#64748b' },
                  { label: 'Respuesta', value: `${(ragInfo.responseTime / 1000).toFixed(2)}s`, color: '#64748b' }
                ].map((item, index) => (
                  <div key={index} style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    padding: '10px 12px',
                    background: '#ffffff',
                    borderRadius: '8px',
                    border: '1px solid #e2e8f0'
                  }}>
                    <span style={{
                      fontSize: '13px',
                      color: '#64748b'
                    }}>
                      {item.label}
                    </span>
                    <span style={{
                      fontSize: '14px',
                      fontWeight: '600',
                      color: item.color
                    }}>
                      {item.value}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Estadísticas de Documentos */}
            <div style={{ marginBottom: '20px' }}>
              <div style={{
                fontSize: '12px',
                color: '#94a3b8',
                marginBottom: '12px',
                textTransform: 'uppercase',
                letterSpacing: '0.5px',
                fontWeight: '600'
              }}>
                Documentos y Chunks
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                {[
                  { label: 'Documentos recuperados', value: ragInfo.documentsRetrieved || 0 },
                  { label: 'Documentos re-ordenados', value: ragInfo.documentsReranked || 0 },
                  { label: 'Chunks usados', value: ragInfo.chunksUsed || 0 },
                  { label: 'Confianza', value: `${(ragInfo.confidence * 100).toFixed(1)}%` }
                ].map((item, index) => (
                  <div key={index} style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    padding: '10px 12px',
                    background: '#ffffff',
                    borderRadius: '8px',
                    border: '1px solid #e2e8f0'
                  }}>
                    <span style={{
                      fontSize: '13px',
                      color: '#64748b'
                    }}>
                      {item.label}
                    </span>
                    <span style={{
                      fontSize: '14px',
                      fontWeight: '600',
                      color: '#1a202c'
                    }}>
                      {item.value}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Fuentes */}
            {ragInfo.sources && ragInfo.sources.length > 0 && (
              <div style={{ marginBottom: '20px' }}>
                <div style={{
                  fontSize: '12px',
                  color: '#94a3b8',
                  marginBottom: '12px',
                  textTransform: 'uppercase',
                  letterSpacing: '0.5px',
                  fontWeight: '600'
                }}>
                  Fuentes Utilizadas
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', maxHeight: '200px', overflowY: 'auto' }}>
                  {ragInfo.sources.slice(0, 5).map((source, index) => (
                    <div key={index} style={{
                      padding: '10px 12px',
                      background: '#ffffff',
                      borderRadius: '8px',
                      border: '1px solid #e2e8f0',
                      fontSize: '12px',
                      color: '#64748b'
                    }}>
                      <div style={{ fontWeight: '600', color: '#1a202c', marginBottom: '4px' }}>
                        {source.title || source.document_title || `Documento ${index + 1}`}
                      </div>
                      {source.score && (
                        <div style={{ fontSize: '11px', color: '#94a3b8' }}>
                          Relevancia: {(source.score * 100).toFixed(1)}%
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Rendimiento Section - Solo si no hay info RAG o como fallback */}
        {(!ragInfo || ragInfo.mode !== 'rag') && (
          <div style={{ marginBottom: '32px' }}>
            <h3 style={{
              fontSize: '16px',
              fontWeight: '600',
              color: '#1a202c',
              marginBottom: '20px'
            }}>
              Rendimiento
            </h3>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              {[
                { label: 'Precisión', value: ragInfo && ragInfo.confidence ? `${(ragInfo.confidence * 100).toFixed(1)}%` : '0%' },
                { label: 'Tiempo', value: ragInfo && ragInfo.totalTime ? `${(ragInfo.totalTime / 1000).toFixed(2)}s` : '0s' },
                { label: 'Consultas', value: '0' },
                { label: 'Satisfacción', value: '0/5' }
              ].map((metric, index) => (
                <div key={index} style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  padding: '12px',
                  background: '#ffffff',
                  borderRadius: '8px',
                  border: '1px solid #e2e8f0'
                }}>
                  <span style={{
                    fontSize: '14px',
                    color: '#64748b'
                  }}>
                    {metric.label}
                  </span>
                  <span style={{
                    fontSize: '16px',
                    fontWeight: '600',
                    color: metric.value === '0%' || metric.value === '0s' || metric.value === '0' || metric.value === '0/5' ? '#94a3b8' : '#1a202c'
                  }}>
                    {metric.value}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        </aside>
      )}

      {/* Icono flotante para mostrar panel derecho cuando está oculto */}
      {!rightPanelVisible && (
        <button
          onClick={() => setRightPanelVisible(true)}
          style={{
            position: 'fixed',
            right: '20px',
            top: '20px',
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
            transition: 'all 0.2s',
            zIndex: 1001
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.background = '#f8f9fa'
            e.currentTarget.style.borderColor = '#cbd5e1'
            e.currentTarget.style.boxShadow = '0 4px 12px rgba(0, 0, 0, 0.15)'
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.background = '#ffffff'
            e.currentTarget.style.borderColor = '#e2e8f0'
            e.currentTarget.style.boxShadow = '0 2px 8px rgba(0, 0, 0, 0.1)'
          }}
        >
          <svg width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
          </svg>
        </button>
      )}

      <style>{`
        @keyframes spin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  )
}

export default Chat
