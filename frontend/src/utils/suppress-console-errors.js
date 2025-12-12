/**
 * Utilidad para suprimir errores de consola no críticos
 * como custom elements duplicados de TinyMCE
 */

// Suprimir errores de custom elements duplicados
const originalError = console.error
console.error = function(...args) {
  const message = args[0]?.toString() || ''
  
  // Suprimir errores de custom elements duplicados
  if (
    (message.includes('custom element') && message.includes('already been defined')) ||
    message.includes('mce-autosize-textarea') ||
    message.includes('A custom element with name')
  ) {
    // Silenciar este error específico
    return
  }
  
  // Suprimir advertencias de React DevTools (no críticas)
  if (
    message.includes('Download the React DevTools') ||
    message.includes('react-devtools')
  ) {
    return
  }
  
  // Para todos los demás errores, usar el console.error original
  originalError.apply(console, args)
}

// Suprimir warnings de React DevTools
const originalWarn = console.warn
console.warn = function(...args) {
  const message = args[0]?.toString() || ''
  
  if (
    message.includes('React DevTools') ||
    message.includes('react-devtools') ||
    (message.includes('custom element') && message.includes('already been defined'))
  ) {
    return
  }
  
  originalWarn.apply(console, args)
}

// Interceptar defineCustomElement para evitar duplicados
if (typeof window !== 'undefined' && window.customElements) {
  const originalDefine = window.customElements.define.bind(window.customElements)
  window.customElements.define = function(name, constructor, options) {
    if (window.customElements.get(name)) {
      // El elemento ya está definido, no hacer nada
      return
    }
    try {
      originalDefine(name, constructor, options)
    } catch (e) {
      // Si falla porque ya está definido, ignorar
      if (!e.message || !e.message.includes('already been defined')) {
        throw e
      }
    }
  }
}

export default {}
