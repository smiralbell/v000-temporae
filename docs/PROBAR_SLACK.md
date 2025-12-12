# 🧪 Cómo Probar Slack desde el Frontend

Guía rápida para probar la conexión de Slack desde la interfaz web.

---

## ✅ Cambios Realizados

- ✅ **Slack habilitado en el frontend** - El botón "Conectar" ahora está activo
- ✅ **Estado actualizado** - Aparece como "Operativo" en lugar de "En desarrollo"
- ✅ **Documentación actualizada** - Refleja el uso de HTTPS

---

## 🚀 Pasos para Probar

### 1. Verificar que el Backend está Corriendo

```bash
# El backend debe estar corriendo en el puerto 8000
# Verifica en la terminal que veas:
# INFO:     Uvicorn running on http://0.0.0.0:8000
```

### 2. Verificar Credenciales en `.env`

Asegúrate de que tienes configurado en `.env`:

```bash
SLACK_CLIENT_ID=tu-client-id-real
SLACK_CLIENT_SECRET=tu-client-secret-real
SLACK_REDIRECT_URI=https://tu-dominio.com/api/connectors/callback
```

**IMPORTANTE**: El `SLACK_REDIRECT_URI` debe coincidir **exactamente** con el configurado en Slack API Apps.

### 3. Abrir el Frontend

1. Abre tu navegador en: `http://localhost:5173` (o la URL de tu frontend)
2. Ve a la sección de **Integrations** o **Conectores**

### 4. Conectar Slack

1. **Busca la tarjeta de Slack** en la lista de conectores
2. Deberías ver:
   - ✅ Estado: "Disponible" (badge verde)
   - ✅ Botón: "Conectar" (activo, no gris)
3. **Haz clic en "Conectar"**
4. Serás redirigido a Slack para autorizar
5. **Autoriza la aplicación** en Slack
6. Slack te redirigirá de vuelta a tu aplicación
7. **El conector debería aparecer como "Conectado"**

---

## 🔍 Verificación

### En el Frontend

Después de conectar, deberías ver:
- ✅ La tarjeta de Slack muestra "✓ Conectado" (badge verde)
- ✅ El botón cambia a "Gestionar"
- ✅ Puedes hacer clic en "Gestionar" para ver detalles

### En el Backend (Logs)

Deberías ver en los logs del backend:

```
[Slack] Generated OAuth URL for connector {connector_id}
[Slack] Exchanging code for tokens
[Slack] Token exchange successful
```

### Verificar con API

```bash
GET /api/connectors/
```

Deberías ver Slack en la lista con `is_active: true`.

---

## 🚨 Troubleshooting

### "El botón está deshabilitado"

**Causa**: Las credenciales no están configuradas

**Solución**:
1. Verifica que `SLACK_CLIENT_ID` y `SLACK_CLIENT_SECRET` estén en `.env`
2. Reinicia el backend después de cambiar `.env`
3. Verifica con: `GET /api/admin/oauth2/config`

### "Invalid redirect_uri"

**Causa**: El redirect URI no coincide entre Slack y `.env`

**Solución**:
1. Verifica que ambos usen HTTPS (o ambos HTTP)
2. Verifica que no haya espacios
3. Verifica que el path sea exactamente: `/api/connectors/callback`

### "Error al conectar"

**Causa**: Problema en el flujo OAuth

**Solución**:
1. Revisa los logs del backend para ver el error específico
2. Verifica que los scopes estén configurados en Slack
3. Verifica que la app esté instalada en el workspace

---

## 📝 Notas

- **HTTPS**: Si usas HTTPS, asegúrate de que tu servidor tenga un certificado SSL válido
- **Desarrollo**: En desarrollo local puedes usar HTTP con `localhost`
- **Producción**: En producción siempre usa HTTPS

---

## ✅ Checklist de Prueba

Antes de probar:

- [ ] Backend corriendo en puerto 8000
- [ ] Frontend corriendo (puerto 5173 o el que uses)
- [ ] Credenciales configuradas en `.env`
- [ ] Redirect URI configurado en Slack API Apps
- [ ] Redirect URI en `.env` coincide con Slack
- [ ] App instalada en workspace de Slack

---

**¡Listo para probar!** 🚀
