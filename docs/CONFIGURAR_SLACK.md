# 🔧 Configurar Credenciales de Slack

Guía para configurar las credenciales de OAuth2 de Slack en el microservicio.

---

## 📍 Dónde Configurar las Credenciales

Tienes **2 opciones** para configurar las credenciales de Slack:

### Opción 1: Archivo `.env` (Recomendado para desarrollo)

**Ubicación**: Archivo `.env` en la raíz del proyecto

```bash
# OAuth2 - Slack
SLACK_CLIENT_ID=tu-client-id-aqui
SLACK_CLIENT_SECRET=tu-client-secret-aqui
SLACK_REDIRECT_URI=http://localhost:8000/api/connectors/callback
```

**Pasos**:
1. Abre el archivo `.env` en la raíz del proyecto
2. Busca la sección `# OAuth2 - Slack`
3. Reemplaza los valores con tus credenciales reales
4. Guarda el archivo
5. Reinicia el servidor backend

**Ejemplo completo**:
```bash
# OAuth2 - Slack
SLACK_CLIENT_ID=1234567890.1234567890123
SLACK_CLIENT_SECRET=abcdefghijklmnopqrstuvwxyz1234567890
SLACK_REDIRECT_URI=http://localhost:8000/api/connectors/callback
```

---

### Opción 2: API de Administración (Recomendado para producción)

**Endpoint**: `POST /api/admin/oauth2/config`

**Autenticación**: Requiere ser administrador

**Ejemplo con curl**:
```bash
curl -X POST http://localhost:8000/api/admin/oauth2/config \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer TU_TOKEN_JWT" \
  -d '{
    "slack_client_id": "1234567890.1234567890123",
    "slack_client_secret": "abcdefghijklmnopqrstuvwxyz1234567890",
    "slack_redirect_uri": "http://localhost:8000/api/connectors/callback"
  }'
```

**Ejemplo con Python**:
```python
import requests

url = "http://localhost:8000/api/admin/oauth2/config"
headers = {
    "Authorization": "Bearer TU_TOKEN_JWT",
    "Content-Type": "application/json"
}
data = {
    "slack_client_id": "1234567890.1234567890123",
    "slack_client_secret": "abcdefghijklmnopqrstuvwxyz1234567890",
    "slack_redirect_uri": "http://localhost:8000/api/connectors/callback"
}

response = requests.post(url, json=data, headers=headers)
print(response.json())
```

---

## 🔑 Cómo Obtener las Credenciales de Slack

1. **Ir a Slack API Apps**: https://api.slack.com/apps
2. **Crear nueva app** o seleccionar una existente
3. **Configurar OAuth & Permissions**:
   - Ir a "OAuth & Permissions" en el menú lateral
   - En "Redirect URLs", agregar:
     ```
     http://localhost:8000/api/connectors/callback
     ```
   - En "Scopes", agregar los siguientes:
     - `files:read` - Leer archivos compartidos
     - `channels:read` - Leer canales públicos
     - `groups:read` - Leer canales privados
     - `im:read` - Leer mensajes directos
     - `mpim:read` - Leer mensajes de grupo directo
4. **Instalar la app en tu workspace**
5. **Copiar las credenciales**:
   - **Client ID**: En "Basic Information" → "App Credentials"
   - **Client Secret**: En "Basic Information" → "App Credentials"
   - **Bot Token**: En "OAuth & Permissions" → "Bot User OAuth Token" (opcional, para algunas operaciones)

---

## 📝 Formato de las Credenciales

### Client ID
- Formato: `1234567890.1234567890123`
- Ejemplo: `1234567890.9876543210987`
- Dónde encontrarlo: Basic Information → App Credentials

### Client Secret
- Formato: Cadena alfanumérica larga
- Ejemplo: `abcdefghijklmnopqrstuvwxyz1234567890`
- Dónde encontrarlo: Basic Information → App Credentials

### Redirect URI
- Desarrollo: `http://localhost:8000/api/connectors/callback`
- Producción: `https://tu-dominio.com/api/connectors/callback`
- **IMPORTANTE**: Debe coincidir exactamente con la URL configurada en Slack
- **✅ HTTPS está completamente soportado** - Ver `docs/SLACK_HTTPS_SETUP.md` para más detalles

---

## ✅ Verificar Configuración

### Método 1: Endpoint de Admin

```bash
GET /api/admin/oauth2/config
```

Respuesta:
```json
{
  "slack_configured": true,
  "config": {
    "slack_client_id": "1234567890.1234567890123",
    "slack_client_secret": "***",
    "slack_redirect_uri": "http://localhost:8000/api/connectors/callback"
  }
}
```

### Método 2: Verificar en el código

```python
from backend.src.config import settings

print(f"Slack Client ID: {settings.slack_client_id}")
print(f"Slack Client Secret: {'***' if settings.slack_client_secret else 'No configurado'}")
print(f"Slack Redirect URI: {settings.slack_redirect_uri}")
print(f"Slack configurado: {bool(settings.slack_client_id and settings.slack_client_secret)}")
```

---

## 🔒 Seguridad

### ⚠️ IMPORTANTE

1. **NUNCA** subas el archivo `.env` a Git
   - El archivo `.env` ya está en `.gitignore`
   - Usa `env.example` como plantilla

2. **En producción**:
   - Usa variables de entorno del sistema
   - O usa un servicio de gestión de secretos (AWS Secrets Manager, etc.)
   - No hardcodees credenciales en el código

3. **Rotación de credenciales**:
   - Si cambias las credenciales en Slack, actualiza también en el sistema
   - Las conexiones existentes pueden necesitar re-autenticación

---

## 🚨 Troubleshooting

### "Slack no está configurado"
- Verifica que las variables estén en `.env`
- Verifica que los nombres sean exactos: `SLACK_CLIENT_ID`, `SLACK_CLIENT_SECRET`, `SLACK_REDIRECT_URI`
- Reinicia el servidor después de cambiar `.env`

### "Invalid redirect_uri"
- Verifica que la URL en `.env` coincida exactamente con la configurada en Slack
- Verifica que no haya espacios o caracteres extra
- En producción, usa HTTPS

### "Invalid client credentials"
- Verifica que el Client ID y Client Secret sean correctos
- Verifica que no haya espacios al copiar/pegar
- Regenera las credenciales en Slack si es necesario

---

## 📚 Referencias

- **Slack API Docs**: https://api.slack.com/
- **OAuth2 Flow**: https://api.slack.com/authentication/oauth-v2
- **App Management**: https://api.slack.com/apps

---

## ✅ Checklist

Antes de usar Slack:

- [ ] App creada en Slack API
- [ ] Redirect URI configurado en Slack
- [ ] Scopes agregados (files:read, channels:read, etc.)
- [ ] App instalada en workspace
- [ ] Client ID copiado
- [ ] Client Secret copiado
- [ ] Credenciales agregadas en `.env` o vía API
- [ ] Servidor reiniciado
- [ ] Configuración verificada con endpoint de admin

---

**Última actualización**: 2025-01-XX
