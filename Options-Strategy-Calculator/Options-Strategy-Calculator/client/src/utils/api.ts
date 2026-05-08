import axios from 'axios';

const TOKEN_KEY = 'oa_auth_token';

export function getStoredToken(): string {
  return sessionStorage.getItem(TOKEN_KEY) || '';
}

export function setStoredToken(token: string) {
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearStoredToken() {
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem('oa_access_granted');
}

const api = axios.create({ baseURL: '/api' });

api.interceptors.request.use(config => {
  const token = getStoredToken();
  if (token) {
    config.headers['Authorization'] = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  res => res,
  err => {
    if (err.response?.status === 401) {
      clearStoredToken();
      window.dispatchEvent(new CustomEvent('oa:unauthorized'));
    }
    return Promise.reject(err);
  }
);

export async function authenticate(code: string): Promise<string> {
  const { data } = await axios.post('/api/auth', { code });
  const token = data.token as string;
  setStoredToken(token);
  return token;
}

export async function fetchQuote(ticker: string) {
  const { data } = await api.get('/quote', { params: { ticker } });
  return data;
}

export async function fetchDividend(ticker: string) {
  const { data } = await api.get('/dividend', { params: { ticker } });
  return data;
}

export async function fetchOptionsChain(ticker: string) {
  const { data } = await api.get('/options', { params: { ticker } });
  return data;
}

export async function fetchTreasuryCurve() {
  const { data } = await api.get('/treasury_curve');
  return data;
}

export async function computeOptions(payload: any) {
  const { data } = await api.post('/options/compute', payload);
  return data;
}

export async function downloadOptionsPdf(payload: any): Promise<Blob> {
  const { data } = await api.post('/options/pdf', payload, { responseType: 'blob' });
  return data;
}

export async function downloadOptionsCsv(payload: any): Promise<Blob> {
  const { data } = await api.post('/options/csv', payload, { responseType: 'blob' });
  return data;
}
