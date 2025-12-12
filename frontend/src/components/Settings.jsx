import React, { useState, useEffect } from 'react'
import axios from 'axios'
import { companySettingsAPI } from '../services/companySettings'

function Settings({ user, onLogout, onUserUpdate }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [success, setSuccess] = useState(null)
  
  // Form states
  const [companyName, setCompanyName] = useState('')
  const [userName, setUserName] = useState('')
  const [email, setEmail] = useState('')
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  
  // Company settings states
  const [companySettings, setCompanySettings] = useState(null)
  const [companySettingsLoading, setCompanySettingsLoading] = useState(false)
  const [objetivo, setObjetivo] = useState('')
  const [departamentos, setDepartamentos] = useState([])
  const [departamentoInput, setDepartamentoInput] = useState('')
  const [numEmpleados, setNumEmpleados] = useState('')
  const [sector, setSector] = useState('')
  const [pais, setPais] = useState('')
  const [tamanoEmpresa, setTamanoEmpresa] = useState('')

  useEffect(() => {
    if (user) {
      setCompanyName(user.tenant_name || '')
      setUserName(user.name || '')
      setEmail(user.email || '')
      loadCompanySettings()
    }
  }, [user])

  const loadCompanySettings = async () => {
    if (!user?.tenant_id) return
    
    try {
      setCompanySettingsLoading(true)
      const settings = await companySettingsAPI.get(user.tenant_id)
      setCompanySettings(settings)
      setObjetivo(settings.objetivo || '')
      setDepartamentos(settings.departamentos || [])
      setNumEmpleados(settings.num_empleados?.toString() || '')
      setSector(settings.sector || '')
      setPais(settings.pais || '')
      setTamanoEmpresa(settings.tamano_empresa || '')
    } catch (err) {
      if (err.response?.status !== 404) {
        console.error('Error cargando configuración de empresa:', err)
      }
      // 404 es normal si no existe configuración aún
    } finally {
      setCompanySettingsLoading(false)
    }
  }

  const handleAddDepartamento = () => {
    if (departamentoInput.trim() && !departamentos.includes(departamentoInput.trim())) {
      setDepartamentos([...departamentos, departamentoInput.trim()])
      setDepartamentoInput('')
    }
  }

  const handleRemoveDepartamento = (dept) => {
    setDepartamentos(departamentos.filter(d => d !== dept))
  }

  const handleSaveCompanySettings = async (e) => {
    e.preventDefault()
    
    if (!objetivo.trim()) {
      setError('El objetivo principal es obligatorio')
      return
    }
    
    if (departamentos.length === 0) {
      setError('Debes añadir al menos un departamento')
      return
    }
    
    if (!numEmpleados || parseInt(numEmpleados) <= 0) {
      setError('El número de empleados debe ser mayor que 0')
      return
    }

    try {
      setLoading(true)
      setError(null)
      setSuccess(null)
      
      await companySettingsAPI.save(user.tenant_id, {
        objetivo: objetivo.trim(),
        departamentos: departamentos,
        num_empleados: parseInt(numEmpleados),
        sector: sector.trim() || null,
        pais: pais.trim() || null,
        tamano_empresa: tamanoEmpresa || null
      })
      
      setSuccess('Información de empresa guardada correctamente')
      await loadCompanySettings()
      
      setTimeout(() => setSuccess(null), 3000)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error al guardar la información de empresa')
    } finally {
      setLoading(false)
    }
  }

  const handleUpdateCompanyName = async (e) => {
    e.preventDefault()
    if (!companyName.trim()) {
      setError('El nombre de la empresa no puede estar vacío')
      return
    }

    try {
      setLoading(true)
      setError(null)
      setSuccess(null)
      
      await axios.patch('/api/auth/profile/company', {
        company_name: companyName.trim()
      })
      
      setSuccess('Nombre de empresa actualizado correctamente')
      // Recargar datos del usuario
      const response = await axios.get('/api/auth/me')
      onUserUpdate(response.data)
      
      // Limpiar mensaje después de 3 segundos
      setTimeout(() => setSuccess(null), 3000)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error al actualizar el nombre de la empresa')
    } finally {
      setLoading(false)
    }
  }

  const handleUpdateProfile = async (e) => {
    e.preventDefault()
    if (!userName.trim()) {
      setError('El nombre no puede estar vacío')
      return
    }

    try {
      setLoading(true)
      setError(null)
      setSuccess(null)
      
      await axios.patch('/api/auth/profile', {
        name: userName.trim()
      })
      
      setSuccess('Perfil actualizado correctamente')
      // Recargar datos del usuario
      const response = await axios.get('/api/auth/me')
      onUserUpdate(response.data)
      
      setTimeout(() => setSuccess(null), 3000)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error al actualizar el perfil')
    } finally {
      setLoading(false)
    }
  }

  const handleChangePassword = async (e) => {
    e.preventDefault()
    
    if (!currentPassword || !newPassword || !confirmPassword) {
      setError('Todos los campos de contraseña son requeridos')
      return
    }

    if (newPassword !== confirmPassword) {
      setError('Las contraseñas nuevas no coinciden')
      return
    }

    if (newPassword.length < 6) {
      setError('La contraseña debe tener al menos 6 caracteres')
      return
    }

    try {
      setLoading(true)
      setError(null)
      setSuccess(null)
      
      await axios.patch('/api/auth/profile/password', {
        current_password: currentPassword,
        new_password: newPassword
      })
      
      setSuccess('Contraseña actualizada correctamente')
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      
      setTimeout(() => setSuccess(null), 3000)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Error al cambiar la contraseña')
    } finally {
      setLoading(false)
    }
  }

  const handleLogout = () => {
    if (window.confirm('¿Estás seguro de que deseas cerrar sesión?')) {
      onLogout()
    }
  }

  return (
    <div style={{ maxWidth: '800px', margin: '0 auto' }}>
      {/* Header */}
      <div style={{ 
        textAlign: 'center', 
        marginBottom: '48px' 
      }}>
        <h1 style={{ 
          fontSize: '36px', 
          fontWeight: '700', 
          color: '#1a202c', 
          marginBottom: '8px',
          letterSpacing: '-0.5px'
        }}>
          Settings
        </h1>
        <p style={{ 
          fontSize: '15px', 
          color: '#94a3b8',
          fontWeight: '400'
        }}>
          Gestiona tu cuenta y preferencias
        </p>
      </div>

      {/* Messages */}
      {error && (
        <div style={{
          padding: '16px',
          background: '#fee2e2',
          border: '1px solid #fecaca',
          borderRadius: '12px',
          marginBottom: '24px',
          color: '#991b1b',
          fontSize: '14px'
        }}>
          <strong>Error:</strong> {error}
        </div>
      )}

      {success && (
        <div style={{
          padding: '16px',
          background: '#d1fae5',
          border: '1px solid #a7f3d0',
          borderRadius: '12px',
          marginBottom: '24px',
          color: '#065f46',
          fontSize: '14px'
        }}>
          <strong>✓</strong> {success}
        </div>
      )}

      {/* Company Name Section */}
      <div style={{
        background: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: '12px',
        padding: '32px',
        marginBottom: '24px'
      }}>
        <h2 style={{
          fontSize: '20px',
          fontWeight: '600',
          color: '#1a202c',
          marginBottom: '20px'
        }}>
          Nombre de la Empresa
        </h2>
        <form onSubmit={handleUpdateCompanyName}>
          <div style={{ marginBottom: '16px' }}>
            <input
              type="text"
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              placeholder="Nombre de la empresa"
              style={{
                width: '100%',
                padding: '12px 16px',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                outline: 'none',
                transition: 'all 0.2s'
              }}
              onFocus={(e) => {
                e.target.style.borderColor = '#cbd5e1'
              }}
              onBlur={(e) => {
                e.target.style.borderColor = '#e2e8f0'
              }}
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            style={{
              padding: '10px 20px',
              background: '#1a202c',
              color: '#ffffff',
              border: 'none',
              borderRadius: '8px',
              fontSize: '14px',
              fontWeight: '500',
              cursor: loading ? 'not-allowed' : 'pointer',
              opacity: loading ? 0.6 : 1
            }}
          >
            {loading ? 'Guardando...' : 'Guardar'}
          </button>
        </form>
      </div>

      {/* Company Information Section */}
      <div style={{
        background: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: '12px',
        padding: '32px',
        marginBottom: '24px'
      }}>
        <h2 style={{
          fontSize: '20px',
          fontWeight: '600',
          color: '#1a202c',
          marginBottom: '8px'
        }}>
          Información de la Empresa
        </h2>
        <p style={{
          fontSize: '14px',
          color: '#64748b',
          marginBottom: '20px'
        }}>
          Esta información es necesaria para realizar análisis. Todos los campos marcados con * son obligatorios.
        </p>
        <form onSubmit={handleSaveCompanySettings}>
          <div style={{ marginBottom: '16px' }}>
            <label style={{
              display: 'block',
              fontSize: '14px',
              fontWeight: '500',
              color: '#475569',
              marginBottom: '8px'
            }}>
              Objetivo Principal <span style={{ color: '#ef4444' }}>*</span>
            </label>
            <textarea
              value={objetivo}
              onChange={(e) => setObjetivo(e.target.value)}
              placeholder="Ej: Optimizar procesos, Reducir tareas repetitivas, Mejorar eficiencia operativa..."
              rows={4}
              style={{
                width: '100%',
                padding: '12px 16px',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                outline: 'none',
                transition: 'all 0.2s',
                fontFamily: 'inherit',
                resize: 'vertical'
              }}
              onFocus={(e) => {
                e.target.style.borderColor = '#cbd5e1'
              }}
              onBlur={(e) => {
                e.target.style.borderColor = '#e2e8f0'
              }}
              required
            />
          </div>

          <div style={{ marginBottom: '16px' }}>
            <label style={{
              display: 'block',
              fontSize: '14px',
              fontWeight: '500',
              color: '#475569',
              marginBottom: '8px'
            }}>
              Departamentos <span style={{ color: '#ef4444' }}>*</span>
            </label>
            <div style={{ display: 'flex', gap: '8px', marginBottom: '8px' }}>
              <input
                type="text"
                value={departamentoInput}
                onChange={(e) => setDepartamentoInput(e.target.value)}
                onKeyPress={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault()
                    handleAddDepartamento()
                  }
                }}
                placeholder="Ej: Ventas, Marketing, Operaciones..."
                style={{
                  flex: 1,
                  padding: '12px 16px',
                  border: '1px solid #e2e8f0',
                  borderRadius: '8px',
                  fontSize: '15px',
                  outline: 'none',
                  transition: 'all 0.2s'
                }}
              />
              <button
                type="button"
                onClick={handleAddDepartamento}
                style={{
                  padding: '12px 20px',
                  background: '#1a202c',
                  color: '#ffffff',
                  border: 'none',
                  borderRadius: '8px',
                  fontSize: '14px',
                  fontWeight: '500',
                  cursor: 'pointer'
                }}
              >
                Añadir
              </button>
            </div>
            {departamentos.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                {departamentos.map((dept, idx) => (
                  <span
                    key={idx}
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '6px',
                      padding: '6px 12px',
                      background: '#f1f5f9',
                      border: '1px solid #e2e8f0',
                      borderRadius: '6px',
                      fontSize: '14px',
                      color: '#475569'
                    }}
                  >
                    {dept}
                    <button
                      type="button"
                      onClick={() => handleRemoveDepartamento(dept)}
                      style={{
                        background: 'none',
                        border: 'none',
                        color: '#94a3b8',
                        cursor: 'pointer',
                        padding: 0,
                        fontSize: '16px',
                        lineHeight: 1
                      }}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            )}
          </div>

          <div style={{ marginBottom: '16px' }}>
            <label style={{
              display: 'block',
              fontSize: '14px',
              fontWeight: '500',
              color: '#475569',
              marginBottom: '8px'
            }}>
              Número de Empleados <span style={{ color: '#ef4444' }}>*</span>
            </label>
            <input
              type="number"
              value={numEmpleados}
              onChange={(e) => setNumEmpleados(e.target.value)}
              placeholder="Ej: 42"
              min="1"
              style={{
                width: '100%',
                padding: '12px 16px',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                outline: 'none',
                transition: 'all 0.2s'
              }}
              required
            />
          </div>

          <div style={{ marginBottom: '16px' }}>
            <label style={{
              display: 'block',
              fontSize: '14px',
              fontWeight: '500',
              color: '#475569',
              marginBottom: '8px'
            }}>
              Sector
            </label>
            <input
              type="text"
              value={sector}
              onChange={(e) => setSector(e.target.value)}
              placeholder="Ej: Tecnología, Educación, Retail..."
              style={{
                width: '100%',
                padding: '12px 16px',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                outline: 'none',
                transition: 'all 0.2s'
              }}
            />
          </div>

          <div style={{ marginBottom: '16px' }}>
            <label style={{
              display: 'block',
              fontSize: '14px',
              fontWeight: '500',
              color: '#475569',
              marginBottom: '8px'
            }}>
              País
            </label>
            <input
              type="text"
              value={pais}
              onChange={(e) => setPais(e.target.value)}
              placeholder="Ej: España, México, Colombia..."
              style={{
                width: '100%',
                padding: '12px 16px',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                outline: 'none',
                transition: 'all 0.2s'
              }}
            />
          </div>

          <div style={{ marginBottom: '20px' }}>
            <label style={{
              display: 'block',
              fontSize: '14px',
              fontWeight: '500',
              color: '#475569',
              marginBottom: '8px'
            }}>
              Tamaño de Empresa
            </label>
            <select
              value={tamanoEmpresa}
              onChange={(e) => setTamanoEmpresa(e.target.value)}
              style={{
                width: '100%',
                padding: '12px 16px',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                outline: 'none',
                transition: 'all 0.2s',
                background: '#ffffff'
              }}
            >
              <option value="">Seleccionar...</option>
              <option value="startup">Startup</option>
              <option value="pequeña">Pequeña</option>
              <option value="mediana">Mediana</option>
              <option value="grande">Grande</option>
            </select>
          </div>

          <button
            type="submit"
            disabled={loading || companySettingsLoading}
            style={{
              padding: '10px 20px',
              background: '#1a202c',
              color: '#ffffff',
              border: 'none',
              borderRadius: '8px',
              fontSize: '14px',
              fontWeight: '500',
              cursor: (loading || companySettingsLoading) ? 'not-allowed' : 'pointer',
              opacity: (loading || companySettingsLoading) ? 0.6 : 1
            }}
          >
            {loading ? 'Guardando...' : 'Guardar Información'}
          </button>
        </form>
      </div>

      {/* Profile Section */}
      <div style={{
        background: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: '12px',
        padding: '32px',
        marginBottom: '24px'
      }}>
        <h2 style={{
          fontSize: '20px',
          fontWeight: '600',
          color: '#1a202c',
          marginBottom: '20px'
        }}>
          Perfil
        </h2>
        <form onSubmit={handleUpdateProfile}>
          <div style={{ marginBottom: '16px' }}>
            <label style={{
              display: 'block',
              fontSize: '14px',
              fontWeight: '500',
              color: '#475569',
              marginBottom: '8px'
            }}>
              Nombre
            </label>
            <input
              type="text"
              value={userName}
              onChange={(e) => setUserName(e.target.value)}
              placeholder="Tu nombre"
              style={{
                width: '100%',
                padding: '12px 16px',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                outline: 'none',
                transition: 'all 0.2s'
              }}
              onFocus={(e) => {
                e.target.style.borderColor = '#cbd5e1'
              }}
              onBlur={(e) => {
                e.target.style.borderColor = '#e2e8f0'
              }}
            />
          </div>
          <div style={{ marginBottom: '16px' }}>
            <label style={{
              display: 'block',
              fontSize: '14px',
              fontWeight: '500',
              color: '#475569',
              marginBottom: '8px'
            }}>
              Email
            </label>
            <input
              type="email"
              value={email}
              disabled
              style={{
                width: '100%',
                padding: '12px 16px',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                background: '#f8f9fa',
                color: '#94a3b8',
                cursor: 'not-allowed'
              }}
            />
            <p style={{
              fontSize: '12px',
              color: '#94a3b8',
              marginTop: '6px'
            }}>
              El email no se puede cambiar
            </p>
          </div>
          <button
            type="submit"
            disabled={loading}
            style={{
              padding: '10px 20px',
              background: '#1a202c',
              color: '#ffffff',
              border: 'none',
              borderRadius: '8px',
              fontSize: '14px',
              fontWeight: '500',
              cursor: loading ? 'not-allowed' : 'pointer',
              opacity: loading ? 0.6 : 1
            }}
          >
            {loading ? 'Guardando...' : 'Guardar'}
          </button>
        </form>
      </div>

      {/* Password Section */}
      <div style={{
        background: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: '12px',
        padding: '32px',
        marginBottom: '24px'
      }}>
        <h2 style={{
          fontSize: '20px',
          fontWeight: '600',
          color: '#1a202c',
          marginBottom: '20px'
        }}>
          Cambiar Contraseña
        </h2>
        <form onSubmit={handleChangePassword}>
          <div style={{ marginBottom: '16px' }}>
            <label style={{
              display: 'block',
              fontSize: '14px',
              fontWeight: '500',
              color: '#475569',
              marginBottom: '8px'
            }}>
              Contraseña Actual
            </label>
            <input
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="Contraseña actual"
              style={{
                width: '100%',
                padding: '12px 16px',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                outline: 'none',
                transition: 'all 0.2s'
              }}
              onFocus={(e) => {
                e.target.style.borderColor = '#cbd5e1'
              }}
              onBlur={(e) => {
                e.target.style.borderColor = '#e2e8f0'
              }}
            />
          </div>
          <div style={{ marginBottom: '16px' }}>
            <label style={{
              display: 'block',
              fontSize: '14px',
              fontWeight: '500',
              color: '#475569',
              marginBottom: '8px'
            }}>
              Nueva Contraseña
            </label>
            <input
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Nueva contraseña"
              style={{
                width: '100%',
                padding: '12px 16px',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                outline: 'none',
                transition: 'all 0.2s'
              }}
              onFocus={(e) => {
                e.target.style.borderColor = '#cbd5e1'
              }}
              onBlur={(e) => {
                e.target.style.borderColor = '#e2e8f0'
              }}
            />
          </div>
          <div style={{ marginBottom: '20px' }}>
            <label style={{
              display: 'block',
              fontSize: '14px',
              fontWeight: '500',
              color: '#475569',
              marginBottom: '8px'
            }}>
              Confirmar Nueva Contraseña
            </label>
            <input
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Confirmar nueva contraseña"
              style={{
                width: '100%',
                padding: '12px 16px',
                border: '1px solid #e2e8f0',
                borderRadius: '8px',
                fontSize: '15px',
                outline: 'none',
                transition: 'all 0.2s'
              }}
              onFocus={(e) => {
                e.target.style.borderColor = '#cbd5e1'
              }}
              onBlur={(e) => {
                e.target.style.borderColor = '#e2e8f0'
              }}
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            style={{
              padding: '10px 20px',
              background: '#1a202c',
              color: '#ffffff',
              border: 'none',
              borderRadius: '8px',
              fontSize: '14px',
              fontWeight: '500',
              cursor: loading ? 'not-allowed' : 'pointer',
              opacity: loading ? 0.6 : 1
            }}
          >
            {loading ? 'Cambiando...' : 'Cambiar Contraseña'}
          </button>
        </form>
      </div>

      {/* Logout Section */}
      <div style={{
        background: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: '12px',
        padding: '32px'
      }}>
        <h2 style={{
          fontSize: '20px',
          fontWeight: '600',
          color: '#1a202c',
          marginBottom: '12px'
        }}>
          Cerrar Sesión
        </h2>
        <p style={{
          fontSize: '14px',
          color: '#64748b',
          marginBottom: '20px'
        }}>
          Cierra tu sesión de forma segura
        </p>
        <button
          onClick={handleLogout}
          style={{
            padding: '10px 20px',
            background: '#fee2e2',
            color: '#991b1b',
            border: '1px solid #fecaca',
            borderRadius: '8px',
            fontSize: '14px',
            fontWeight: '500',
            cursor: 'pointer',
            transition: 'all 0.2s'
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.background = '#fecaca'
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.background = '#fee2e2'
          }}
        >
          Cerrar Sesión
        </button>
      </div>
    </div>
  )
}

export default Settings

