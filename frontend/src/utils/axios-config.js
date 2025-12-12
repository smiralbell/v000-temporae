/**
 * Axios Configuration
 * 
 * Configures axios interceptors to automatically add authentication token
 * to all requests, ensuring no 401 errors due to missing tokens.
 */

import axios from 'axios'

// Request interceptor: Add token to EVERY request automatically
axios.interceptors.request.use(
  (config) => {
    // Always check localStorage for token before making request
    const token = localStorage.getItem('token')
    
    if (token) {
      config.headers['Authorization'] = `Bearer ${token}`
    }
    
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

// Response interceptor: Handle 401 errors globally
axios.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Token expired or invalid
      const currentPath = window.location.pathname
      
      // Don't redirect if already on login page
      if (currentPath !== '/login' && !currentPath.includes('/oauth/callback')) {
        console.warn('Authentication failed - token may be expired')
        // Could redirect to login here if needed
        // But we'll let the app handle it naturally
      }
    }
    
    return Promise.reject(error)
  }
)

console.log('✅ Axios interceptors configured - token will be added to all requests')

export default axios

