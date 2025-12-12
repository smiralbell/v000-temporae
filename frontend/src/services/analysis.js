/**
 * Analysis API Service
 */
import axios from 'axios'

const API_BASE = '/api/analysis'

export const analysisAPI = {
  /**
   * Enviar análisis a la API de Eliseo
   */
  async submit(tenantId, userId, startDate, endDate) {
    const response = await axios.post(`${API_BASE}/submit`, {
      tenant_id: tenantId,
      user_id: userId,
      start_date: startDate,
      end_date: endDate
    })
    return response.data
  },

  /**
   * Verificar disponibilidad de datos en un rango de fechas
   */
  async checkData(tenantId, startDate, endDate) {
    const response = await axios.get(`${API_BASE}/check-data`, {
      params: {
        tenant_id: tenantId,
        start_date: startDate,
        end_date: endDate
      }
    })
    return response.data
  }
}
