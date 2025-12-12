import React from 'react'
import ReactDOM from 'react-dom/client'
// CRITICAL: Configure axios interceptors BEFORE importing App
import './utils/axios-config.js'
import App from './App'
import ErrorBoundary from './ErrorBoundary'
import './index.css'
// Suprimir errores de consola no críticos (custom elements, React DevTools)
import './utils/suppress-console-errors.js'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </React.StrictMode>,
)

