/**
 * Axios API client with JWT auth.
 * Tenant ID sent via X-Tenant-ID header.
 */
import axios from 'axios'

const BASE_URL = import.meta.env.VITE_API_URL || '/api/v1'

export const api = axios.create({
  baseURL: BASE_URL,
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  const tenantId = localStorage.getItem('tenant_id')
  if (token) config.headers.Authorization = `Bearer ${token}`
  if (tenantId) config.headers['X-Tenant-ID'] = tenantId
  return config
})

api.interceptors.response.use(
  (res) => res,
  async (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('access_token')
      const path = window.location.pathname
      if (path !== '/' && path !== '/login' && path !== '/register') {
        window.location.href = '/login'
      }
    }
    return Promise.reject(err)
  }
)

export const publicApi = {
  listClinics: () => api.get('/public/clinics'),
  createVoiceSession: (tenant_id: string) => api.post('/public/voice/session', { tenant_id }),
}

export const superadminApi = {
  listClinics: () => api.get('/superadmin/clinics'),
  createClinic: (data: object) => api.post('/superadmin/clinics', data),
  updateClinic: (id: string, data: object) => api.patch(`/superadmin/clinics/${id}`, data),
  toggleClinicStatus: (id: string, enabled: boolean) =>
    api.patch(`/superadmin/clinics/${id}/status`, { enabled }),
  deleteClinic: (id: string) => api.delete(`/superadmin/clinics/${id}`),
  syncClinicVoice: (id: string) => api.post(`/superadmin/clinics/${id}/sync-voice`),
  syncAllVoices: () => api.post('/superadmin/sync-all-voices'),
  listPlans: () => api.get('/superadmin/plans'),
  createPlan: (data: object) => api.post('/superadmin/plans', data),
  updatePlan: (id: string, data: object) => api.patch(`/superadmin/plans/${id}`, data),
  deletePlan: (id: string) => api.delete(`/superadmin/plans/${id}`),
  listOwners: () => api.get('/superadmin/owners'),
  toggleOwnerStatus: (id: string, is_active: boolean) =>
    api.patch(`/superadmin/owners/${id}/status`, { is_active }),
  getPlatformStatus: () => api.get('/superadmin/platform-status'),
}

export const authApi = {
  register: (data: { email: string; password: string; full_name: string }) =>
    api.post('/auth/register', data),
  login: (data: { email: string; password: string }) =>
    api.post('/auth/login', data),
  me: () => api.get('/auth/me'),
}

export const tenantApi = {
  listMy: () => api.get('/tenants'),
  create: (data: { name: string; slug: string; business_type: string; timezone: string }) =>
    api.post('/tenants', data),
  getCurrent: () => api.get('/tenants/current'),
  update: (data: { name?: string; timezone?: string }) =>
    api.patch('/tenants/current', data),
  listMembers: () => api.get('/tenants/current/members'),
}

export const businessApi = {
  getProfile: () => api.get('/business/profile'),
  upsertProfile: (data: object) => api.post('/business/profile', data),
  getHours: () => api.get('/business/hours'),
  setHours: (data: object[]) => api.post('/business/hours', data),
  getHolidays: () => api.get('/business/holidays'),
  addHoliday: (data: object) => api.post('/business/holidays', data),
  deleteHoliday: (id: string) => api.delete(`/business/holidays/${id}`),
}

export const servicesApi = {
  list: () => api.get('/services'),
  create: (data: object) => api.post('/services', data),
  update: (id: string, data: object) => api.patch(`/services/${id}`, data),
  delete: (id: string) => api.delete(`/services/${id}`),
}

export const staffApi = {
  list: () => api.get('/staff'),
  create: (data: object) => api.post('/staff', data),
  get: (id: string) => api.get(`/staff/${id}`),
  update: (id: string, data: object) => api.patch(`/staff/${id}`, data),
  deactivate: (id: string) => api.delete(`/staff/${id}`),
  getSchedules: (id: string) => api.get(`/staff/${id}/schedules`),
  setSchedules: (id: string, data: object[]) => api.post(`/staff/${id}/schedules`, data),
  getBreaks: (id: string) => api.get(`/staff/${id}/breaks`),
  setBreaks: (id: string, data: object[]) => api.post(`/staff/${id}/breaks`, data),
  getLeaves: (id: string) => api.get(`/staff/${id}/leaves`),
  addLeave: (id: string, data: object) => api.post(`/staff/${id}/leaves`, data),
  assignServices: (id: string, service_ids: string[]) =>
    api.post(`/staff/${id}/services`, { service_ids }),
}

export const availabilityApi = {
  search: (data: { service_id: string; date: string; staff_id?: string | null }) =>
    api.post('/availability/search', data),
}

export const appointmentsApi = {
  list: (status?: string) => api.get('/appointments', { params: { status } }),
  get: (id: string) => api.get(`/appointments/${id}`),
  create: (data: object) => api.post('/appointments', data),
  confirm: (id: string) => api.post(`/appointments/${id}/confirm`),
  reschedule: (id: string, data: object) => api.post(`/appointments/${id}/reschedule`, data),
  cancel: (id: string, reason?: string) => api.post(`/appointments/${id}/cancel`, { reason }),
  complete: (id: string) => api.post(`/appointments/${id}/complete`),
  noShow: (id: string) => api.post(`/appointments/${id}/no-show`),
}

export const customersApi = {
  list: (search?: string) => api.get('/customers', { params: { search } }),
  get: (id: string) => api.get(`/customers/${id}`),
  update: (id: string, data: object) => api.patch(`/customers/${id}`, data),
}

export const agentsApi = {
  list: () => api.get('/agents'),
  create: (data: { name: string; language: string }) => api.post('/agents', data),
  update: (id: string, data: object) => api.patch(`/agents/${id}`, data),
  publish: (id: string, data?: { voice_provider?: string; voice_id?: string; voice_gender?: string }) =>
    api.post(`/agents/${id}/publish`, data || {}),
  test: (id: string) => api.post(`/agents/${id}/test`),
}

export const voiceApi = {
  createBrowserSession: (agent_id: string) => api.post('/voice/browser/session', { agent_id }),
  listCalls: () => api.get('/calls'),
  getCall: (id: string) => api.get(`/calls/${id}`),
  handoff: (id: string) => api.post(`/calls/${id}/handoff`),
}

export const analyticsApi = {
  overview: () => api.get('/analytics/overview'),
  calls: () => api.get('/analytics/calls'),
  bookings: () => api.get('/analytics/bookings'),
}

export const notificationsApi = {
  list: () => api.get('/notifications'),
  testEmail: (recipient: string, message?: string) =>
    api.post('/notifications/test', { recipient, message }),
  listIntegrations: () => api.get('/integrations'),
  configureEmail: (data: { provider: string; from_email: string; api_key?: string }) =>
    api.post('/integrations/email', data),
}
