import React, { useState, useEffect, useRef } from 'react'
import axios from 'axios'
import SyncProgressBar from './SyncProgressBar'
import DateRangeModal from './DateRangeModal'
import { companySettingsAPI } from '../services/companySettings'
import { analysisAPI } from '../services/analysis'

function Connectors({ user: userProp }) {
  const [connectors, setConnectors] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [installing, setInstalling] = useState({})
  const [syncing, setSyncing] = useState({})
  const [syncStatus, setSyncStatus] = useState({})
  const [selectedConnector, setSelectedConnector] = useState(null)
  const [stats, setStats] = useState(null)
  const [loadingStats, setLoadingStats] = useState(false)
  const [syncProgress, setSyncProgress] = useState(null)
  const [syncMessage, setSyncMessage] = useState(null)
  const [maxResults, setMaxResults] = useState(200)  // ⚡ Límite configurable por usuario
  const pollIntervalRef = useRef(null)
  const eventSourceRef = useRef(null)
  // ✅ Estado para modal de borrar datos
  const [showDeleteModal, setShowDeleteModal] = useState(false)
  const [deleteConfirmText, setDeleteConfirmText] = useState('')
  const [deleting, setDeleting] = useState(false)
  
  // ✅ Estado para análisis
  const [showDateRangeModal, setShowDateRangeModal] = useState(false)
  const [showCompanyInfoModal, setShowCompanyInfoModal] = useState(false)
  const [analyzing, setAnalyzing] = useState(false)
  const [user, setUser] = useState(userProp)

  useEffect(() => {
    loadConnectors()
    // Usar userProp si está disponible, sino cargar
    if (userProp) {
      setUser(userProp)
    } else {
      const loadUser = async () => {
        try {
          const response = await axios.get('/api/auth/me')
          setUser(response.data)
        } catch (err) {
          console.error('Error loading user:', err)
        }
      }
      loadUser()
    }
    
    return () => {
      // Cleanup on unmount
      if (eventSourceRef.current) {
        eventSourceRef.current.close()
        eventSourceRef.current = null
      }
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current)
      }
    }
  }, [userProp])

  const loadConnectors = async () => {
    try {
      setLoading(true)
      setError(null)
      const response = await axios.get('/api/connectors/')
      setConnectors(response.data.connectors || [])
    } catch (err) {
      console.error('Error loading connectors:', err)
      const errorMessage = err.response?.data?.detail || err.message || 'Error cargando conectores'
      setError(errorMessage)
      // Si hay error, al menos mostrar la lista vacía para que no se quede en loading
      setConnectors([])
    } finally {
      setLoading(false)
    }
  }

  const openConnectorModal = async (connector) => {
    setSelectedConnector(connector)
    setLoadingStats(true)
    setSyncProgress(null)
    setSyncMessage(null)
    
    // Load stats
    await loadStatsForConnector(connector.id)
    setLoadingStats(false)
    
    // 🔄 NUEVO: Si hay una sincronización en curso, reconectar al stream
    // PERO SOLO si realmente está sincronizando (no si está en error o idle)
    // Esto evita que se inicie un sync automático cuando no debería
    if (connector.sync_status === 'syncing') {
      console.log('🔄 [MODAL] Detectada sincronización en curso, reconectando al stream...')
      setSyncing(prev => ({ ...prev, [connector.id]: true }))
      startProgressStream(connector.id)
    } else if (connector.sync_status === 'error' || connector.sync_status === 'idle') {
      // Si el sync está en error o idle, NO iniciar nada automáticamente
      console.log(`[MODAL] Sync status: ${connector.sync_status} - No iniciando sync automático`)
    }
  }

  const closeConnectorModal = () => {
    // ⚠️ IMPORTANTE: NO detener la sincronización, solo cerrar el modal
    // La sincronización sigue corriendo en segundo plano
    setSelectedConnector(null)
    setStats(null)
    // NO limpiar syncProgress ni syncMessage - pueden estar activos
    // NO llamar stopProgressStream() - queremos que siga corriendo
    // El EventSource seguirá activo en segundo plano
    console.log('🚪 [MODAL] Modal cerrado, sincronización continúa en segundo plano')
  }

  const startProgressStream = (connectorId) => {
    // Close existing EventSource if any
    if (eventSourceRef.current) {
      console.log('🔌 [SSE] Cerrando conexión anterior antes de crear nueva')
      eventSourceRef.current.close()
      eventSourceRef.current = null
    }

    try {
      // ⚡ OBTENER TOKEN Y AGREGARLO A LA URL
      const token = localStorage.getItem('token')
      const url = token 
        ? `/api/sync/stream/${connectorId}?token=${encodeURIComponent(token)}`
        : `/api/sync/stream/${connectorId}`
      
      console.log('🔐 [SSE] Creando EventSource con token:', token ? 'presente' : 'ausente')
      
      const eventSource = new EventSource(url)
      eventSourceRef.current = eventSource

      eventSource.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          
          // Update progress state
          setSyncProgress({
            processed: data.processed_documents || 0,
            total: data.total_documents || 0,
            percentage: Math.round(data.percent || 0),
            eta_seconds: data.eta_seconds,
            step: data.step,
            current_message: data.current_message,
            status: data.status
          })

          // Update message for user
          if (data.processed_documents && data.total_documents) {
            const etaText = data.eta_seconds 
              ? ` - ETA: ${Math.ceil(data.eta_seconds)}s`
              : ''
            setSyncMessage(`Procesando ${data.processed_documents}/${data.total_documents} documentos${etaText}`)
          } else if (data.current_message) {
            setSyncMessage(data.current_message)
          }

          // Check if sync completed
          if (data.status === 'completed' || data.status === 'failed') {
            eventSource.close()
            eventSourceRef.current = null
            setSyncing(prev => ({ ...prev, [connectorId]: false }))
            setSyncMessage(data.status === 'completed' ? '✅ Sincronización completada' : '❌ Error en sincronización')
            
            // Reload data
            loadConnectors()
            if (selectedConnector && selectedConnector.id === connectorId) {
              loadStatsForConnector(connectorId)
            }
          }
        } catch (err) {
          console.error('Error parsing SSE data:', err)
        }
      }

      eventSource.onerror = (err) => {
        console.error('❌ [SSE] EventSource error:', err)
        console.log('🔌 [SSE] Cerrando conexión por error')
        eventSource.close()
        eventSourceRef.current = null
        setSyncing(prev => ({ ...prev, [connectorId]: false }))
        setSyncMessage('❌ Error en la conexión de progreso')
      }

      console.log(`✅ [SSE] EventSource started for connector ${connectorId}`)
    } catch (err) {
      console.error('❌ [SSE] Failed to start EventSource:', err)
    }
  }

  const stopProgressStream = () => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close()
      eventSourceRef.current = null
    }
  }

  const loadStatsForConnector = async (connectorId) => {
    try {
      const statsResponse = await axios.get(`/api/connectors/${connectorId}/stats`)
      setStats(statsResponse.data)
    } catch (err) {
      console.error('Error loading stats:', err)
    }
  }

  const handleSync = async (connectorId) => {
    try {
      // MARCAR COMO SINCRONIZANDO INMEDIATAMENTE (esto muestra la barra de progreso)
      setSyncing(prev => ({ ...prev, [connectorId]: true }))
      setSyncProgress(null)
      setSyncMessage('🚀 Iniciando sincronización...')
      
      console.log('🎬 [SYNC] Usuario hizo clic en sincronizar')
      
      // Start listening to progress events PRIMERO (para feedback inmediato)
      // El backend ahora crea el estado ANTES de lanzar el background task,
      // así que el SSE lo encontrará inmediatamente
      console.log('📡 [SYNC] Conectando al stream SSE...')
      startProgressStream(connectorId)
      
      // Trigger sync en paralelo
      console.log('📡 [SYNC] Enviando request POST al backend...')
      
      // ⚡ Preparar body con max_results si es Gmail o Calendar
      const connector = connectors.find(c => c.id === connectorId)
      const syncBody = {
        sync_type: 'full'
      }
      
      // Solo añadir max_results para Gmail y Calendar
      if (connector && (connector.type === 'gmail' || connector.type === 'google_calendar')) {
        syncBody.max_results = maxResults
        console.log(`📡 [SYNC] Añadiendo max_results=${maxResults} para ${connector.type}`)
      }
      
      const syncPromise = axios.post(`/api/connectors/${connectorId}/sync`, syncBody)
      
      // No esperamos el POST, queremos que sea asíncrono
      syncPromise
        .then(() => {
          console.log('✅ [SYNC] Request POST completado, sincronización iniciada en el backend')
          // 🔄 La sincronización ahora corre en segundo plano
          // El usuario puede cerrar el modal y seguir trabajando
        })
        .catch((err) => {
          console.error('❌ [SYNC] Error en POST:', err)
          setSyncMessage('❌ Error al iniciar sincronización')
          setSyncing(prev => ({ ...prev, [connectorId]: false }))
          stopProgressStream()
        })
      
      setSyncMessage('🔄 Conectando con el servidor...')
    } catch (err) {
      console.error('❌ [SYNC] Error syncing:', err)
      setSyncMessage('❌ Error al iniciar sincronización')
      setSyncing(prev => ({ ...prev, [connectorId]: false }))
      stopProgressStream()
      alert('Error al sincronizar: ' + (err.response?.data?.detail || err.message))
    }
  }

  const handleDisconnect = async (connectorId) => {
    if (!confirm('¿Estás seguro? Esto desactivará la conexión y eliminará las credenciales OAuth. Los documentos NO se eliminarán.')) {
      return
    }
    
    try {
      await axios.post(`/api/connectors/${connectorId}/disconnect`)
      
      // Reload connector data
      await loadConnectors()
      
      // Update selected connector if modal is open
      if (selectedConnector && selectedConnector.id === connectorId) {
        const updatedConnectors = await axios.get('/api/connectors/')
        const updatedConnector = updatedConnectors.data.connectors.find(c => c.id === connectorId)
        setSelectedConnector(updatedConnector)
      }
    } catch (err) {
      console.error('Error disconnecting:', err)
      alert('Error al desconectar: ' + (err.response?.data?.detail || err.message))
    }
  }

  const handleReconnect = async (connector) => {
    try {
      const response = await axios.post('/api/connectors/connect', {
        type: connector.type,
        config: {}
      })
      
      if (response.data.oauth_url) {
        sessionStorage.setItem('oauth_state', response.data.state)
        sessionStorage.setItem('connector_id', response.data.connector_id)
        window.location.href = response.data.oauth_url
      }
    } catch (err) {
      console.error('Error reconnecting:', err)
      alert('Error al reconectar: ' + (err.response?.data?.detail || err.message))
    }
  }

  const installConnector = async (connectorType) => {
    try {
      setInstalling(prev => ({ ...prev, [connectorType]: true }))
      setError(null)
      
      // Usar el nuevo endpoint /api/connectors/connect (estilo PipesHub)
      const response = await axios.post('/api/connectors/connect', {
        type: connectorType,
        config: {}
      })
      
      // El backend devuelve: { connector_id, oauth_url, state, message }
      if (response.data.oauth_url) {
        // Guardar state y connector_id para validación en callback
        if (response.data.state) {
          sessionStorage.setItem('oauth_state', response.data.state)
          sessionStorage.setItem('connector_id', response.data.connector_id)
        }
        // Redirigir a la URL de autorización OAuth
        window.location.href = response.data.oauth_url
      } else {
        // Si no hay oauth_url, el conector se conectó directamente (ej: file)
        await loadConnectors()
        setInstalling(prev => ({ ...prev, [connectorType]: false }))
      }
    } catch (err) {
      const errorMessage = err.response?.data?.detail || err.message || 'Error conectando conector'
      setError(errorMessage)
      
      if (errorMessage.includes('no están configuradas') || errorMessage.includes('CONFIGURACION_OAUTH2')) {
        setError(
          `⚠️ ${errorMessage.split('.')[0]}. ` +
          `El administrador debe configurar las credenciales OAuth2 primero. ` +
          `Consulta CONFIGURACION_OAUTH2.md para más información.`
        )
      }
      
      setInstalling(prev => ({ ...prev, [connectorType]: false }))
    }
  }

  const syncConnector = async (connectorId, syncType = 'incremental') => {
    try {
      setSyncing(prev => ({ ...prev, [connectorId]: true }))
      setError(null)
      
      // Usar el nuevo endpoint /api/connectors/{id}/sync (estilo PipesHub)
      const response = await axios.post(`/api/connectors/${connectorId}/sync`, null, {
        params: {
          sync_type: syncType
        }
      })
      
      // El backend devuelve: { status, connector_id, connector_type, sync_type, documents_found, documents_created, ... }
      setSyncStatus(prev => ({
        ...prev,
        [connectorId]: {
          status: response.data.status || 'started',
          ...response.data
        }
      }))
      
      // Recargar conectores después de un breve delay para ver el estado actualizado
      setTimeout(async () => {
        await loadConnectors()
        setSyncing(prev => ({ ...prev, [connectorId]: false }))
      }, 2000)
      
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error sincronizando conector')
      setSyncing(prev => ({ ...prev, [connectorId]: false }))
    }
  }

  // Función para obtener el status detallado de un conector desde el backend
  const fetchConnectorStatus = async (connectorId) => {
    try {
      const response = await axios.get(`/api/connectors/${connectorId}/status`)
      return response.data
    } catch (err) {
      console.error('Error getting connector status:', err)
      return null
    }
  }

  const deleteConnector = async (connectorId) => {
    if (!window.confirm('¿Estás seguro de desconectar esta conexión?')) {
      return
    }
    
    try {
      // Usar el nuevo endpoint /api/connectors/{id}/disconnect (estilo PipesHub)
      await axios.post(`/api/connectors/${connectorId}/disconnect`)
      await loadConnectors()
      setError(null)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error desconectando conector')
    }
  }

  // Manejar callback OAuth después de autorización
  useEffect(() => {
    const urlParams = new URLSearchParams(window.location.search)
    const oauthSuccess = urlParams.get('oauth_success')
    const connectorId = urlParams.get('connector_id')
    const connectorType = urlParams.get('connector_type')
    const status = urlParams.get('status')
    const code = urlParams.get('code')
    const state = urlParams.get('state')
    const error = urlParams.get('error')
    
    // Manejar redirección desde backend después de OAuth exitoso
    if (oauthSuccess === 'true') {
      // El backend ya procesó el callback y redirigió aquí
      loadConnectors()
      window.history.replaceState({}, document.title, window.location.pathname)
      
      // Mostrar mensaje de éxito si hay
      if (connectorType) {
        // Opcional: mostrar notificación de éxito
        console.log(`✅ ${connectorType} conectado exitosamente`)
      }
      
      // Limpiar sessionStorage
      sessionStorage.removeItem('oauth_state')
      sessionStorage.removeItem('connector_id')
      return
    }
    
    // Manejar error de OAuth
    if (error) {
      setError(`Error en autorización OAuth: ${error}`)
      window.history.replaceState({}, document.title, window.location.pathname)
      return
    }
    
    // Manejar callback directo (si el backend no redirige)
    if (code && state) {
      // El callback se maneja automáticamente por el backend en /api/connectors/callback
      // Solo necesitamos recargar los conectores para ver el estado actualizado
      loadConnectors()
      window.history.replaceState({}, document.title, window.location.pathname)
      
      // Limpiar sessionStorage
      sessionStorage.removeItem('oauth_state')
      sessionStorage.removeItem('connector_id')
    }
  }, [])

  // Lista completa de aplicaciones con logos oficiales usando Simple Icons CDN
  // implemented: true = Conector implementado en el backend (clase existe)
  // operational: true = Conector completamente funcional y operativo
  const availableConnectors = [
    // Google Workspace
    {
      type: 'google_drive',
      name: 'Google Drive',
      description: 'Accede y gestiona archivos directamente desde tu Drive.',
      logoUrl: 'https://cdn.simpleicons.org/googledrive/4285F4',
      category: 'Google Workspace',
      implemented: true, // ✅ Implementado y operativo
      operational: true
    },
    {
      type: 'gmail',
      name: 'Gmail',
      description: 'Sincroniza emails y adjuntos de tu cuenta de Gmail.',
      logoUrl: 'https://cdn.simpleicons.org/gmail/EA4335',
      category: 'Google Workspace',
      implemented: true, // ✅ Implementado y operativo
      operational: true
    },
    {
      type: 'google_calendar',
      name: 'Google Calendar',
      description: 'Importa eventos y documentos adjuntos de calendarios.',
      logoUrl: 'https://cdn.simpleicons.org/googlecalendar/4285F4',
      category: 'Google Workspace',
      implemented: true, // ✅ Implementado y operativo
      operational: true
    },
    // Productividad (colocamos Notion cerca de Google Workspace)
    {
      type: 'notion',
      name: 'Notion',
      description: 'Sincroniza documentos y bases de conocimiento.',
      logoUrl: 'https://cdn.simpleicons.org/notion/000000',
      category: 'Productividad',
      implemented: true,
      operational: true
    },
    
    // Microsoft 365
    {
      type: 'onedrive',
      name: 'OneDrive',
      description: 'Conecta tu OneDrive para sincronizar archivos de Microsoft.',
      logoUrl: 'https://cdn.simpleicons.org/onedrive/0078D4',
      category: 'Microsoft 365',
      implemented: false,
      operational: false
    },
    {
      type: 'sharepoint',
      name: 'SharePoint',
      description: 'Sincroniza documentos y sitios de SharePoint.',
      logoUrl: 'https://cdn.simpleicons.org/sharepoint/0078D4',
      category: 'Microsoft 365',
      implemented: false,
      operational: false
    },
    {
      type: 'microsoft_teams',
      name: 'Microsoft Teams',
      description: 'Importa archivos y mensajes de canales de Teams.',
      logoUrl: 'https://cdn.simpleicons.org/microsoftteams/6264A7',
      category: 'Microsoft 365',
      implemented: false,
      operational: false
    },
    {
      type: 'outlook',
      name: 'Outlook',
      description: 'Sincroniza emails y adjuntos de Outlook.',
      logoUrl: 'https://cdn.simpleicons.org/microsoftoutlook/0078D4',
      category: 'Microsoft 365',
      implemented: false,
      operational: false
    },
    
    // Productividad
    {
      type: 'slack',
      name: 'Slack',
      description: 'Conecta tu workspace de Slack para sincronizar archivos, mensajes y contenido de canales.',
      logoUrl: 'https://cdn.simpleicons.org/slack/4A154B',
      category: 'Productividad',
      implemented: true, // ✅ Backend con flujo OAuth2 implementado
      operational: true  // ✅ Habilitado para pruebas desde el frontend
    },
    {
      type: 'dropbox',
      name: 'Dropbox',
      description: 'Sincroniza archivos y carpetas de tu Dropbox.',
      logoUrl: 'https://cdn.simpleicons.org/dropbox/0061FF',
      category: 'Productividad',
      implemented: false,
      operational: false
    },
    {
      type: 'box',
      name: 'Box',
      description: 'Conecta Box para gestionar y sincronizar documentos.',
      logoUrl: 'https://cdn.simpleicons.org/box/0061D5',
      category: 'Productividad',
      implemented: false,
      operational: false
    },
    {
      type: 'airtable',
      name: 'Airtable',
      description: 'Importa bases de datos y registros de Airtable.',
      logoUrl: 'https://cdn.simpleicons.org/airtable/18BFFF',
      category: 'Productividad',
      implemented: false,
      operational: false
    },
    {
      type: 'trello',
      name: 'Trello',
      description: 'Sincroniza tableros y tarjetas de Trello.',
      logoUrl: 'https://cdn.simpleicons.org/trello/0052CC',
      category: 'Productividad',
      implemented: false,
      operational: false
    },
    {
      type: 'asana',
      name: 'Asana',
      description: 'Importa proyectos y tareas de Asana.',
      logoUrl: 'https://cdn.simpleicons.org/asana/F06A6A',
      category: 'Productividad',
      implemented: false,
      operational: false
    },
    
    // Desarrollo
    {
      type: 'github',
      name: 'GitHub',
      description: 'Sincroniza repositorios, issues y documentación de GitHub.',
      logoUrl: 'https://cdn.simpleicons.org/github/181717',
      category: 'Desarrollo',
      implemented: false,
      operational: false
    },
    {
      type: 'gitlab',
      name: 'GitLab',
      description: 'Importa proyectos, wikis y documentación de GitLab.',
      logoUrl: 'https://cdn.simpleicons.org/gitlab/FC6D26',
      category: 'Desarrollo',
      implemented: false,
      operational: false
    },
    {
      type: 'linear',
      name: 'Linear',
      description: 'Sincroniza issues, proyectos y documentación de Linear.',
      logoUrl: 'https://cdn.simpleicons.org/linear/5FB3A1',
      category: 'Desarrollo',
      implemented: false,
      operational: false
    },
    {
      type: 'jira',
      name: 'Jira',
      description: 'Importa issues, proyectos y documentación de Jira.',
      logoUrl: 'https://cdn.simpleicons.org/jira/0052CC',
      category: 'Desarrollo',
      implemented: false,
      operational: false
    },
    {
      type: 'confluence',
      name: 'Confluence',
      description: 'Sincroniza páginas y espacios de conocimiento de Confluence.',
      logoUrl: 'https://cdn.simpleicons.org/confluence/172B4D',
      category: 'Desarrollo',
      implemented: false,
      operational: false
    },
    {
      type: 'bitbucket',
      name: 'Bitbucket',
      description: 'Importa repositorios y documentación de Bitbucket.',
      logoUrl: 'https://cdn.simpleicons.org/bitbucket/0052CC',
      category: 'Desarrollo',
      implemented: false,
      operational: false
    },
    
    // CRM y Ventas
    {
      type: 'hubspot',
      name: 'HubSpot',
      description: 'Automatiza tareas de ventas y marketing en tu CRM.',
      logoUrl: 'https://cdn.simpleicons.org/hubspot/FF7A59',
      category: 'CRM',
      implemented: false,
      operational: false
    },
    {
      type: 'salesforce',
      name: 'Salesforce',
      description: 'Sincroniza datos y documentos de Salesforce.',
      logoUrl: 'https://cdn.simpleicons.org/salesforce/00A1E0',
      category: 'CRM',
      implemented: false,
      operational: false
    },
    {
      type: 'pipedrive',
      name: 'Pipedrive',
      description: 'Importa oportunidades y documentos de Pipedrive.',
      logoUrl: 'https://cdn.simpleicons.org/pipedrive/1E90FF',
      category: 'CRM',
      implemented: false,
      operational: false
    },
    
    // Soporte
    {
      type: 'zendesk',
      name: 'Zendesk',
      description: 'Importa tickets y documentación de Zendesk.',
      logoUrl: 'https://cdn.simpleicons.org/zendesk/03363D',
      category: 'Soporte',
      implemented: false,
      operational: false
    },
    {
      type: 'intercom',
      name: 'Intercom',
      description: 'Sincroniza conversaciones y documentos de Intercom.',
      logoUrl: 'https://cdn.simpleicons.org/intercom/1F8CFF',
      category: 'Soporte',
      implemented: false,
      operational: false
    },
    
    // Local
    {
      type: 'file',
      name: 'File Upload',
      description: 'Sube archivos directamente desde tu computadora.',
      logoUrl: null, // Usar icono SVG personalizado
      category: 'Local',
      implemented: true, // ✅ Implementado y operativo
      operational: true
    }
  ]

  // Función para obtener el conector instalado por tipo (de la lista local)
  const getInstalledConnector = (connectorType) => {
    return connectors.find(c => c.type === connectorType)
  }

  // Mostrar siempre las tarjetas, incluso si está cargando o hay error
  // El loading solo afecta a la verificación de conectores instalados

  // ✅ Función para manejar borrado de datos
  const handleDeleteAllData = async () => {
    if (deleteConfirmText.toLowerCase() !== 'delete') {
      alert('Por favor, escribe "delete" para confirmar')
      return
    }

    setDeleting(true)
    try {
      await axios.delete('/api/connectors/delete-all-data')
      alert('✅ Todos los datos han sido borrados exitosamente')
      setShowDeleteModal(false)
      setDeleteConfirmText('')
      // Recargar conectores
      await loadConnectors()
    } catch (err) {
      console.error('Error borrando datos:', err)
      alert('❌ Error al borrar datos: ' + (err.response?.data?.detail || err.message))
    } finally {
      setDeleting(false)
    }
  }

  // ✅ Función para manejar análisis
  const handleAnalyze = async () => {
    if (!user?.tenant_id) {
      alert('Error: No se pudo obtener información del usuario')
      return
    }

    try {
      // 1. Verificar si existe información de empresa
      let companyInfo
      try {
        companyInfo = await companySettingsAPI.get(user.tenant_id)
      } catch (err) {
        if (err.response?.status === 404) {
          // No existe información de empresa
          setShowCompanyInfoModal(true)
          return
        }
        throw err
      }

      // 2. Si existe, abrir modal de fechas
      setShowDateRangeModal(true)
    } catch (err) {
      console.error('Error verificando información de empresa:', err)
      alert('Error al verificar información: ' + (err.response?.data?.detail || err.message))
    }
  }

  const handleDateRangeSubmit = async (startDate, endDate) => {
    if (!user?.tenant_id || !user?.id) {
      alert('Error: No se pudo obtener información del usuario')
      return
    }

    setAnalyzing(true)
    try {
      // Verificar disponibilidad de datos primero
      const dataCheck = await analysisAPI.checkData(user.tenant_id, startDate, endDate)
      
      if (!dataCheck.has_data) {
        alert(`⚠️ No hay datos disponibles para el rango seleccionado (${startDate} a ${endDate}).`)
        setShowDateRangeModal(false)
        setAnalyzing(false)
        return
      }

      // Enviar análisis
      const result = await analysisAPI.submit(user.tenant_id, user.id, startDate, endDate)
      
      alert(`✅ ${result.message}\n\nAnálisis ID: ${result.analysis_id || 'N/A'}`)
      setShowDateRangeModal(false)
    } catch (err) {
      const errorMsg = err.response?.data?.detail || err.message || 'Error al enviar análisis'
      alert(`❌ ${errorMsg}`)
      
      // Si el error es que falta información de empresa, mostrar modal
      if (errorMsg.includes('configuración de empresa') || errorMsg.includes('Settings')) {
        setShowCompanyInfoModal(true)
      }
    } finally {
      setAnalyzing(false)
    }
  }

  return (
    <div>
      {/* Header con botones de acción */}
      <div style={{ 
        position: 'relative',
        marginBottom: '64px' 
      }}>
        {/* Botones de acción - Arriba a la derecha */}
        <div style={{
          position: 'absolute',
          top: 0,
          right: 0,
          display: 'flex',
          gap: '12px'
        }}>
          {/* Botón Analizar */}
          <button
            onClick={handleAnalyze}
            style={{
              padding: '10px 20px',
              background: '#3b82f6',
              color: '#ffffff',
              border: 'none',
              borderRadius: '8px',
              fontSize: '14px',
              fontWeight: '600',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              transition: 'all 0.2s'
            }}
            onMouseEnter={(e) => {
              e.currentTarget.style.background = '#2563eb'
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.background = '#3b82f6'
            }}
          >
            <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
            </svg>
            Analizar
          </button>
          
          {/* Botón Borrar Datos */}
          <button
            onClick={() => setShowDeleteModal(true)}
            style={{
              padding: '10px 20px',
              background: '#ef4444',
              color: '#ffffff',
              border: 'none',
              borderRadius: '8px',
              fontSize: '14px',
              fontWeight: '600',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              transition: 'all 0.2s'
            }}
            onMouseEnter={(e) => {
              e.currentTarget.style.background = '#dc2626'
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.background = '#ef4444'
            }}
          >
            <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
            </svg>
            Borrar Datos
          </button>
        </div>

        {/* Título centrado */}
        <div style={{ 
          textAlign: 'center' 
        }}>
          <h1 style={{ 
            fontSize: '48px', 
            fontWeight: '700', 
            color: '#1a202c', 
            marginBottom: '16px',
            letterSpacing: '-1px'
          }}>
            Integrations
          </h1>
          <p style={{ 
            fontSize: '18px', 
            color: '#64748b',
            maxWidth: '600px',
            margin: '0 auto',
            lineHeight: '1.6'
          }}>
            Conecta tus herramientas favoritas para potenciar tus agentes.
          </p>
        </div>
      </div>

      {/* Modal de confirmación para borrar datos */}
      {showDeleteModal && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: 'rgba(0, 0, 0, 0.5)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000
        }}
        onClick={(e) => {
          if (e.target === e.currentTarget) {
            setShowDeleteModal(false)
            setDeleteConfirmText('')
          }
        }}
        >
          <div style={{
            background: '#ffffff',
            borderRadius: '12px',
            padding: '32px',
            maxWidth: '500px',
            width: '90%',
            boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04)'
          }}
          onClick={(e) => e.stopPropagation()}
          >
            <h2 style={{
              fontSize: '24px',
              fontWeight: '700',
              color: '#1a202c',
              marginBottom: '16px'
            }}>
              ⚠️ Borrar Todos los Datos
            </h2>
            <p style={{
              fontSize: '16px',
              color: '#64748b',
              marginBottom: '24px',
              lineHeight: '1.6'
            }}>
              Esta acción es <strong>irreversible</strong>. Se borrarán todos tus datos de:
            </p>
            <ul style={{
              listStyle: 'disc',
              paddingLeft: '24px',
              marginBottom: '24px',
              color: '#64748b',
              fontSize: '14px',
              lineHeight: '1.8'
            }}>
              <li>Documentos</li>
              <li>Chunks</li>
              <li>Conectores y logs de sincronización</li>
              <li>Datos universales (mensajes, eventos, etc.)</li>
              <li>Vectores de Qdrant (la colección se recreará vacía)</li>
            </ul>
            <p style={{
              fontSize: '14px',
              color: '#ef4444',
              marginBottom: '16px',
              fontWeight: '600'
            }}>
              Escribe <strong>"delete"</strong> para confirmar:
            </p>
            <input
              type="text"
              value={deleteConfirmText}
              onChange={(e) => setDeleteConfirmText(e.target.value)}
              placeholder="Escribe 'delete' aquí"
              style={{
                width: '100%',
                padding: '12px 16px',
                border: '2px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '16px',
                marginBottom: '24px',
                boxSizing: 'border-box'
              }}
              onKeyPress={(e) => {
                if (e.key === 'Enter' && deleteConfirmText.toLowerCase() === 'delete') {
                  handleDeleteAllData()
                }
              }}
            />
            <div style={{
              display: 'flex',
              gap: '12px',
              justifyContent: 'flex-end'
            }}>
              <button
                onClick={() => {
                  setShowDeleteModal(false)
                  setDeleteConfirmText('')
                }}
                disabled={deleting}
                style={{
                  padding: '10px 20px',
                  background: '#f1f5f9',
                  color: '#64748b',
                  border: 'none',
                  borderRadius: '8px',
                  fontSize: '14px',
                  fontWeight: '600',
                  cursor: deleting ? 'not-allowed' : 'pointer',
                  opacity: deleting ? 0.6 : 1
                }}
              >
                Cancelar
              </button>
              <button
                onClick={handleDeleteAllData}
                disabled={deleting || deleteConfirmText.toLowerCase() !== 'delete'}
                style={{
                  padding: '10px 20px',
                  background: deleteConfirmText.toLowerCase() === 'delete' && !deleting ? '#ef4444' : '#cbd5e1',
                  color: '#ffffff',
                  border: 'none',
                  borderRadius: '8px',
                  fontSize: '14px',
                  fontWeight: '600',
                  cursor: (deleting || deleteConfirmText.toLowerCase() !== 'delete') ? 'not-allowed' : 'pointer',
                  opacity: (deleting || deleteConfirmText.toLowerCase() !== 'delete') ? 0.6 : 1
                }}
              >
                {deleting ? 'Borrando...' : 'Borrar Todo'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal de información de empresa faltante */}
      {showCompanyInfoModal && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: 'rgba(0, 0, 0, 0.5)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000
        }}
        onClick={() => setShowCompanyInfoModal(false)}
        >
          <div style={{
            background: '#ffffff',
            borderRadius: '12px',
            padding: '32px',
            maxWidth: '500px',
            width: '90%',
            boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04)'
          }}
          onClick={(e) => e.stopPropagation()}
          >
            <h2 style={{
              fontSize: '24px',
              fontWeight: '700',
              color: '#1a202c',
              marginBottom: '16px',
              display: 'flex',
              alignItems: 'center',
              gap: '12px'
            }}>
              <span style={{ fontSize: '32px' }}>⚠️</span>
              Información Requerida
            </h2>
            <p style={{
              fontSize: '16px',
              color: '#64748b',
              marginBottom: '24px',
              lineHeight: '1.6'
            }}>
              Necesitas completar la información de tu empresa antes de solicitar un análisis.
            </p>
            <div style={{
              display: 'flex',
              gap: '12px',
              justifyContent: 'flex-end'
            }}>
              <button
                onClick={() => setShowCompanyInfoModal(false)}
                style={{
                  padding: '10px 20px',
                  background: '#f1f5f9',
                  color: '#64748b',
                  border: 'none',
                  borderRadius: '8px',
                  fontSize: '14px',
                  fontWeight: '600',
                  cursor: 'pointer'
                }}
              >
                Cancelar
              </button>
              <button
                onClick={() => {
                  setShowCompanyInfoModal(false)
                  // Navegar a Settings
                  if (window.setActiveTab) {
                    window.setActiveTab('settings')
                  } else {
                    // Fallback: redirigir manualmente
                    window.location.hash = '#settings'
                  }
                }}
                style={{
                  padding: '10px 20px',
                  background: '#3b82f6',
                  color: '#ffffff',
                  border: 'none',
                  borderRadius: '8px',
                  fontSize: '14px',
                  fontWeight: '600',
                  cursor: 'pointer'
                }}
              >
                Ir a Settings
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal de rango de fechas */}
      <DateRangeModal
        isOpen={showDateRangeModal}
        onClose={() => setShowDateRangeModal(false)}
        onSubmit={handleDateRangeSubmit}
        loading={analyzing}
      />

      {loading && (
        <div style={{
          padding: '12px 20px',
          background: '#f1f5f9',
          border: '1px solid #e2e8f0',
          borderRadius: '8px',
          marginBottom: '24px',
          color: '#64748b',
          fontSize: '14px',
          maxWidth: '1400px',
          margin: '0 auto 24px',
          textAlign: 'center'
        }}>
          Verificando conexiones instaladas...
        </div>
      )}

      {error && (
        <div style={{
          padding: '16px',
          background: '#fee2e2',
          border: '1px solid #fecaca',
          borderRadius: '12px',
          marginBottom: '32px',
          color: '#991b1b',
          fontSize: '14px',
          maxWidth: '1400px',
          margin: '0 auto 32px'
        }}>
          <strong>Error:</strong> {error}
        </div>
      )}

      {/* Integration Cards - 4 per row */}
      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(4, 1fr)',
        gap: '24px',
        maxWidth: '1400px',
        margin: '0 auto'
      }}>
        {availableConnectors.map((connectorInfo) => {
          const installedConnector = getInstalledConnector(connectorInfo.type)
          const isInstalled = installedConnector && installedConnector.is_active
          const isInstalling = installing[connectorInfo.type]
          const isInactive = installedConnector && !installedConnector.is_active

          return (
            <div
              key={connectorInfo.type}
              style={{
                background: '#ffffff',
                border: '1px solid #e2e8f0',
                borderRadius: '12px',
                padding: '24px',
                transition: 'all 0.2s',
                cursor: (connectorInfo.implemented && connectorInfo.operational) ? 'pointer' : 'default',
                opacity: 1, // Todas las cajas activas y coloridas
                boxShadow: '0 1px 3px rgba(0, 0, 0, 0.05)'
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.borderColor = '#cbd5e1'
                e.currentTarget.style.boxShadow = '0 4px 12px rgba(0, 0, 0, 0.1)'
                e.currentTarget.style.transform = 'translateY(-2px)'
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.borderColor = '#e2e8f0'
                e.currentTarget.style.boxShadow = '0 1px 3px rgba(0, 0, 0, 0.05)'
                e.currentTarget.style.transform = 'translateY(0)'
              }}
            >
              {/* Category Badge */}
              <div style={{
                display: 'inline-block',
                padding: '4px 10px',
                borderRadius: '12px',
                fontSize: '11px',
                fontWeight: '600',
                marginBottom: '16px',
                background: '#f1f5f9',
                color: '#64748b',
                textTransform: 'uppercase',
                letterSpacing: '0.5px'
              }}>
                {connectorInfo.category}
              </div>

              {/* Logo */}
              <div style={{
                marginBottom: '20px',
                height: '48px',
                display: 'flex',
                alignItems: 'center',
                position: 'relative'
              }}>
                {connectorInfo.logoUrl ? (
                  <img 
                    src={connectorInfo.logoUrl}
                    alt={`${connectorInfo.name} logo`}
                    style={{
                      height: '48px',
                      width: '48px',
                      objectFit: 'contain',
                      display: 'block',
                      borderRadius: '8px',
                      backgroundColor: connectorInfo.type === 'file' ? '#f1f5f9' : 'transparent'
                    }}
                    onError={(e) => {
                      e.target.style.display = 'none'
                      const fallback = e.target.nextElementSibling
                      if (fallback) fallback.style.display = 'flex'
                    }}
                  />
                ) : (
                  <div 
                    style={{
                      display: 'flex',
                      width: '48px',
                      height: '48px',
                      borderRadius: '8px',
                      background: '#f1f5f9',
                      alignItems: 'center',
                      justifyContent: 'center',
                      color: '#64748b'
                    }}
                  >
                    <svg width="24" height="24" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
                    </svg>
                  </div>
                )}
              </div>

              {/* Title */}
              <h3 style={{
                fontSize: '18px',
                fontWeight: '600',
                color: '#1a202c',
                marginBottom: '8px',
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                flexWrap: 'wrap'
              }}>
                {connectorInfo.name}
                {/* 🔄 Indicador de sincronización en curso */}
                {installedConnector && installedConnector.sync_status === 'syncing' && (
                  <span style={{
                    fontSize: '10px',
                    fontWeight: '600',
                    color: '#3b82f6',
                    background: '#dbeafe',
                    padding: '4px 8px',
                    borderRadius: '12px',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '4px',
                    animation: 'pulse 2s infinite'
                  }}>
                    <span style={{
                      display: 'inline-block',
                      width: '8px',
                      height: '8px',
                      borderRadius: '50%',
                      background: '#3b82f6',
                      animation: 'pulse 1.5s infinite'
                    }}></span>
                    Sincronizando...
                  </span>
                )}
                {!connectorInfo.implemented && (
                  <span style={{
                    fontSize: '10px',
                    fontWeight: '500',
                    color: '#94a3b8',
                    background: '#f1f5f9',
                    padding: '2px 6px',
                    borderRadius: '10px'
                  }}>
                    Próximamente
                  </span>
                )}
              </h3>

              {/* Status Badge */}
              {connectorInfo.implemented && (
                <div style={{
                  display: 'flex',
                  gap: '8px',
                  marginBottom: '12px',
                  flexWrap: 'wrap'
                }}>
                  {connectorInfo.operational ? (
                    <div style={{
                      display: 'inline-block',
                      padding: '4px 10px',
                      borderRadius: '16px',
                      fontSize: '12px',
                      fontWeight: '500',
                      background: isInstalled ? '#d1fae5' : (isInactive ? '#fee2e2' : '#f1f5f9'),
                      color: isInstalled ? '#065f46' : (isInactive ? '#991b1b' : '#64748b')
                    }}>
                      {isInstalled ? '✓ Conectado' : (isInactive ? '⚠ Desactivado' : 'Disponible')}
                    </div>
                  ) : (
                    <div style={{
                      display: 'inline-block',
                      padding: '4px 10px',
                      borderRadius: '16px',
                      fontSize: '12px',
                      fontWeight: '500',
                      background: '#fef3c7',
                      color: '#92400e'
                    }}>
                      ⚠ En desarrollo
                    </div>
                  )}
                </div>
              )}

              {/* Description */}
              <p style={{
                fontSize: '14px',
                color: '#64748b',
                marginBottom: '20px',
                lineHeight: '1.5',
                minHeight: '42px'
              }}>
                {connectorInfo.description}
              </p>

              {/* Action Button */}
              {connectorInfo.implemented && connectorInfo.operational ? (
                <button
                  onClick={() => {
                    if (isInstalled || isInactive) {
                      // Abrir modal de gestión
                      openConnectorModal(installedConnector)
                    } else {
                      installConnector(connectorInfo.type)
                    }
                  }}
                  disabled={isInstalling}
                  style={{
                    width: '100%',
                    padding: '10px 20px',
                    background: '#1a202c',
                    color: '#ffffff',
                    border: 'none',
                    borderRadius: '8px',
                    fontSize: '13px',
                    fontWeight: '500',
                    cursor: isInstalling ? 'not-allowed' : 'pointer',
                    opacity: isInstalling ? 0.6 : 1,
                    transition: 'all 0.2s'
                  }}
                  onMouseEnter={(e) => {
                    if (!isInstalling) {
                      e.currentTarget.style.background = '#2d3748'
                    }
                  }}
                  onMouseLeave={(e) => {
                    if (!isInstalling) {
                      e.currentTarget.style.background = '#1a202c'
                    }
                  }}
                >
                  {isInstalling ? 'Conectando...' : (isInstalled ? 'Gestionar' : (isInactive ? 'Reactivar' : 'Conectar'))}
                </button>
              ) : connectorInfo.implemented && !connectorInfo.operational ? (
                <button
                  disabled
                  style={{
                    width: '100%',
                    padding: '10px 20px',
                    background: '#fef3c7',
                    color: '#92400e',
                    border: 'none',
                    borderRadius: '8px',
                    fontSize: '13px',
                    fontWeight: '500',
                    cursor: 'not-allowed'
                  }}
                >
                  En desarrollo
                </button>
              ) : (
                <button
                  disabled
                  style={{
                    width: '100%',
                    padding: '10px 20px',
                    background: '#f1f5f9',
                    color: '#94a3b8',
                    border: 'none',
                    borderRadius: '8px',
                    fontSize: '13px',
                    fontWeight: '500',
                    cursor: 'not-allowed'
                  }}
                >
                  Próximamente
                </button>
              )}
            </div>
          )
        })}
      </div>

      {/* CSS adicional para animación de pulso */}
      <style>
        {`
          @keyframes pulse {
            0%, 100% { opacity: 0.3; }
            50% { opacity: 0.6; }
          }
          @keyframes pulse-dot {
            0%, 100% { 
              opacity: 1;
              transform: scale(1);
            }
            50% { 
              opacity: 0.5;
              transform: scale(0.8);
            }
          }
        `}
      </style>

      {/* Connector Management Modal */}
      {selectedConnector && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: 'rgba(0, 0, 0, 0.5)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 9999
        }} onClick={closeConnectorModal}>
          <div style={{
            background: '#ffffff',
            borderRadius: '16px',
            padding: '32px',
            maxWidth: '600px',
            width: '90%',
            boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04)',
            maxHeight: '90vh',
            overflowY: 'auto'
          }} onClick={(e) => e.stopPropagation()}>
            {/* Header */}
            <div style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '24px'
            }}>
              <div>
                <h2 style={{
                  fontSize: '24px',
                  fontWeight: '700',
                  color: '#1a202c',
                  margin: 0
                }}>
                  {selectedConnector.name}
                </h2>
                <div style={{
                  display: 'inline-block',
                  padding: '4px 12px',
                  borderRadius: '16px',
                  fontSize: '12px',
                  fontWeight: '600',
                  marginTop: '8px',
                  background: selectedConnector.is_active ? '#d1fae5' : '#fee2e2',
                  color: selectedConnector.is_active ? '#065f46' : '#991b1b'
                }}>
                  {selectedConnector.is_active ? '✓ Activo' : '⚠ Desactivado'}
                </div>
              </div>
              <button
                onClick={closeConnectorModal}
                style={{
                  background: 'none',
                  border: 'none',
                  fontSize: '24px',
                  cursor: 'pointer',
                  color: '#64748b',
                  padding: '4px 8px'
                }}
              >
                ×
              </button>
            </div>

            {/* Warning for inactive connectors */}
            {!selectedConnector.is_active && (
              <div style={{
                background: '#fffbeb',
                border: '1px solid #fcd34d',
                borderRadius: '8px',
                padding: '16px',
                marginBottom: '24px',
                fontSize: '14px',
                color: '#92400e'
              }}>
                <strong>⚠ Conexión desactivada</strong>
                <p style={{ margin: '8px 0 0 0' }}>
                  Las credenciales OAuth han sido eliminadas. Los documentos sincronizados se mantienen guardados.
                </p>
              </div>
            )}

            {/* Sync Progress - ADVANCED WITH LOGS */}
            {/* Mostrar si está sincronizando O si el estado del backend dice que está sincronizando */}
            {(syncing[selectedConnector.id] || selectedConnector.sync_status === 'syncing') && (
              <div style={{ marginBottom: '24px' }}>
                <div style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  marginBottom: '12px'
                }}>
                  <div style={{
                    fontSize: '14px',
                    fontWeight: '600',
                    color: '#64748b'
                  }}>
                    🔄 Sincronización en curso
                  </div>
                  <div style={{
                    fontSize: '12px',
                    color: '#94a3b8',
                    fontStyle: 'italic'
                  }}>
                    Puedes cerrar esta ventana, la sincronización continuará en segundo plano
                  </div>
                </div>
                <SyncProgressBar 
                  connectorId={selectedConnector.id}
                  onComplete={(data) => {
                    setSyncing(prev => ({ ...prev, [selectedConnector.id]: false }))
                    setSyncMessage('✅ Sincronización completada exitosamente')
                    loadConnectors()
                    loadStatsForConnector(selectedConnector.id)
                  }}
                  onError={(error) => {
                    setSyncing(prev => ({ ...prev, [selectedConnector.id]: false }))
                    setSyncMessage('❌ Error en la sincronización')
                  }}
                  onCancel={() => {
                    setSyncing(prev => ({ ...prev, [selectedConnector.id]: false }))
                    setSyncMessage('🛑 Sincronización cancelada')
                    loadConnectors()
                  }}
                />
              </div>
            )}

            {/* Success Message */}
            {syncMessage && !syncing[selectedConnector.id] && syncMessage.includes('✅') && (
              <div style={{
                background: '#d1fae5',
                border: '2px solid #10b981',
                borderRadius: '12px',
                padding: '16px',
                marginBottom: '24px',
                fontSize: '15px',
                fontWeight: '600',
                color: '#065f46',
                display: 'flex',
                alignItems: 'center',
                gap: '8px'
              }}>
                <svg width="20" height="20" fill="currentColor" viewBox="0 0 20 20">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
                </svg>
                {syncMessage}
              </div>
            )}

            {/* Stats - Solo mostrar última sincronización, las métricas ya están en SyncProgressBar */}

            {/* Last Sync */}
            {stats && stats.last_sync_at && (
              <div style={{
                padding: '12px',
                background: '#f8fafc',
                borderRadius: '8px',
                marginBottom: '24px',
                fontSize: '14px',
                color: '#64748b'
              }}>
                <strong>Última sincronización:</strong>{' '}
                {new Date(stats.last_sync_at).toLocaleString('es-ES', {
                  year: 'numeric',
                  month: 'long',
                  day: 'numeric',
                  hour: '2-digit',
                  minute: '2-digit'
                })}
              </div>
            )}

            {/* Max Results Input - Solo para Gmail y Calendar (oculto mientras sincroniza) */}
            {selectedConnector.is_active &&
             !syncing[selectedConnector.id] &&
             (selectedConnector.type === 'gmail' || selectedConnector.type === 'google_calendar') && (
              <div style={{
                marginBottom: '20px',
                padding: '16px',
                background: '#f8fafc',
                borderRadius: '8px',
                border: '1px solid #e2e8f0'
              }}>
                <label style={{
                  display: 'block',
                  marginBottom: '8px',
                  fontSize: '14px',
                  fontWeight: '600',
                  color: '#334155'
                }}>
                  {selectedConnector.type === 'gmail' ? '📧 Número máximo de emails a sincronizar' : '📅 Número máximo de eventos a sincronizar'}
                </label>
                <input
                  type="number"
                  min="1"
                  max="10000"
                  value={maxResults}
                  onChange={(e) => {
                    const value = parseInt(e.target.value) || 200
                    setMaxResults(value > 0 ? value : 200)
                  }}
                  disabled={syncing[selectedConnector.id]}
                  style={{
                    width: '100%',
                    padding: '10px 12px',
                    fontSize: '14px',
                    border: '1px solid #cbd5e1',
                    borderRadius: '6px',
                    background: syncing[selectedConnector.id] ? '#f1f5f9' : '#ffffff',
                    color: syncing[selectedConnector.id] ? '#94a3b8' : '#1e293b'
                  }}
                  placeholder="200"
                />
                <p style={{
                  marginTop: '6px',
                  fontSize: '12px',
                  color: '#64748b'
                }}>
                  {selectedConnector.type === 'gmail' 
                    ? 'Se sincronizarán los últimos X emails más recientes'
                    : 'Se sincronizarán los últimos X eventos más recientes'}
                </p>
              </div>
            )}

            {/* Action Buttons */}
            <div style={{
              display: 'flex',
              gap: '12px',
              marginTop: '24px'
            }}>
              {selectedConnector.is_active ? (
                <>
                  <button
                    onClick={() => {
                      console.log('🖱️ Usuario hizo clic en "Sincronizar ahora"')
                      handleSync(selectedConnector.id)
                    }}
                    disabled={syncing[selectedConnector.id]}
                    style={{
                      flex: 1,
                      padding: '12px 24px',
                      background: syncing[selectedConnector.id] ? '#9ca3af' : '#3b82f6',
                      color: '#ffffff',
                      border: 'none',
                      borderRadius: '8px',
                      fontSize: '14px',
                      fontWeight: '600',
                      cursor: syncing[selectedConnector.id] ? 'not-allowed' : 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: '8px',
                      transition: 'all 0.2s',
                      position: 'relative',
                      overflow: 'hidden'
                    }}
                    onMouseEnter={(e) => {
                      if (!syncing[selectedConnector.id]) {
                        e.currentTarget.style.background = '#2563eb'
                        e.currentTarget.style.transform = 'scale(1.02)'
                      }
                    }}
                    onMouseLeave={(e) => {
                      if (!syncing[selectedConnector.id]) {
                        e.currentTarget.style.background = '#3b82f6'
                        e.currentTarget.style.transform = 'scale(1)'
                      }
                    }}
                  >
                    {/* Efecto de pulso cuando está sincronizando */}
                    {syncing[selectedConnector.id] && (
                      <div style={{
                        position: 'absolute',
                        top: 0,
                        left: 0,
                        right: 0,
                        bottom: 0,
                        background: 'rgba(255, 255, 255, 0.2)',
                        animation: 'pulse 2s ease-in-out infinite'
                      }}></div>
                    )}
                    
                    {syncing[selectedConnector.id] ? (
                      <>
                        <div style={{
                          width: '16px',
                          height: '16px',
                          border: '2px solid #ffffff',
                          borderTop: '2px solid transparent',
                          borderRadius: '50%',
                          animation: 'spin 1s linear infinite',
                          zIndex: 1
                        }}></div>
                        <span style={{ zIndex: 1 }}>Sincronizando...</span>
                      </>
                    ) : (
                      <>
                        <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                        </svg>
                        Sincronizar ahora
                      </>
                    )}
                  </button>
                  <button
                    onClick={() => {
                      handleDisconnect(selectedConnector.id)
                      closeConnectorModal()
                    }}
                    disabled={syncing[selectedConnector.id]}
                    style={{
                      flex: 1,
                      padding: '12px 24px',
                      background: 'transparent',
                      color: '#dc2626',
                      border: '2px solid #dc2626',
                      borderRadius: '8px',
                      fontSize: '14px',
                      fontWeight: '600',
                      cursor: syncing[selectedConnector.id] ? 'not-allowed' : 'pointer',
                      opacity: syncing[selectedConnector.id] ? 0.5 : 1,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: '8px',
                      transition: 'all 0.2s'
                    }}
                    onMouseEnter={(e) => {
                      if (!syncing[selectedConnector.id]) {
                        e.currentTarget.style.background = '#dc2626'
                        e.currentTarget.style.color = '#ffffff'
                      }
                    }}
                    onMouseLeave={(e) => {
                      if (!syncing[selectedConnector.id]) {
                        e.currentTarget.style.background = 'transparent'
                        e.currentTarget.style.color = '#dc2626'
                      }
                    }}
                  >
                    <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" d="M18.364 18.364A9 9 0 005.636 5.636m12.728 12.728A9 9 0 015.636 5.636m12.728 12.728L5.636 5.636" />
                    </svg>
                    Desactivar
                  </button>
                </>
              ) : (
                <button
                  onClick={() => {
                    handleReconnect(selectedConnector)
                  }}
                  style={{
                    width: '100%',
                    padding: '12px 24px',
                    background: '#10b981',
                    color: '#ffffff',
                    border: 'none',
                    borderRadius: '8px',
                    fontSize: '14px',
                    fontWeight: '600',
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    gap: '8px',
                    transition: 'all 0.2s'
                  }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.background = '#059669'
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.background = '#10b981'
                  }}
                >
                  <svg width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z" />
                  </svg>
                  Reconectar
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default Connectors
