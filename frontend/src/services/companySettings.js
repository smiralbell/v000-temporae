/**
 * Company Settings API Service
 */
import axios from 'axios'

const API_BASE = '/api/settings'

export const companySettingsAPI = {
  /**
   * Obtener configuración de empresa
   */
  async get(tenantId) {
    const response = await axios.get(`${API_BASE}/company`, {
      params: { tenant_id: tenantId }
    })
    return response.data
  },

  /**
   * Crear o actualizar configuración de empresa
   */
  async save(tenantId, settings) {
    const response = await axios.post(`${API_BASE}/company`, settings, {
      params: { tenant_id: tenantId }
    })
    return response.data
  },

  /**
   * Eliminar configuración de empresa
   */
  async delete(tenantId) {
    const response = await axios.delete(`${API_BASE}/company`, {
      params: { tenant_id: tenantId }
    })
    return response.data
  }
}
