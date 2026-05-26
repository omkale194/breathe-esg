import React, { useState, useEffect, createContext, useContext } from 'react';
import { login as apiLogin, getMe } from './api';
import Dashboard from './components/Dashboard';
import './index.css';

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

function LoginPage({ onLogin }) {
  const [form, setForm] = useState({ username: 'analyst', password: 'analyst123' });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      const res = await apiLogin(form.username, form.password);
      localStorage.setItem('access_token', res.data.access);
      localStorage.setItem('refresh_token', res.data.refresh);
      const me = await getMe();
      onLogin(me.data);
    } catch {
      setError('Invalid credentials');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center',
      background: 'var(--bg)',
    }}>
      <div style={{
        width: 380, padding: 40,
        background: 'var(--bg2)', border: '1px solid var(--border)',
        borderRadius: 8,
      }}>
        <div style={{ marginBottom: 32 }}>
          <div style={{ fontSize: 11, letterSpacing: 3, color: 'var(--teal)', marginBottom: 8, fontFamily: 'IBM Plex Mono' }}>
            BREATHE ESG
          </div>
          <div style={{ fontSize: 22, fontWeight: 600 }}>Analyst Dashboard</div>
          <div style={{ color: 'var(--text2)', marginTop: 4, fontSize: 13 }}>
            Emissions data review & approval
          </div>
        </div>

        <form onSubmit={handleSubmit}>
          {['username', 'password'].map(field => (
            <div key={field} style={{ marginBottom: 16 }}>
              <label style={{ display: 'block', fontSize: 11, color: 'var(--text2)', marginBottom: 6, letterSpacing: 1 }}>
                {field.toUpperCase()}
              </label>
              <input
                type={field === 'password' ? 'password' : 'text'}
                value={form[field]}
                onChange={e => setForm(f => ({ ...f, [field]: e.target.value }))}
                style={{
                  width: '100%', padding: '10px 14px',
                  background: 'var(--bg3)', border: '1px solid var(--border2)',
                  borderRadius: 6, color: 'var(--text)', fontSize: 14,
                }}
              />
            </div>
          ))}

          {error && (
            <div style={{ color: 'var(--red)', fontSize: 13, marginBottom: 16 }}>{error}</div>
          )}

          <button type="submit" disabled={loading} style={{
            width: '100%', padding: '11px',
            background: 'var(--teal)', color: '#fff', borderRadius: 6,
            fontWeight: 600, fontSize: 14,
            opacity: loading ? 0.7 : 1,
          }}>
            {loading ? 'Signing in…' : 'Sign In'}
          </button>
        </form>

        <div style={{ marginTop: 24, padding: 14, background: 'var(--bg3)', borderRadius: 6, fontSize: 12, color: 'var(--text2)' }}>
          <div style={{ marginBottom: 4, fontWeight: 500 }}>Demo credentials</div>
          <div>analyst / analyst123 · admin / admin123</div>
        </div>
      </div>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = localStorage.getItem('access_token');
    if (token) {
      getMe().then(res => setUser(res.data)).catch(() => {}).finally(() => setLoading(false));
    } else {
      setLoading(false);
    }
  }, []);

  const handleLogout = () => {
    localStorage.clear();
    setUser(null);
  };

  if (loading) return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text2)' }}>
      Loading…
    </div>
  );

  return (
    <AuthContext.Provider value={{ user, logout: handleLogout }}>
      {user ? <Dashboard /> : <LoginPage onLogin={setUser} />}
    </AuthContext.Provider>
  );
}
