import axios from 'axios'

const api = axios.create({
  baseURL: 'http://localhost:8000',
  headers: {
    'Content-Type': 'application/json'
  }
})

export async function processJob(url) {
  const response = await api.post('/api/process-job', { jd_url: url })
  return response.data
}

export async function getJobs(filters = {}) {
  const params = {}
  if (filters.status) params.status = filters.status
  const response = await api.get('/api/jobs', { params })
  return response.data
}

export async function updateStatus(rowId, status) {
  const response = await api.patch(`/api/jobs/${rowId}/status`, { status })
  return response.data
}

export async function getJob(rowId) {
  const response = await api.get(`/api/jobs/${rowId}`)
  return response.data
}

export async function getPipelineRuns(limit = 20) {
  const response = await api.get('/api/pipeline/runs', { params: { limit } })
  return response.data
}

export async function getPipelineStats() {
  const response = await api.get('/api/pipeline/stats')
  return response.data
}

export default api
