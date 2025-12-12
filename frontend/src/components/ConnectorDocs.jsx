import React, { useState, useEffect } from 'react'
import axios from 'axios'

function ConnectorDocs() {
  const [connectors, setConnectors] = useState([])
  const [selectedConnector, setSelectedConnector] = useState(null)
  const [loading, setLoading] = useState(true)

  // Documentación completa de conectores
  const connectorDocs = {
    'google_drive': {
      name: 'Google Drive',
      status: 'operativo',
      statusColor: '#10b981',
      provider: 'Google',
      api: 'Google Drive API v3',
      docsUrl: 'https://developers.google.com/drive/api/v3/about-sdk',
      oauth: {
        scopes: ['https://www.googleapis.com/auth/drive.readonly'],
        redirectUri: 'http://localhost:8000/api/auth/google/callback',
        setupUrl: 'https://console.cloud.google.com/',
        steps: [
          'Ir a Google Cloud Console',
          'Crear proyecto o seleccionar existente',
          'Habilitar "Google Drive API"',
          'Crear credenciales OAuth 2.0 (Aplicación web)',
          'Configurar URI de redirección autorizados',
          'Obtener Client ID y Client Secret'
        ]
      },
      permissions: {
        available: ['Viewer', 'Commenter', 'Editor', 'Owner'],
        structure: {
          users: ['user@example.com'],
          groups: ['group@example.com'],
          roles: ['viewer', 'editor']
        }
      },
      fileTypes: ['PDF', 'Google Docs', 'Google Sheets', 'Google Slides', 'Office', 'Imágenes'],
      limits: {
        rateLimit: '1000 requests/100 segundos/usuario',
        maxSize: '5TB por archivo',
        dailyQueries: '1,000,000,000'
      },
      sync: {
        full: 'Todos los archivos',
        incremental: 'Solo modificados desde última sync',
        frequency: 'Cada 15 minutos recomendado'
      },
      envVars: [
        'GOOGLE_CLIENT_ID',
        'GOOGLE_CLIENT_SECRET',
        'GOOGLE_REDIRECT_URI'
      ]
    },
    'notion': {
      name: 'Notion',
      status: 'operativo',
      statusColor: '#10b981',
      provider: 'Notion Labs',
      api: 'Notion API',
      docsUrl: 'https://developers.notion.com/reference/intro',
      oauth: {
        scopes: ['read'],
        redirectUri: 'http://localhost:8000/api/auth/notion/callback',
        setupUrl: 'https://www.notion.so/my-integrations',
        steps: [
          'Ir a Notion Integrations',
          'Crear nueva integración (Public integration para OAuth)',
          'Asociar workspace',
          'Configurar OAuth domain y Redirect URI',
          'Obtener OAuth client ID y client secret'
        ]
      },
      permissions: {
        available: ['Read', 'Update', 'Insert', 'Comments'],
        structure: {
          users: ['user@example.com'],
          workspace_id: 'workspace_uuid',
          permissions: ['read', 'update']
        }
      },
      fileTypes: ['Páginas', 'Bases de datos', 'Bloques', 'Markdown'],
      limits: {
        rateLimit: '3 requests/segundo',
        maxSize: 'Sin límite específico',
        pagesPerQuery: '100 (paginación disponible)'
      },
      sync: {
        full: 'Todas las páginas accesibles',
        incremental: 'Por last_edited_time',
        frequency: 'Cada 30 minutos recomendado'
      },
      envVars: [
        'NOTION_CLIENT_ID',
        'NOTION_CLIENT_SECRET',
        'NOTION_REDIRECT_URI'
      ]
    },
    'slack': {
      name: 'Slack',
      status: 'operativo',
      statusColor: '#10b981',
      provider: 'Slack Technologies',
      api: 'Slack Web API',
      docsUrl: 'https://api.slack.com/',
      oauth: {
        scopes: ['files:read', 'channels:read', 'groups:read', 'im:read', 'mpim:read'],
        redirectUri: 'https://TU_DOMINIO/api/connectors/callback',
        setupUrl: 'https://api.slack.com/apps',
        steps: [
          'Ir a Slack API Apps',
          'Crear nueva app',
          'Configurar OAuth & Permissions',
          'Agregar Redirect URLs (debe coincidir con SLACK_REDIRECT_URI en .env)',
          'Agregar los scopes necesarios: files:read, channels:read, groups:read, im:read, mpim:read',
          'Instalar app en workspace',
          'Obtener Client ID y Client Secret'
        ]
      },
      permissions: {
        available: ['Read files', 'Read channels', 'Read private channels', 'Read DMs'],
        structure: {
          channels: ['C1234567890'],
          users: ['U1234567890'],
          workspace_id: 'T1234567890'
        }
      },
      fileTypes: ['Archivos compartidos', 'Mensajes', 'Hilos', 'Adjuntos'],
      limits: {
        rateLimit: '20-50 requests/minuto (según tier)',
        maxSize: '1GB por archivo',
        messagesPerQuery: '1000 (paginación)'
      },
      sync: {
        full: 'Todos los archivos y mensajes accesibles',
        incremental: 'Por timestamp',
        frequency: 'Cada 15 minutos recomendado'
      },
      envVars: [
        'SLACK_CLIENT_ID',
        'SLACK_CLIENT_SECRET',
        'SLACK_REDIRECT_URI',
        'SLACK_BOT_TOKEN'
      ]
    },
    'onedrive': {
      name: 'Microsoft OneDrive',
      status: 'pendiente',
      statusColor: '#6b7280',
      provider: 'Microsoft',
      api: 'Microsoft Graph API',
      docsUrl: 'https://docs.microsoft.com/en-us/graph/api/resources/onedrive',
      oauth: {
        scopes: ['Files.Read.All', 'Sites.Read.All', 'User.Read'],
        redirectUri: 'http://localhost:8000/api/auth/onedrive/callback',
        setupUrl: 'https://portal.azure.com/',
        steps: [
          'Ir a Azure Portal',
          'Azure Active Directory → App registrations',
          'Nueva registración',
          'Configurar Redirect URI',
          'API permissions → Agregar scopes',
          'Certificates & secrets → Crear client secret',
          'Obtener Application ID, Tenant ID y Client Secret'
        ]
      },
      permissions: {
        available: ['Read', 'ReadWrite', 'ReadWriteAll'],
        structure: {
          users: ['user@example.com'],
          groups: ['group@example.com'],
          roles: ['read', 'write']
        }
      },
      fileTypes: ['Office 365', 'PDF', 'Imágenes', 'Office tradicional'],
      limits: {
        rateLimit: '10,000 requests/10 minutos',
        maxSize: '100GB por archivo',
        storagePerUser: '1TB (OneDrive Business)'
      },
      sync: {
        full: 'Todos los archivos del usuario',
        incremental: 'Por lastModifiedDateTime',
        frequency: 'Cada 15 minutos recomendado'
      },
      envVars: [
        'ONEDRIVE_CLIENT_ID',
        'ONEDRIVE_CLIENT_SECRET',
        'ONEDRIVE_TENANT_ID',
        'ONEDRIVE_REDIRECT_URI'
      ]
    },
    'sharepoint': {
      name: 'Microsoft SharePoint',
      status: 'pendiente',
      statusColor: '#6b7280',
      provider: 'Microsoft',
      api: 'Microsoft Graph API (SharePoint)',
      docsUrl: 'https://docs.microsoft.com/en-us/graph/api/resources/sharepoint',
      oauth: {
        scopes: ['Sites.Read.All', 'Files.Read.All'],
        redirectUri: 'http://localhost:8000/api/auth/sharepoint/callback',
        setupUrl: 'https://portal.azure.com/',
        steps: [
          'Similar a OneDrive',
          'Usar scopes de SharePoint'
        ]
      },
      permissions: {
        available: ['Read', 'ReadWrite', 'FullControl'],
        structure: {
          users: ['user@example.com'],
          groups: ['group@example.com'],
          roles: ['read', 'write', 'fullcontrol']
        }
      },
      fileTypes: ['Documentos SharePoint', 'Listas', 'Bibliotecas', 'Sitios'],
      limits: {
        rateLimit: '10,000 requests/10 minutos',
        maxSize: 'Variable',
        storagePerSite: '25TB (SharePoint Online)'
      },
      sync: {
        full: 'Todos los documentos del sitio',
        incremental: 'Por fecha de modificación',
        frequency: 'Cada 15 minutos recomendado'
      },
      envVars: [
        'SHAREPOINT_CLIENT_ID',
        'SHAREPOINT_CLIENT_SECRET',
        'SHAREPOINT_TENANT_ID',
        'SHAREPOINT_REDIRECT_URI'
      ]
    },
    'microsoft_teams': {
      name: 'Microsoft Teams',
      status: 'pendiente',
      statusColor: '#6b7280',
      provider: 'Microsoft',
      api: 'Microsoft Graph API (Teams)',
      docsUrl: 'https://docs.microsoft.com/en-us/graph/api/resources/teams-api-overview',
      oauth: {
        scopes: ['ChannelMessage.Read.All', 'Files.Read.All', 'Team.ReadBasic.All'],
        redirectUri: 'http://localhost:8000/api/auth/teams/callback',
        setupUrl: 'https://portal.azure.com/',
        steps: [
          'Similar a OneDrive',
          'Usar scopes de Teams'
        ]
      },
      permissions: {
        available: ['Read messages', 'Read files', 'Read team info'],
        structure: {
          teams: ['team_id'],
          channels: ['channel_id'],
          users: ['user@example.com']
        }
      },
      fileTypes: ['Mensajes', 'Archivos compartidos', 'Canales'],
      limits: {
        rateLimit: '10,000 requests/10 minutos',
        maxSize: 'Variable',
        messagesPerQuery: '50 (paginación)'
      },
      sync: {
        full: 'Todos los mensajes y archivos',
        incremental: 'Por timestamp',
        frequency: 'Cada 15 minutos recomendado'
      },
      envVars: [
        'TEAMS_CLIENT_ID',
        'TEAMS_CLIENT_SECRET',
        'TEAMS_TENANT_ID',
        'TEAMS_REDIRECT_URI'
      ]
    },
    'dropbox': {
      name: 'Dropbox',
      status: 'pendiente',
      statusColor: '#6b7280',
      provider: 'Dropbox Inc.',
      api: 'Dropbox API v2',
      docsUrl: 'https://www.dropbox.com/developers/documentation',
      oauth: {
        scopes: ['files.content.read', 'files.metadata.read', 'sharing.read'],
        redirectUri: 'http://localhost:8000/api/auth/dropbox/callback',
        setupUrl: 'https://www.dropbox.com/developers/apps',
        steps: [
          'Ir a Dropbox App Console',
          'Create app (Dropbox API, Full Dropbox access)',
          'Configurar OAuth 2 Redirect URI',
          'Obtener App key y App secret'
        ]
      },
      permissions: {
        available: ['Read', 'ReadWrite', 'Sharing'],
        structure: {
          users: ['user@example.com'],
          folders: ['folder_path'],
          permissions: ['read', 'write', 'share']
        }
      },
      fileTypes: ['Todos los tipos de archivo'],
      limits: {
        rateLimit: 'Variable según plan',
        maxSize: '350GB por archivo',
        storagePerAccount: 'Variable según plan'
      },
      sync: {
        full: 'Todos los archivos',
        incremental: 'Por fecha de modificación',
        frequency: 'Cada 15 minutos recomendado'
      },
      envVars: [
        'DROPBOX_CLIENT_ID',
        'DROPBOX_CLIENT_SECRET',
        'DROPBOX_REDIRECT_URI'
      ]
    },
    'github': {
      name: 'GitHub',
      status: 'pendiente',
      statusColor: '#6b7280',
      provider: 'GitHub (Microsoft)',
      api: 'GitHub REST API / GraphQL API',
      docsUrl: 'https://docs.github.com/en/rest',
      oauth: {
        scopes: ['repo', 'read:org', 'read:user'],
        redirectUri: 'http://localhost:8000/api/auth/github/callback',
        setupUrl: 'https://github.com/settings/developers',
        steps: [
          'Ir a GitHub Developer Settings',
          'OAuth Apps → New OAuth App',
          'Configurar Application name y Homepage URL',
          'Authorization callback URL',
          'Obtener Client ID y Client Secret'
        ]
      },
      permissions: {
        available: ['Read repositories', 'Read issues', 'Read pull requests', 'Read documentation'],
        structure: {
          repositories: ['owner/repo'],
          organizations: ['org_name'],
          users: ['username']
        }
      },
      fileTypes: ['Código fuente', 'Markdown', 'Documentación', 'Issues', 'PRs'],
      limits: {
        rateLimit: '5000 requests/hora (autenticado)',
        maxSize: 'Sin límite específico',
        fileSizeMax: '100MB por archivo'
      },
      sync: {
        full: 'Todos los repositorios accesibles',
        incremental: 'Por fecha de commit',
        frequency: 'Cada 30 minutos recomendado'
      },
      envVars: [
        'GITHUB_CLIENT_ID',
        'GITHUB_CLIENT_SECRET',
        'GITHUB_REDIRECT_URI'
      ]
    },
    'gitlab': {
      name: 'GitLab',
      status: 'pendiente',
      statusColor: '#6b7280',
      provider: 'GitLab Inc.',
      api: 'GitLab API v4',
      docsUrl: 'https://docs.gitlab.com/ee/api/',
      oauth: {
        scopes: ['read_api', 'read_repository', 'read_user'],
        redirectUri: 'http://localhost:8000/api/auth/gitlab/callback',
        setupUrl: 'https://gitlab.com/-/profile/applications',
        steps: [
          'Ir a GitLab Applications',
          'Crear nueva aplicación',
          'Configurar Redirect URI',
          'Seleccionar scopes',
          'Obtener Application ID y Secret'
        ]
      },
      permissions: {
        available: ['Read API', 'Read Repository', 'Read User'],
        structure: {
          projects: ['project_id'],
          groups: ['group_id'],
          users: ['user_id']
        }
      },
      fileTypes: ['Código fuente', 'Documentación', 'Issues', 'Merge Requests'],
      limits: {
        rateLimit: 'Variable según instancia',
        maxSize: 'Variable',
        requestsPerMinute: 'Variable'
      },
      sync: {
        full: 'Todos los proyectos accesibles',
        incremental: 'Por fecha de actualización',
        frequency: 'Cada 30 minutos recomendado'
      },
      envVars: [
        'GITLAB_CLIENT_ID',
        'GITLAB_CLIENT_SECRET',
        'GITLAB_REDIRECT_URI'
      ]
    },
    'jira': {
      name: 'Jira',
      status: 'pendiente',
      statusColor: '#6b7280',
      provider: 'Atlassian',
      api: 'Jira REST API',
      docsUrl: 'https://developer.atlassian.com/cloud/jira/platform/rest/v3/',
      oauth: {
        scopes: ['read:jira-work', 'read:jira-user'],
        redirectUri: 'http://localhost:8000/api/auth/jira/callback',
        setupUrl: 'https://developer.atlassian.com/console/myapps/',
        steps: [
          'Ir a Atlassian Developer Console',
          'Create app (OAuth 2.0)',
          'Configurar Authorization callback URL',
          'Agregar scopes',
          'Obtener Client ID y Client Secret'
        ]
      },
      permissions: {
        available: ['Read issues', 'Read projects', 'Read users'],
        structure: {
          projects: ['project_key'],
          users: ['user@example.com'],
          roles: ['viewer', 'developer']
        }
      },
      fileTypes: ['Issues', 'Projects', 'Comments', 'Attachments'],
      limits: {
        rateLimit: 'Variable según plan',
        maxSize: 'Variable',
        requestsPerMinute: 'Variable'
      },
      sync: {
        full: 'Todos los issues y proyectos',
        incremental: 'Por fecha de actualización',
        frequency: 'Cada 30 minutos recomendado'
      },
      envVars: [
        'JIRA_CLIENT_ID',
        'JIRA_CLIENT_SECRET',
        'JIRA_SITE_URL',
        'JIRA_REDIRECT_URI'
      ]
    },
    'confluence': {
      name: 'Confluence',
      status: 'pendiente',
      statusColor: '#6b7280',
      provider: 'Atlassian',
      api: 'Confluence REST API',
      docsUrl: 'https://developer.atlassian.com/cloud/confluence/rest/v1/',
      oauth: {
        scopes: ['read:confluence-content.all', 'read:confluence-space.summary'],
        redirectUri: 'http://localhost:8000/api/auth/confluence/callback',
        setupUrl: 'https://developer.atlassian.com/console/myapps/',
        steps: [
          'Similar a Jira',
          'Usar scopes de Confluence'
        ]
      },
      permissions: {
        available: ['Read content', 'Read spaces', 'Read users'],
        structure: {
          spaces: ['space_key'],
          users: ['user@example.com'],
          permissions: ['read', 'view']
        }
      },
      fileTypes: ['Páginas', 'Espacios', 'Comentarios', 'Adjuntos'],
      limits: {
        rateLimit: 'Variable según plan',
        maxSize: 'Variable',
        pagesPerQuery: '25 (paginación)'
      },
      sync: {
        full: 'Todas las páginas accesibles',
        incremental: 'Por fecha de actualización',
        frequency: 'Cada 30 minutos recomendado'
      },
      envVars: [
        'CONFLUENCE_CLIENT_ID',
        'CONFLUENCE_CLIENT_SECRET',
        'CONFLUENCE_SITE_URL',
        'CONFLUENCE_REDIRECT_URI'
      ]
    },
    'airtable': {
      name: 'Airtable',
      status: 'pendiente',
      statusColor: '#6b7280',
      provider: 'Airtable Inc.',
      api: 'Airtable API',
      docsUrl: 'https://airtable.com/api',
      oauth: {
        scopes: [],
        redirectUri: 'N/A (usa API keys)',
        setupUrl: 'https://airtable.com/create/tokens',
        steps: [
          'Ir a Airtable Account',
          'Create personal access token',
          'Seleccionar bases y permisos',
          'Obtener API key'
        ],
        note: 'Airtable usa API keys en lugar de OAuth2'
      },
      permissions: {
        available: ['Read', 'Write', 'Comment'],
        structure: {
          bases: ['base_id'],
          tables: ['table_id'],
          permissions: ['read', 'write']
        }
      },
      fileTypes: ['Bases de datos', 'Registros', 'Tablas'],
      limits: {
        rateLimit: '5 requests/segundo',
        maxSize: 'Variable',
        recordsPerQuery: '100 (paginación)'
      },
      sync: {
        full: 'Todas las bases accesibles',
        incremental: 'Por fecha de modificación',
        frequency: 'Cada 30 minutos recomendado'
      },
      envVars: [
        'AIRTABLE_API_KEY',
        'AIRTABLE_BASE_ID'
      ]
    },
    'hubspot': {
      name: 'HubSpot',
      status: 'pendiente',
      statusColor: '#6b7280',
      provider: 'HubSpot Inc.',
      api: 'HubSpot API',
      docsUrl: 'https://developers.hubspot.com/docs/api/overview',
      oauth: {
        scopes: ['content', 'files'],
        redirectUri: 'http://localhost:8000/api/auth/hubspot/callback',
        setupUrl: 'https://app.hubspot.com/private-apps',
        steps: [
          'Ir a HubSpot Private Apps',
          'Create private app',
          'Seleccionar scopes',
          'Obtener Client ID y Client Secret'
        ]
      },
      permissions: {
        available: ['Read content', 'Read files', 'Read contacts'],
        structure: {
          portals: ['portal_id'],
          users: ['user_id'],
          permissions: ['read', 'write']
        }
      },
      fileTypes: ['Content', 'Files', 'Contacts', 'Deals'],
      limits: {
        rateLimit: 'Variable según plan',
        maxSize: 'Variable',
        requestsPerDay: 'Variable'
      },
      sync: {
        full: 'Todo el contenido accesible',
        incremental: 'Por fecha de modificación',
        frequency: 'Cada 30 minutos recomendado'
      },
      envVars: [
        'HUBSPOT_CLIENT_ID',
        'HUBSPOT_CLIENT_SECRET',
        'HUBSPOT_REDIRECT_URI'
      ]
    },
    'salesforce': {
      name: 'Salesforce',
      status: 'pendiente',
      statusColor: '#6b7280',
      provider: 'Salesforce',
      api: 'Salesforce REST API',
      docsUrl: 'https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/',
      oauth: {
        scopes: ['api', 'refresh_token'],
        redirectUri: 'http://localhost:8000/api/auth/salesforce/callback',
        setupUrl: 'https://login.salesforce.com/',
        steps: [
          'Ir a Salesforce Setup',
          'App Manager → New Connected App',
          'Configurar OAuth settings',
          'Seleccionar scopes',
          'Obtener Consumer Key y Consumer Secret'
        ]
      },
      permissions: {
        available: ['Read', 'Write', 'Full access'],
        structure: {
          orgs: ['org_id'],
          users: ['user_id'],
          objects: ['object_name']
        }
      },
      fileTypes: ['Objects', 'Files', 'Documents', 'Attachments'],
      limits: {
        rateLimit: 'Variable según edición',
        maxSize: 'Variable',
        requestsPerDay: 'Variable'
      },
      sync: {
        full: 'Todos los objetos accesibles',
        incremental: 'Por fecha de modificación',
        frequency: 'Cada 30 minutos recomendado'
      },
      envVars: [
        'SALESFORCE_CLIENT_ID',
        'SALESFORCE_CLIENT_SECRET',
        'SALESFORCE_REDIRECT_URI',
        'SALESFORCE_INSTANCE_URL'
      ]
    },
    'zendesk': {
      name: 'Zendesk',
      status: 'pendiente',
      statusColor: '#6b7280',
      provider: 'Zendesk Inc.',
      api: 'Zendesk API v2',
      docsUrl: 'https://developer.zendesk.com/api-reference',
      oauth: {
        scopes: [],
        redirectUri: 'N/A (usa API token)',
        setupUrl: 'https://your-subdomain.zendesk.com/admin/apps-integrations/apis/zendesk-api',
        steps: [
          'Ir a Zendesk Admin → APIs',
          'API → Settings',
          'Token Access → Enable',
          'Agregar API token',
          'Obtener API token'
        ],
        note: 'Zendesk usa API token (Basic Auth) o OAuth2'
      },
      permissions: {
        available: ['Read tickets', 'Read articles', 'Read users'],
        structure: {
          organizations: ['org_id'],
          users: ['user_id'],
          tickets: ['ticket_id']
        }
      },
      fileTypes: ['Tickets', 'Articles', 'Attachments', 'Comments'],
      limits: {
        rateLimit: '700 requests/minuto',
        maxSize: 'Variable',
        ticketsPerQuery: '100 (paginación)'
      },
      sync: {
        full: 'Todos los tickets y artículos',
        incremental: 'Por fecha de actualización',
        frequency: 'Cada 30 minutos recomendado'
      },
      envVars: [
        'ZENDESK_SUBDOMAIN',
        'ZENDESK_EMAIL',
        'ZENDESK_API_TOKEN'
      ]
    }
  }

  useEffect(() => {
    // Cargar lista de conectores disponibles
    const loadConnectors = async () => {
      try {
        const response = await axios.get('/api/connectors/')
        setConnectors(response.data.connectors || [])
      } catch (error) {
        console.error('Error loading connectors:', error)
      } finally {
        setLoading(false)
      }
    }
    loadConnectors()
  }, [])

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

  const connectorList = Object.keys(connectorDocs).map(key => ({
    key,
    ...connectorDocs[key]
  }))

  return (
    <div style={{ padding: '40px', maxWidth: '1400px', margin: '0 auto' }}>
      {/* Header */}
      <div style={{ marginBottom: '48px' }}>
        <h1 style={{
          fontSize: '36px',
          fontWeight: '700',
          color: '#1a202c',
          marginBottom: '12px'
        }}>
          Documentación de Conectores
        </h1>
        <p style={{
          fontSize: '16px',
          color: '#64748b',
          lineHeight: '1.6'
        }}>
          Guía completa de configuración, permisos y uso de todos los conectores disponibles.
        </p>
      </div>

      <div style={{ display: 'flex', gap: '32px' }}>
        {/* Sidebar - Lista de conectores */}
        <aside style={{
          width: '300px',
          flexShrink: 0
        }}>
          <div style={{
            background: '#ffffff',
            border: '1px solid #e2e8f0',
            borderRadius: '12px',
            padding: '20px',
            position: 'sticky',
            top: '20px',
            maxHeight: 'calc(100vh - 40px)',
            overflowY: 'auto'
          }}>
            <h2 style={{
              fontSize: '18px',
              fontWeight: '600',
              color: '#1a202c',
              marginBottom: '16px'
            }}>
              Conectores
            </h2>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              {connectorList.map((connector) => (
                <button
                  key={connector.key}
                  onClick={() => setSelectedConnector(connector.key)}
                  style={{
                    padding: '12px 16px',
                    borderRadius: '8px',
                    border: 'none',
                    background: selectedConnector === connector.key ? '#f1f5f9' : 'transparent',
                    color: selectedConnector === connector.key ? '#1a202c' : '#64748b',
                    fontSize: '14px',
                    fontWeight: selectedConnector === connector.key ? '600' : '500',
                    textAlign: 'left',
                    cursor: 'pointer',
                    transition: 'all 0.2s',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between'
                  }}
                  onMouseEnter={(e) => {
                    if (selectedConnector !== connector.key) {
                      e.currentTarget.style.background = '#f8fafc'
                    }
                  }}
                  onMouseLeave={(e) => {
                    if (selectedConnector !== connector.key) {
                      e.currentTarget.style.background = 'transparent'
                    }
                  }}
                >
                  <span>{connector.name}</span>
                  {getStatusBadge(connector.status)}
                </button>
              ))}
            </div>
          </div>
        </aside>

        {/* Main Content - Documentación */}
        <main style={{ flex: 1 }}>
          {selectedConnector && connectorDocs[selectedConnector] ? (
            <div style={{
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: '12px',
              padding: '40px'
            }}>
              {(() => {
                const doc = connectorDocs[selectedConnector]
                return (
                  <>
                    {/* Header del conector */}
                    <div style={{ marginBottom: '32px', paddingBottom: '24px', borderBottom: '1px solid #e2e8f0' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '16px', marginBottom: '16px' }}>
                        <h2 style={{
                          fontSize: '28px',
                          fontWeight: '700',
                          color: '#1a202c'
                        }}>
                          {doc.name}
                        </h2>
                        {getStatusBadge(doc.status)}
                      </div>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '16px', fontSize: '14px', color: '#64748b' }}>
                        <span><strong>Proveedor:</strong> {doc.provider}</span>
                        <span><strong>API:</strong> {doc.api}</span>
                        <a
                          href={doc.docsUrl}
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

                    {/* OAuth2 Configuration */}
                    <section style={{ marginBottom: '32px' }}>
                      <h3 style={{
                        fontSize: '20px',
                        fontWeight: '600',
                        color: '#1a202c',
                        marginBottom: '16px'
                      }}>
                        Configuración OAuth2
                      </h3>
                      <div style={{
                        background: '#f8fafc',
                        border: '1px solid #e2e8f0',
                        borderRadius: '8px',
                        padding: '20px'
                      }}>
                        <div style={{ marginBottom: '16px' }}>
                          <strong style={{ color: '#1a202c', display: 'block', marginBottom: '8px' }}>
                            Scopes Requeridos:
                          </strong>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                            {doc.oauth.scopes.map((scope, idx) => (
                              <code key={idx} style={{
                                padding: '4px 8px',
                                background: '#ffffff',
                                border: '1px solid #e2e8f0',
                                borderRadius: '4px',
                                fontSize: '12px',
                                color: '#1a202c'
                              }}>
                                {scope}
                              </code>
                            ))}
                          </div>
                        </div>
                        <div style={{ marginBottom: '16px' }}>
                          <strong style={{ color: '#1a202c', display: 'block', marginBottom: '8px' }}>
                            Redirect URI:
                          </strong>
                          <code style={{
                            padding: '4px 8px',
                            background: '#ffffff',
                            border: '1px solid #e2e8f0',
                            borderRadius: '4px',
                            fontSize: '12px',
                            color: '#1a202c',
                            display: 'inline-block'
                          }}>
                            {doc.oauth.redirectUri}
                          </code>
                        </div>
                        <div style={{ marginBottom: '16px' }}>
                          <strong style={{ color: '#1a202c', display: 'block', marginBottom: '8px' }}>
                            Pasos de Configuración:
                          </strong>
                          <ol style={{
                            margin: '8px 0',
                            paddingLeft: '24px',
                            color: '#475569',
                            lineHeight: '1.8'
                          }}>
                            {doc.oauth.steps.map((step, idx) => (
                              <li key={idx}>{step}</li>
                            ))}
                          </ol>
                        </div>
                        {doc.oauth.note && (
                          <div style={{
                            padding: '12px',
                            background: '#fef3c7',
                            border: '1px solid #fde68a',
                            borderRadius: '6px',
                            fontSize: '13px',
                            color: '#92400e'
                          }}>
                            <strong>Nota:</strong> {doc.oauth.note}
                          </div>
                        )}
                        <div style={{ marginTop: '16px' }}>
                          <a
                            href={doc.oauth.setupUrl}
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

                    {/* Permisos */}
                    <section style={{ marginBottom: '32px' }}>
                      <h3 style={{
                        fontSize: '20px',
                        fontWeight: '600',
                        color: '#1a202c',
                        marginBottom: '16px'
                      }}>
                        Permisos y ACL
                      </h3>
                      <div style={{
                        background: '#f8fafc',
                        border: '1px solid #e2e8f0',
                        borderRadius: '8px',
                        padding: '20px'
                      }}>
                        <div style={{ marginBottom: '16px' }}>
                          <strong style={{ color: '#1a202c', display: 'block', marginBottom: '8px' }}>
                            Permisos Disponibles:
                          </strong>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                            {doc.permissions.available.map((perm, idx) => (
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
                            color: '#1a202c'
                          }}>
                            {JSON.stringify(doc.permissions.structure, null, 2)}
                          </pre>
                        </div>
                      </div>
                    </section>

                    {/* Variables de Entorno */}
                    <section style={{ marginBottom: '32px' }}>
                      <h3 style={{
                        fontSize: '20px',
                        fontWeight: '600',
                        color: '#1a202c',
                        marginBottom: '16px'
                      }}>
                        Variables de Entorno
                      </h3>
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
                          margin: 0
                        }}>
                          {doc.envVars.map(envVar => `${envVar}=tu_valor_aqui`).join('\n')}
                        </pre>
                      </div>
                    </section>

                    {/* Límites y Cuotas */}
                    <section style={{ marginBottom: '32px' }}>
                      <h3 style={{
                        fontSize: '20px',
                        fontWeight: '600',
                        color: '#1a202c',
                        marginBottom: '16px'
                      }}>
                        Límites y Cuotas
                      </h3>
                      <div style={{
                        background: '#f8fafc',
                        border: '1px solid #e2e8f0',
                        borderRadius: '8px',
                        padding: '20px'
                      }}>
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
                          {Object.entries(doc.limits).map(([key, value]) => (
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

                    {/* Sincronización */}
                    <section>
                      <h3 style={{
                        fontSize: '20px',
                        fontWeight: '600',
                        color: '#1a202c',
                        marginBottom: '16px'
                      }}>
                        Sincronización
                      </h3>
                      <div style={{
                        background: '#f8fafc',
                        border: '1px solid #e2e8f0',
                        borderRadius: '8px',
                        padding: '20px'
                      }}>
                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '16px' }}>
                          <div>
                            <strong style={{ color: '#1a202c', display: 'block', marginBottom: '4px' }}>
                              Full Sync:
                            </strong>
                            <span style={{ color: '#475569', fontSize: '14px' }}>{doc.sync.full}</span>
                          </div>
                          <div>
                            <strong style={{ color: '#1a202c', display: 'block', marginBottom: '4px' }}>
                              Incremental:
                            </strong>
                            <span style={{ color: '#475569', fontSize: '14px' }}>{doc.sync.incremental}</span>
                          </div>
                          <div>
                            <strong style={{ color: '#1a202c', display: 'block', marginBottom: '4px' }}>
                              Frecuencia:
                            </strong>
                            <span style={{ color: '#475569', fontSize: '14px' }}>{doc.sync.frequency}</span>
                          </div>
                        </div>
                      </div>
                    </section>
                  </>
                )
              })()}
            </div>
          ) : (
            <div style={{
              background: '#ffffff',
              border: '1px solid #e2e8f0',
              borderRadius: '12px',
              padding: '80px 40px',
              textAlign: 'center'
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
          )}
        </main>
      </div>
    </div>
  )
}

export default ConnectorDocs

