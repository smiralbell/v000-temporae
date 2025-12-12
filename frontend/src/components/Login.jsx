import React, { useState } from 'react'
import axios from 'axios'

function Login({ onLogin }) {
  const [isLogin, setIsLogin] = useState(true)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [tenantName, setTenantName] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError(null)

    try {
      // Validar campos básicos
      if (!email.trim()) {
        setError('El email es requerido')
        setLoading(false)
        return
      }
      
      if (!password) {
        setError('La contraseña es requerida')
        setLoading(false)
        return
      }
      
      if (!isLogin && (!name.trim() || !tenantName.trim())) {
        setError('Todos los campos son requeridos')
        setLoading(false)
        return
      }
      
      const endpoint = isLogin ? '/api/auth/login' : '/api/auth/signup'
      const payload = isLogin 
        ? { email: email.trim().toLowerCase(), password }
        : { 
            email: email.trim().toLowerCase(), 
            password, 
            name: name.trim(), 
            tenant_name: tenantName.trim() 
          }
      
      let response
      try {
        response = await axios.post(endpoint, payload, {
          timeout: 3000, // 3 segundos timeout (más corto)
          headers: {
            'Content-Type': 'application/json'
          }
        })
      } catch (axiosError) {
        if (axiosError.code === 'ECONNABORTED' || axiosError.message.includes('timeout')) {
          throw new Error('TIMEOUT_ERROR')
        }
        if (axiosError.code === 'ECONNREFUSED' || axiosError.message.includes('Network Error') || axiosError.message.includes('ERR_NETWORK')) {
          throw new Error('CONNECTION_ERROR')
        }
        throw axiosError
      }

      // Validar respuesta
      if (!response.data) {
        throw new Error('No se recibió respuesta del servidor')
      }
      
      if (!response.data.access_token) {
        throw new Error('No se recibió token de autenticación')
      }
      
      if (!response.data.user) {
        throw new Error('No se recibió información del usuario')
      }

      // Guardar token y usuario
      const token = response.data.access_token
      const userData = response.data.user
      
      localStorage.setItem('token', token)
      localStorage.setItem('user', JSON.stringify(userData))

      // Configurar axios
      axios.defaults.headers.common['Authorization'] = `Bearer ${token}`

      // Notificar al App que el usuario está logueado
      if (onLogin) {
        onLogin(userData, token)
      } else {
        setError('Error: callback de login no definido')
      }
    } catch (err) {
      // Error logging solo para debugging crítico
      
      // Mostrar error claro
      if (err.message === 'TIMEOUT_ERROR') {
        setError('⏱️ El servidor no responde. El backend puede estar colgado. Intenta reiniciar el backend o espera unos segundos.')
      } else if (err.message === 'CONNECTION_ERROR') {
        setError('❌ No se puede conectar al servidor. Verifica que el backend esté corriendo en http://localhost:8000')
      } else if (err.response?.status === 401) {
        setError('❌ Email o contraseña incorrectos')
      } else if (err.response?.status === 400) {
        setError(`❌ ${err.response?.data?.detail || 'Datos inválidos'}`)
      } else if (err.response?.status === 500) {
        setError(`❌ Error interno del servidor: ${err.response?.data?.detail || 'Error desconocido'}`)
      } else if (err.message) {
        setError(`❌ ${err.message}`)
      } else {
        setError('❌ Error desconocido al iniciar sesión')
      }
    } finally {
      setLoading(false)
    }
  }

  const handleGoogleSignIn = async () => {
    try {
      setLoading(true)
      setError(null)
      
      // Obtener URL de autenticación de Google
      const response = await axios.get('/api/auth/google')
      
      if (response.data && response.data.auth_url) {
        // Redirigir a Google para autenticación
        window.location.href = response.data.auth_url
      } else {
        setError('No se pudo obtener la URL de autenticación de Google')
        setLoading(false)
      }
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error al iniciar autenticación con Google')
      setLoading(false)
    }
  }

  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      background: '#f5f7fa',
      padding: '20px',
      fontFamily: '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif'
    }}>
      {/* Logo */}
      <div style={{
        marginBottom: '16px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center'
      }}>
        <img 
          src="http://www.temporae.com/wp-content/uploads/2025/10/cropped-logo_temporae_blue-scaled-1.png"
          alt="Temporae Logo"
          style={{
            height: '48px',
            width: 'auto',
            maxWidth: '200px',
            objectFit: 'contain'
          }}
        />
      </div>

      {/* Tagline */}
      <p style={{
        color: '#64748b',
        fontSize: '14px',
        marginBottom: '48px',
        textAlign: 'center',
        maxWidth: '400px',
        lineHeight: '1.5'
      }}>
        Measure how your organization really works and what it's worth.
      </p>

      {/* Error Message */}
      {error && (
        <div style={{
          width: '100%',
          maxWidth: '400px',
          padding: '12px 16px',
          background: '#fee2e2',
          border: '1px solid #fecaca',
          borderRadius: '8px',
          marginBottom: '20px',
          color: '#991b1b',
          fontSize: '14px',
          textAlign: 'center'
        }}>
          {error}
        </div>
      )}

      {/* Form Container */}
      <div style={{
        width: '100%',
        maxWidth: '400px'
      }}>
        {isLogin ? (
          /* Login Form */
          <>
            <form onSubmit={handleSubmit}>
              {/* Email Input */}
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="admin@acme.com"
                required
                style={{
                  width: '100%',
                  padding: '12px 16px',
                  border: '1px solid #e2e8f0',
                  borderRadius: '8px',
                  fontSize: '15px',
                  marginBottom: '12px',
                  outline: 'none',
                  background: '#ffffff',
                  transition: 'border-color 0.2s',
                  boxSizing: 'border-box'
                }}
                onFocus={(e) => e.target.style.borderColor = '#2563eb'}
                onBlur={(e) => e.target.style.borderColor = '#e2e8f0'}
              />

              {/* Password Input */}
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Password"
                required
                style={{
                  width: '100%',
                  padding: '12px 16px',
                  border: '1px solid #e2e8f0',
                  borderRadius: '8px',
                  fontSize: '15px',
                  marginBottom: '20px',
                  outline: 'none',
                  background: '#ffffff',
                  transition: 'border-color 0.2s',
                  boxSizing: 'border-box'
                }}
                onFocus={(e) => e.target.style.borderColor = '#2563eb'}
                onBlur={(e) => e.target.style.borderColor = '#e2e8f0'}
              />

              {/* Access Temporae Button */}
              <button
                type="submit"
                disabled={loading}
                style={{
                  width: '100%',
                  padding: '12px 16px',
                  background: '#2563eb',
                  color: 'white',
                  border: 'none',
                  borderRadius: '8px',
                  fontSize: '15px',
                  fontWeight: '500',
                  cursor: loading ? 'not-allowed' : 'pointer',
                  opacity: loading ? 0.6 : 1,
                  transition: 'background-color 0.2s',
                  marginBottom: '20px'
                }}
                onMouseEnter={(e) => {
                  if (!loading) e.target.style.background = '#1d4ed8'
                }}
                onMouseLeave={(e) => {
                  if (!loading) e.target.style.background = '#2563eb'
                }}
              >
                {loading ? 'Loading...' : 'Access Temporae'}
              </button>
            </form>

            {/* OR Separator */}
            <div style={{
              display: 'flex',
              alignItems: 'center',
              marginBottom: '20px',
              color: '#94a3b8',
              fontSize: '14px'
            }}>
              <div style={{ flex: 1, height: '1px', background: '#e2e8f0' }} />
              <span style={{ padding: '0 12px' }}>OR</span>
              <div style={{ flex: 1, height: '1px', background: '#e2e8f0' }} />
            </div>

            {/* Google Sign In Button */}
            <button
              type="button"
              onClick={handleGoogleSignIn}
              style={{
                width: '100%',
                padding: '12px 16px',
                background: '#ffffff',
                color: '#374151',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                fontWeight: '500',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '12px',
                transition: 'border-color 0.2s, box-shadow 0.2s',
                marginBottom: '32px'
              }}
              onMouseEnter={(e) => {
                e.target.style.borderColor = '#cbd5e1'
                e.target.style.boxShadow = '0 1px 3px rgba(0, 0, 0, 0.1)'
              }}
              onMouseLeave={(e) => {
                e.target.style.borderColor = '#e2e8f0'
                e.target.style.boxShadow = 'none'
              }}
            >
              {/* Google Logo SVG */}
              <svg width="20" height="20" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
                <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
                <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
                <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" fill="#FBBC05"/>
                <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
              </svg>
              <span>Sign in with Google</span>
            </button>

            {/* Create Account Link */}
            <div style={{
              textAlign: 'center',
              fontSize: '14px',
              color: '#64748b'
            }}>
              <span>Don't have an account? </span>
              <button
                type="button"
                onClick={() => {
                  setIsLogin(false)
                  setError(null)
                  setEmail('')
                  setPassword('')
                }}
                style={{
                  background: 'none',
                  border: 'none',
                  color: '#2563eb',
                  fontSize: '14px',
                  cursor: 'pointer',
                  textDecoration: 'underline',
                  padding: 0,
                  fontFamily: 'inherit'
                }}
              >
                Create one for free
              </button>
            </div>
          </>
        ) : (
          /* Signup Form */
          <>
            <form onSubmit={handleSubmit}>
              {/* Full Name Input */}
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Full Name"
                required
                style={{
                  width: '100%',
                  padding: '12px 16px',
                  border: '1px solid #e2e8f0',
                  borderRadius: '8px',
                  fontSize: '15px',
                  marginBottom: '12px',
                  outline: 'none',
                  background: '#ffffff',
                  transition: 'border-color 0.2s',
                  boxSizing: 'border-box'
                }}
                onFocus={(e) => e.target.style.borderColor = '#2563eb'}
                onBlur={(e) => e.target.style.borderColor = '#e2e8f0'}
              />

              {/* Email Input */}
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Email"
                required
                style={{
                  width: '100%',
                  padding: '12px 16px',
                  border: '1px solid #e2e8f0',
                  borderRadius: '8px',
                  fontSize: '15px',
                  marginBottom: '12px',
                  outline: 'none',
                  background: '#ffffff',
                  transition: 'border-color 0.2s',
                  boxSizing: 'border-box'
                }}
                onFocus={(e) => e.target.style.borderColor = '#2563eb'}
                onBlur={(e) => e.target.style.borderColor = '#e2e8f0'}
              />

              {/* Password Input */}
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Password"
                required
                style={{
                  width: '100%',
                  padding: '12px 16px',
                  border: '1px solid #e2e8f0',
                  borderRadius: '8px',
                  fontSize: '15px',
                  marginBottom: '12px',
                  outline: 'none',
                  background: '#ffffff',
                  transition: 'border-color 0.2s',
                  boxSizing: 'border-box'
                }}
                onFocus={(e) => e.target.style.borderColor = '#2563eb'}
                onBlur={(e) => e.target.style.borderColor = '#e2e8f0'}
              />

              {/* Company Name Input */}
              <input
                type="text"
                value={tenantName}
                onChange={(e) => setTenantName(e.target.value)}
                placeholder="Company Name"
                required
                style={{
                  width: '100%',
                  padding: '12px 16px',
                  border: '1px solid #e2e8f0',
                  borderRadius: '8px',
                  fontSize: '15px',
                  marginBottom: '20px',
                  outline: 'none',
                  background: '#ffffff',
                  transition: 'border-color 0.2s',
                  boxSizing: 'border-box'
                }}
                onFocus={(e) => e.target.style.borderColor = '#2563eb'}
                onBlur={(e) => e.target.style.borderColor = '#e2e8f0'}
              />

              {/* Create Account Button */}
              <button
                type="submit"
                disabled={loading}
                style={{
                  width: '100%',
                  padding: '12px 16px',
                  background: '#2563eb',
                  color: 'white',
                  border: 'none',
                  borderRadius: '8px',
                  fontSize: '15px',
                  fontWeight: '500',
                  cursor: loading ? 'not-allowed' : 'pointer',
                  opacity: loading ? 0.6 : 1,
                  transition: 'background-color 0.2s',
                  marginBottom: '20px'
                }}
                onMouseEnter={(e) => {
                  if (!loading) e.target.style.background = '#1d4ed8'
                }}
                onMouseLeave={(e) => {
                  if (!loading) e.target.style.background = '#2563eb'
                }}
              >
                {loading ? 'Creating Account...' : 'Create Account'}
              </button>
            </form>

            {/* OR Separator */}
            <div style={{
              display: 'flex',
              alignItems: 'center',
              marginBottom: '20px',
              color: '#94a3b8',
              fontSize: '14px'
            }}>
              <div style={{ flex: 1, height: '1px', background: '#e2e8f0' }} />
              <span style={{ padding: '0 12px' }}>OR</span>
              <div style={{ flex: 1, height: '1px', background: '#e2e8f0' }} />
            </div>

            {/* Google Sign Up Button */}
            <button
              type="button"
              onClick={handleGoogleSignIn}
              style={{
                width: '100%',
                padding: '12px 16px',
                background: '#ffffff',
                color: '#374151',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                fontWeight: '500',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '12px',
                transition: 'border-color 0.2s, box-shadow 0.2s',
                marginBottom: '32px'
              }}
              onMouseEnter={(e) => {
                e.target.style.borderColor = '#cbd5e1'
                e.target.style.boxShadow = '0 1px 3px rgba(0, 0, 0, 0.1)'
              }}
              onMouseLeave={(e) => {
                e.target.style.borderColor = '#e2e8f0'
                e.target.style.boxShadow = 'none'
              }}
            >
              {/* Google Logo SVG */}
              <svg width="20" height="20" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
                <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4"/>
                <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853"/>
                <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" fill="#FBBC05"/>
                <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335"/>
              </svg>
              <span>Sign up with Google</span>
            </button>

            {/* Back to Login Link */}
            <div style={{
              textAlign: 'center',
              fontSize: '14px',
              color: '#64748b'
            }}>
              <span>Already have an account? </span>
              <button
                type="button"
                onClick={() => {
                  setIsLogin(true)
                  setError(null)
                  setName('')
                  setEmail('')
                  setPassword('')
                  setTenantName('')
                }}
                style={{
                  background: 'none',
                  border: 'none',
                  color: '#2563eb',
                  fontSize: '14px',
                  cursor: 'pointer',
                  textDecoration: 'underline',
                  padding: 0,
                  fontFamily: 'inherit'
                }}
              >
                Sign in
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

export default Login
