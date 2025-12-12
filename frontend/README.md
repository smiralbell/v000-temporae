# PipesHub-Lite Frontend

Frontend de PipesHub-Lite construido con React + Vite.

## Estado del Servidor

✅ **El servidor está corriendo en http://localhost:3000**

Si no puedes acceder:

1. **Verifica que el servidor esté corriendo:**
   ```bash
   netstat -ano | findstr :3000
   ```

2. **Intenta acceder desde el navegador:**
   - http://localhost:3000
   - http://127.0.0.1:3000
   - http://[::1]:3000

3. **Si sigue sin funcionar, reinicia el servidor:**
   ```bash
   # Detener el servidor (Ctrl+C en la terminal donde corre)
   # Luego reiniciar:
   npm run dev
   ```

## Comandos

```bash
# Instalar dependencias
npm install

# Iniciar servidor de desarrollo
npm run dev

# Build para producción
npm run build

# Preview del build
npm run preview
```

## Estructura

```
frontend/
├── src/
│   ├── App.jsx          # Componente principal
│   ├── main.jsx         # Punto de entrada
│   ├── index.css        # Estilos globales
│   └── components/      # Componentes
│       ├── HealthCheck.jsx
│       ├── Connectors.jsx
│       ├── Documents.jsx
│       └── Search.jsx
├── index.html
├── vite.config.js       # Configuración de Vite
└── package.json
```

## Notas

- El frontend se conecta al backend en http://localhost:8000
- El proxy está configurado en `vite.config.js`
- Asegúrate de que el backend esté corriendo para que todas las funciones trabajen

