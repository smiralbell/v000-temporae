/**
 * Centralized connector documentation data
 * Structure matches the requirements for the connector documentation page
 */

export const connectorsDocs = [
  {
    id: 'google-drive',
    name: 'Google Drive',
    status: 'operativo',
    description: 'Conecta con Google Drive para sincronizar y acceder a documentos, hojas de cálculo, presentaciones y archivos almacenados en la nube de Google.',
    provider: 'Google',
    api: 'Google Drive API v3',
    docsUrl: 'https://developers.google.com/drive/api/v3/about-sdk',
    steps: [
      'Ir a Google Cloud Console (https://console.cloud.google.com/)',
      'Crear un nuevo proyecto o seleccionar uno existente',
      'Habilitar la "Google Drive API" desde la biblioteca de APIs',
      'Ir a Credentials → Create Credentials → OAuth 2.0 Client ID',
      'Seleccionar "Web application" como tipo de aplicación',
      'Configurar "Authorized redirect URIs" con: http://localhost:8000/api/auth/google/callback',
      'Guardar y copiar el Client ID y Client Secret generados',
      'Configurar las variables de entorno en el backend con los valores obtenidos'
    ],
    scopes: [
      'https://www.googleapis.com/auth/drive.readonly',
      'https://www.googleapis.com/auth/drive.file'
    ],
    setupUrl: 'https://console.cloud.google.com/',
    redirectUri: 'http://localhost:8000/api/auth/google/callback',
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
    ],
    examples: [
      {
        title: 'Sincronizar carpeta específica',
        code: `POST /api/connectors/google-drive/sync
{
  "folder_id": "1a2b3c4d5e6f7g8h",
  "sync_type": "incremental"
}`
      },
      {
        title: 'Obtener lista de archivos',
        code: `GET /api/connectors/google-drive/files?folder_id=1a2b3c4d5e6f7g8h`
      }
    ]
  },
  {
    id: 'notion',
    name: 'Notion',
    status: 'operativo',
    description: 'Integración con Notion para acceder a páginas, bases de datos y contenido estructurado de tus workspaces.',
    provider: 'Notion Labs',
    api: 'Notion API',
    docsUrl: 'https://developers.notion.com/reference/intro',
    steps: [
      'Ir a Notion Integrations (https://www.notion.so/my-integrations)',
      'Crear nueva integración (Public integration para OAuth)',
      'Asociar el workspace donde quieres usar la integración',
      'Configurar OAuth domain y Redirect URI',
      'Copiar el OAuth client ID y client secret',
      'Configurar las variables de entorno en el backend'
    ],
    scopes: ['read'],
    setupUrl: 'https://www.notion.so/my-integrations',
    redirectUri: 'http://localhost:8000/api/auth/notion/callback',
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
    ],
    examples: []
  },
  {
    id: 'slack',
    name: 'Slack',
    status: 'operativo',
    description: 'Conecta con Slack para sincronizar archivos compartidos, mensajes y contenido de canales y conversaciones privadas.',
    provider: 'Slack Technologies',
    api: 'Slack Web API',
    docsUrl: 'https://api.slack.com/',
    steps: [
      'Ir a Slack API Apps (https://api.slack.com/apps)',
      'Crear nueva app desde cero',
      'Configurar OAuth & Permissions en el menú lateral',
      'Agregar Redirect URLs (debe coincidir exactamente con SLACK_REDIRECT_URI en .env)',
      'Agregar los scopes necesarios: files:read, channels:read, groups:read, im:read, mpim:read',
      'Instalar la app en tu workspace',
      'Copiar el Client ID y Client Secret'
    ],
    scopes: [
      'files:read',
      'channels:read',
      'groups:read',
      'im:read',
      'mpim:read'
    ],
    setupUrl: 'https://api.slack.com/apps',
    redirectUri: 'https://TU_DOMINIO/api/connectors/callback',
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
    ],
    examples: []
  },
  {
    id: 'onedrive',
    name: 'Microsoft OneDrive',
    status: 'pendiente',
    description: 'Integración con Microsoft OneDrive para acceder a documentos, imágenes y archivos almacenados en la nube de Microsoft.',
    provider: 'Microsoft',
    api: 'Microsoft Graph API',
    docsUrl: 'https://docs.microsoft.com/en-us/graph/api/resources/onedrive',
    steps: [
      'Ir a Azure Portal (https://portal.azure.com/)',
      'Azure Active Directory → App registrations',
      'Nueva registración',
      'Configurar Redirect URI: http://localhost:8000/api/auth/onedrive/callback',
      'API permissions → Agregar permisos → Microsoft Graph → Delegated permissions',
      'Seleccionar: Files.Read.All, Sites.Read.All, User.Read',
      'Certificates & secrets → Crear client secret',
      'Copiar Application ID, Tenant ID y Client Secret'
    ],
    scopes: [
      'Files.Read.All',
      'Sites.Read.All',
      'User.Read'
    ],
    setupUrl: 'https://portal.azure.com/',
    redirectUri: 'http://localhost:8000/api/auth/onedrive/callback',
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
    ],
    examples: []
  },
  {
    id: 'dropbox',
    name: 'Dropbox',
    status: 'pendiente',
    description: 'Conecta con Dropbox para sincronizar archivos y carpetas desde tu cuenta de Dropbox.',
    provider: 'Dropbox Inc.',
    api: 'Dropbox API v2',
    docsUrl: 'https://www.dropbox.com/developers/documentation',
    steps: [
      'Ir a Dropbox App Console (https://www.dropbox.com/developers/apps)',
      'Create app → Dropbox API → Full Dropbox access',
      'Configurar OAuth 2 Redirect URI: http://localhost:8000/api/auth/dropbox/callback',
      'Copiar App key y App secret',
      'Configurar las variables de entorno en el backend'
    ],
    scopes: [
      'files.content.read',
      'files.metadata.read',
      'sharing.read'
    ],
    setupUrl: 'https://www.dropbox.com/developers/apps',
    redirectUri: 'http://localhost:8000/api/auth/dropbox/callback',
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
    ],
    examples: []
  },
  {
    id: 'github',
    name: 'GitHub',
    status: 'pendiente',
    description: 'Integración con GitHub para acceder a repositorios, código fuente, documentación, issues y pull requests.',
    provider: 'GitHub (Microsoft)',
    api: 'GitHub REST API / GraphQL API',
    docsUrl: 'https://docs.github.com/en/rest',
    steps: [
      'Ir a GitHub Developer Settings (https://github.com/settings/developers)',
      'OAuth Apps → New OAuth App',
      'Configurar Application name y Homepage URL',
      'Authorization callback URL: http://localhost:8000/api/auth/github/callback',
      'Copiar Client ID y Client Secret',
      'Configurar las variables de entorno en el backend'
    ],
    scopes: [
      'repo',
      'read:org',
      'read:user'
    ],
    setupUrl: 'https://github.com/settings/developers',
    redirectUri: 'http://localhost:8000/api/auth/github/callback',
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
    ],
    examples: []
  },
  {
    id: 'sharepoint',
    name: 'Microsoft SharePoint',
    status: 'pendiente',
    description: 'Conecta con SharePoint para acceder a sitios, bibliotecas de documentos y contenido colaborativo.',
    provider: 'Microsoft',
    api: 'Microsoft Graph API (SharePoint)',
    docsUrl: 'https://docs.microsoft.com/en-us/graph/api/resources/sharepoint',
    steps: [
      'Similar a OneDrive',
      'Usar scopes de SharePoint: Sites.Read.All, Files.Read.All',
      'Configurar Redirect URI: http://localhost:8000/api/auth/sharepoint/callback'
    ],
    scopes: [
      'Sites.Read.All',
      'Files.Read.All'
    ],
    setupUrl: 'https://portal.azure.com/',
    redirectUri: 'http://localhost:8000/api/auth/sharepoint/callback',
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
    ],
    examples: []
  },
  {
    id: 'microsoft-teams',
    name: 'Microsoft Teams',
    status: 'pendiente',
    description: 'Integración con Microsoft Teams para acceder a mensajes, archivos compartidos y contenido de canales.',
    provider: 'Microsoft',
    api: 'Microsoft Graph API (Teams)',
    docsUrl: 'https://docs.microsoft.com/en-us/graph/api/resources/teams-api-overview',
    steps: [
      'Similar a OneDrive',
      'Usar scopes de Teams: ChannelMessage.Read.All, Files.Read.All, Team.ReadBasic.All',
      'Configurar Redirect URI: http://localhost:8000/api/auth/teams/callback'
    ],
    scopes: [
      'ChannelMessage.Read.All',
      'Files.Read.All',
      'Team.ReadBasic.All'
    ],
    setupUrl: 'https://portal.azure.com/',
    redirectUri: 'http://localhost:8000/api/auth/teams/callback',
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
    ],
    examples: []
  },
  {
    id: 'gitlab',
    name: 'GitLab',
    status: 'pendiente',
    description: 'Conecta con GitLab para acceder a proyectos, código fuente, issues y merge requests.',
    provider: 'GitLab Inc.',
    api: 'GitLab API v4',
    docsUrl: 'https://docs.gitlab.com/ee/api/',
    steps: [
      'Ir a GitLab Applications (https://gitlab.com/-/profile/applications)',
      'Crear nueva aplicación',
      'Configurar Redirect URI: http://localhost:8000/api/auth/gitlab/callback',
      'Seleccionar scopes: read_api, read_repository, read_user',
      'Copiar Application ID y Secret'
    ],
    scopes: [
      'read_api',
      'read_repository',
      'read_user'
    ],
    setupUrl: 'https://gitlab.com/-/profile/applications',
    redirectUri: 'http://localhost:8000/api/auth/gitlab/callback',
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
    ],
    examples: []
  },
  {
    id: 'jira',
    name: 'Jira',
    status: 'pendiente',
    description: 'Integración con Jira para acceder a issues, proyectos y contenido de gestión de proyectos.',
    provider: 'Atlassian',
    api: 'Jira REST API',
    docsUrl: 'https://developer.atlassian.com/cloud/jira/platform/rest/v3/',
    steps: [
      'Ir a Atlassian Developer Console (https://developer.atlassian.com/console/myapps/)',
      'Create app → OAuth 2.0 (3LO)',
      'Configurar Authorization callback URL: http://localhost:8000/api/auth/jira/callback',
      'Agregar scopes: read:jira-work, read:jira-user',
      'Copiar Client ID y Client Secret'
    ],
    scopes: [
      'read:jira-work',
      'read:jira-user'
    ],
    setupUrl: 'https://developer.atlassian.com/console/myapps/',
    redirectUri: 'http://localhost:8000/api/auth/jira/callback',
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
    ],
    examples: []
  },
  {
    id: 'confluence',
    name: 'Confluence',
    status: 'pendiente',
    description: 'Conecta con Confluence para acceder a páginas, espacios y contenido de documentación colaborativa.',
    provider: 'Atlassian',
    api: 'Confluence REST API',
    docsUrl: 'https://developer.atlassian.com/cloud/confluence/rest/v1/',
    steps: [
      'Similar a Jira',
      'Usar scopes de Confluence: read:confluence-content.all, read:confluence-space.summary',
      'Configurar Redirect URI: http://localhost:8000/api/auth/confluence/callback'
    ],
    scopes: [
      'read:confluence-content.all',
      'read:confluence-space.summary'
    ],
    setupUrl: 'https://developer.atlassian.com/console/myapps/',
    redirectUri: 'http://localhost:8000/api/auth/confluence/callback',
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
    ],
    examples: []
  },
  {
    id: 'airtable',
    name: 'Airtable',
    status: 'pendiente',
    description: 'Integración con Airtable para acceder a bases de datos, tablas y registros estructurados.',
    provider: 'Airtable Inc.',
    api: 'Airtable API',
    docsUrl: 'https://airtable.com/api',
    steps: [
      'Ir a Airtable Account',
      'Create personal access token (https://airtable.com/create/tokens)',
      'Seleccionar bases y permisos necesarios',
      'Copiar API key',
      'Nota: Airtable usa API keys en lugar de OAuth2'
    ],
    scopes: [],
    setupUrl: 'https://airtable.com/create/tokens',
    redirectUri: 'N/A (usa API keys)',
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
    ],
    examples: []
  },
  {
    id: 'hubspot',
    name: 'HubSpot',
    status: 'pendiente',
    description: 'Conecta con HubSpot para acceder a contenido, archivos y datos de CRM.',
    provider: 'HubSpot Inc.',
    api: 'HubSpot API',
    docsUrl: 'https://developers.hubspot.com/docs/api/overview',
    steps: [
      'Ir a HubSpot Private Apps (https://app.hubspot.com/private-apps)',
      'Create private app',
      'Seleccionar scopes: content, files',
      'Copiar Client ID y Client Secret'
    ],
    scopes: [
      'content',
      'files'
    ],
    setupUrl: 'https://app.hubspot.com/private-apps',
    redirectUri: 'http://localhost:8000/api/auth/hubspot/callback',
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
    ],
    examples: []
  },
  {
    id: 'salesforce',
    name: 'Salesforce',
    status: 'pendiente',
    description: 'Integración con Salesforce para acceder a objetos, archivos y datos de CRM.',
    provider: 'Salesforce',
    api: 'Salesforce REST API',
    docsUrl: 'https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/',
    steps: [
      'Ir a Salesforce Setup',
      'App Manager → New Connected App',
      'Configurar OAuth settings',
      'Seleccionar scopes: api, refresh_token',
      'Configurar Callback URL: http://localhost:8000/api/auth/salesforce/callback',
      'Copiar Consumer Key y Consumer Secret'
    ],
    scopes: [
      'api',
      'refresh_token'
    ],
    setupUrl: 'https://login.salesforce.com/',
    redirectUri: 'http://localhost:8000/api/auth/salesforce/callback',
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
    ],
    examples: []
  },
  {
    id: 'zendesk',
    name: 'Zendesk',
    status: 'pendiente',
    description: 'Conecta con Zendesk para acceder a tickets, artículos de ayuda y contenido de soporte.',
    provider: 'Zendesk Inc.',
    api: 'Zendesk API v2',
    docsUrl: 'https://developer.zendesk.com/api-reference',
    steps: [
      'Ir a Zendesk Admin → APIs',
      'API → Settings',
      'Token Access → Enable',
      'Agregar API token',
      'Copiar API token',
      'Nota: Zendesk usa API token (Basic Auth) o OAuth2'
    ],
    scopes: [],
    setupUrl: 'https://your-subdomain.zendesk.com/admin/apps-integrations/apis/zendesk-api',
    redirectUri: 'N/A (usa API token)',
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
    ],
    examples: []
  }
]

// Helper function to get connector by ID
export const getConnectorById = (id) => {
  return connectorsDocs.find(connector => connector.id === id)
}

// Helper function to get connectors by status
export const getConnectorsByStatus = (status) => {
  return connectorsDocs.filter(connector => connector.status === status)
}



