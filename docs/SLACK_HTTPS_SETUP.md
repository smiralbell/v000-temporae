# ✅ Slack con HTTPS - Configuración y Verificación

## 🔒 Soporte HTTPS

**El sistema soporta completamente HTTPS para el redirect URI de Slack.**

No hay restricciones en el código que limiten el uso de HTTPS. El redirect URI puede ser:
- `http://localhost:8000/api/connectors/callback` (desarrollo)
- `https://tu-dominio.com/api/connectors/callback` (producción)

---

## ✅ Configuración con HTTPS

### 1. En Slack API Apps

1. Ve a https://api.slack.com/apps
2. Selecciona tu app
3. Ve a **"OAuth & Permissions"**
4. En **"Redirect URLs"**, agrega:
   ```
   https://tu-dominio.com/api/connectors/callback
   ```
5. Guarda los cambios

### 2. En el archivo `.env`

```bash
# OAuth2 - Slack
SLACK_CLIENT_ID=tu-client-id
SLACK_CLIENT_SECRET=tu-client-secret
SLACK_REDIRECT_URI=https://tu-dominio.com/api/connectors/callback
```

**IMPORTANTE**: El redirect URI en `.env` debe coincidir **exactamente** con el configurado en Slack.

---

## 🔍 Verificación

### Verificar que HTTPS está configurado

```bash
# Verificar configuración
GET /api/admin/oauth2/config
```

Respuesta esperada:
```json
{
  "slack_configured": true,
  "config": {
    "slack_client_id": "1234567890.1234567890123",
    "slack_client_secret": "***",
    "slack_redirect_uri": "https://tu-dominio.com/api/connectors/callback"
  }
}
```

### Verificar que el OAuth flow funciona

1. **Iniciar conexión**:
   ```bash
   POST /api/connectors/connect
   {
     "type": "slack"
   }
   ```

2. **Verificar URL generada**:
   - La URL debe contener tu `redirect_uri` con HTTPS
   - Debe incluir los scopes necesarios
   - Debe incluir el `state` token

3. **Completar OAuth**:
   - Autorizar en Slack
   - Serás redirigido a: `https://tu-dominio.com/api/connectors/callback?code=...&state=...`
   - El callback debe procesar correctamente

---

## 🚨 Troubleshooting HTTPS

### "Invalid redirect_uri"

**Causa**: El redirect URI no coincide exactamente entre Slack y `.env`

**Solución**:
1. Verifica que ambos usen HTTPS (o ambos HTTP)
2. Verifica que no haya espacios o caracteres extra
3. Verifica que el dominio sea exactamente el mismo
4. Verifica que el path sea exactamente el mismo: `/api/connectors/callback`

### "SSL Certificate Error"

**Causa**: Certificado SSL inválido o auto-firmado

**Solución**:
1. Usa un certificado válido (Let's Encrypt, etc.)
2. En desarrollo, puedes usar HTTP localhost
3. En producción, siempre usa HTTPS con certificado válido

### "Connection Refused"

**Causa**: El servidor no está escuchando en HTTPS

**Solución**:
1. Configura un reverse proxy (Nginx, Caddy) con SSL
2. O usa un servidor que soporte HTTPS directamente
3. Verifica que el puerto 443 esté abierto

---

## 📝 Notas Importantes

### Desarrollo vs Producción

**Desarrollo**:
- Puedes usar `http://localhost:8000/api/connectors/callback`
- Slack permite localhost con HTTP

**Producción**:
- **SIEMPRE** usa HTTPS
- Slack requiere HTTPS para dominios públicos
- Usa un certificado SSL válido

### Certificados SSL

Opciones recomendadas:
- **Let's Encrypt** (gratis, automático)
- **Cloudflare** (gratis, fácil)
- **Certificados comerciales** (si necesitas soporte)

---

## ✅ Checklist HTTPS

Antes de usar Slack con HTTPS:

- [ ] Certificado SSL válido instalado
- [ ] Servidor configurado para HTTPS
- [ ] Redirect URI configurado en Slack con HTTPS
- [ ] Redirect URI configurado en `.env` con HTTPS
- [ ] Ambos redirect URIs coinciden exactamente
- [ ] Puerto 443 abierto (o el puerto que uses)
- [ ] Probar el flujo completo de OAuth

---

## 🎯 Resultado

Una vez configurado correctamente:

1. ✅ El OAuth flow funcionará con HTTPS
2. ✅ Slack redirigirá a tu dominio HTTPS
3. ✅ El callback procesará correctamente
4. ✅ Los tokens se guardarán encriptados
5. ✅ El conector quedará activo y listo para usar

---

**Última actualización**: 2025-01-XX
