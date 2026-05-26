import axios from 'axios';

const API_BASE = process.env.REACT_APP_API_URL || 'http://localhost:8000/api';

const api = axios.create({ baseURL: API_BASE });

api.interceptors.request.use(config => {
  const token = localStorage.getItem('access_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  res => res,
  async err => {
    if (err.response?.status === 401) {
      const refresh = localStorage.getItem('refresh_token');
      if (refresh) {
        try {
          const res = await axios.post(`${API_BASE}/token/refresh/`, { refresh });
          localStorage.setItem('access_token', res.data.access);
          err.config.headers.Authorization = `Bearer ${res.data.access}`;
          return api(err.config);
        } catch {
          localStorage.clear();
          window.location.href = '/login';
        }
      }
    }
    return Promise.reject(err);
  }
);

export const login = (username, password) =>
  axios.post(`${API_BASE}/token/`, { username, password });

export const getMe = () => api.get('/me/');
export const getStats = () => api.get('/dashboard/stats/');
export const getEmissions = (params) => api.get('/emissions/', { params });
export const reviewRow = (id, data) => api.patch(`/emissions/${id}/review/`, data);
export const getIngestionRuns = (params) => api.get('/ingest/runs/', { params });
export const uploadFile = (formData) => api.post('/ingest/upload/', formData, {
  headers: { 'Content-Type': 'multipart/form-data' }
});
export const bulkLock = (run_id) => api.post('/emissions/bulk-lock/', { run_id });

export default api;
