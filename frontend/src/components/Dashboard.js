import React, { useState, useEffect, useCallback } from 'react';
import { useAuth } from '../App';
import { getStats, getEmissions, getIngestionRuns, uploadFile, reviewRow, bulkLock } from '../api';
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell
} from 'recharts';

// ---- Tiny components ----

const Badge = ({ color, children }) => (
  <span style={{
    display: 'inline-block', padding: '2px 8px', borderRadius: 4, fontSize: 11,
    fontFamily: 'IBM Plex Mono', letterSpacing: 0.5,
    background: color + '22', color: color, border: `1px solid ${color}44`
  }}>{children}</span>
);

const statusColor = {
  pending: '#f59e0b', approved: '#22c55e', flagged: '#ef4444', locked: '#3b82f6'
};
const scopeColor = { 1: '#f97316', 2: '#3b82f6', 3: '#a855f7' };

const StatusBadge = ({ s }) => <Badge color={statusColor[s] || '#888'}>{s}</Badge>;
const ScopeBadge = ({ s }) => <Badge color={scopeColor[s] || '#888'}>Scope {s}</Badge>;

const Stat = ({ label, value, sub, color }) => (
  <div style={{
    padding: '16px 20px', background: 'var(--bg2)', border: '1px solid var(--border)',
    borderRadius: 8,
  }}>
    <div style={{ fontSize: 11, color: 'var(--text3)', letterSpacing: 1, marginBottom: 6 }}>{label}</div>
    <div style={{ fontSize: 26, fontWeight: 600, color: color || 'var(--text)', fontFamily: 'IBM Plex Mono' }}>
      {value}
    </div>
    {sub && <div style={{ fontSize: 11, color: 'var(--text2)', marginTop: 2 }}>{sub}</div>}
  </div>
);

const Btn = ({ onClick, children, variant = 'ghost', disabled }) => {
  const styles = {
    ghost: { background: 'var(--bg3)', color: 'var(--text2)', border: '1px solid var(--border2)' },
    green: { background: '#22c55e22', color: '#22c55e', border: '1px solid #22c55e44' },
    red: { background: '#ef444422', color: '#ef4444', border: '1px solid #ef444444' },
    blue: { background: '#3b82f622', color: '#3b82f6', border: '1px solid #3b82f644' },
    teal: { background: '#14b8a622', color: '#14b8a6', border: '1px solid #14b8a644' },
  };
  return (
    <button onClick={onClick} disabled={disabled} style={{
      padding: '6px 14px', borderRadius: 6, fontSize: 13, fontWeight: 500,
      cursor: disabled ? 'not-allowed' : 'pointer', opacity: disabled ? 0.5 : 1,
      transition: 'opacity 0.15s',
      ...styles[variant],
    }}>{children}</button>
  );
};

// ---- Upload Panel ----
function UploadPanel({ onSuccess }) {
  const [source, setSource] = useState('sap');
  const [file, setFile] = useState(null);
  const [status, setStatus] = useState('idle');
  const [result, setResult] = useState(null);

  const handleUpload = async () => {
    if (!file) return;
    setStatus('uploading');
    const fd = new FormData();
    fd.append('source_type', source);
    fd.append('file', file);
    try {
      const res = await uploadFile(fd);
      setResult(res.data);
      setStatus('done');
      onSuccess();
    } catch (e) {
      setStatus('error');
      setResult({ error: e.response?.data?.error || 'Upload failed' });
    }
  };

  const sourceLabels = {
    sap: 'SAP Fuel & Procurement',
    utility: 'Utility / Electricity',
    travel: 'Corporate Travel',
  };

  return (
    <div style={{
      padding: 24, background: 'var(--bg2)', border: '1px solid var(--border)',
      borderRadius: 8,
    }}>
      <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 16 }}>Upload Data File</div>

      <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
        {Object.entries(sourceLabels).map(([key, label]) => (
          <button key={key} onClick={() => setSource(key)} style={{
            padding: '6px 14px', borderRadius: 6, fontSize: 12,
            background: source === key ? 'var(--teal)' : 'var(--bg3)',
            color: source === key ? '#fff' : 'var(--text2)',
            border: `1px solid ${source === key ? 'var(--teal)' : 'var(--border2)'}`,
            cursor: 'pointer',
          }}>{label}</button>
        ))}
      </div>

      <div style={{
        border: '2px dashed var(--border2)', borderRadius: 8, padding: 28,
        textAlign: 'center', marginBottom: 16,
        background: file ? 'var(--bg3)' : 'transparent',
        transition: 'background 0.2s',
      }}>
        <input type="file" accept=".csv,.txt" id="file-upload" style={{ display: 'none' }}
          onChange={e => { setFile(e.target.files[0]); setStatus('idle'); setResult(null); }} />
        <label htmlFor="file-upload" style={{ cursor: 'pointer', color: 'var(--text2)', fontSize: 13 }}>
          {file ? (
            <span style={{ color: 'var(--teal)', fontFamily: 'IBM Plex Mono' }}>✓ {file.name}</span>
          ) : (
            <>Click to select CSV file<br /><span style={{ fontSize: 11, color: 'var(--text3)' }}>SAP flat-file, utility portal export, Navan/Concur trip report</span></>
          )}
        </label>
      </div>

      <Btn onClick={handleUpload} disabled={!file || status === 'uploading'} variant="teal">
        {status === 'uploading' ? 'Processing…' : 'Upload & Ingest'}
      </Btn>

      {result && (
        <div style={{
          marginTop: 14, padding: 14, borderRadius: 6, fontSize: 12, fontFamily: 'IBM Plex Mono',
          background: result.error ? 'var(--red-dim)' : 'var(--bg3)',
          border: `1px solid ${result.error ? 'var(--red)' : 'var(--border)'}`,
          color: result.error ? 'var(--red)' : 'var(--text2)',
        }}>
          {result.error ? `Error: ${result.error}` :
            `✓ ${result.row_count} rows ingested · ${result.error_count} parse errors · Status: ${result.status}`}
        </div>
      )}
    </div>
  );
}

// ---- Row Detail Modal ----
function RowModal({ row, onClose, onUpdate }) {
  const [note, setNote] = useState(row.analyst_note || '');
  const [saving, setSaving] = useState(false);

  const doAction = async (newStatus) => {
    setSaving(true);
    try {
      const res = await reviewRow(row.id, { status: newStatus, analyst_note: note });
      onUpdate(res.data);
      onClose();
    } finally {
      setSaving(false);
    }
  };

  const fmtVal = (v) => v != null ? Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 }) : '—';

  const fields = [
    ['Activity Date', row.activity_date],
    ['Scope', `Scope ${row.scope} — ${row.category}`],
    ['Emission Type', row.emission_type],
    ['Site', `${row.site_code || '—'} ${row.site_name ? '· ' + row.site_name : ''}`],
    row.quantity_kwh != null && ['Consumption (kWh)', fmtVal(row.quantity_kwh)],
    row.quantity_litres != null && ['Volume (litres)', fmtVal(row.quantity_litres)],
    row.quantity_km != null && ['Distance (km)', fmtVal(row.quantity_km)],
    row.co2e_tonnes != null && ['Est. tCO₂e', fmtVal(row.co2e_tonnes)],
    row.vendor_name && ['Vendor', `${row.vendor_name} (${row.vendor_id})`],
    row.origin && ['Route', `${row.origin} → ${row.destination} (${row.travel_class})`],
    row.billing_period_start && ['Billing Period', `${row.billing_period_start} → ${row.billing_period_end}`],
    ['Source', `${row.source_type} · Row ${row.source_row_index}`],
    row.emission_factor_source && ['EF Source', row.emission_factor_source],
  ].filter(Boolean);

  return (
    <div style={{
      position: 'fixed', inset: 0, background: '#000a', display: 'flex',
      alignItems: 'center', justifyContent: 'center', zIndex: 100,
    }} onClick={onClose}>
      <div style={{
        width: 620, maxHeight: '85vh', overflow: 'auto',
        background: 'var(--bg2)', border: '1px solid var(--border2)',
        borderRadius: 10, padding: 28,
      }} onClick={e => e.stopPropagation()}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
          <div>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <ScopeBadge s={row.scope} />
              <StatusBadge s={row.status} />
              {row.is_suspicious && <Badge color="#ef4444">⚠ Suspicious</Badge>}
            </div>
            <div style={{ fontSize: 16, fontWeight: 600, marginTop: 8 }}>{row.emission_type}</div>
          </div>
          <button onClick={onClose} style={{ background: 'none', color: 'var(--text2)', fontSize: 20 }}>×</button>
        </div>

        {row.is_suspicious && (
          <div style={{
            padding: 12, marginBottom: 16, borderRadius: 6, fontSize: 12,
            background: '#ef444411', border: '1px solid #ef444433', color: '#ef4444',
          }}>⚠ {row.suspicious_reason}</div>
        )}

        <table style={{ width: '100%', borderCollapse: 'collapse', marginBottom: 20 }}>
          <tbody>
            {fields.map(([label, val]) => (
              <tr key={label} style={{ borderBottom: '1px solid var(--border)' }}>
                <td style={{ padding: '8px 0', color: 'var(--text3)', fontSize: 12, width: 160 }}>{label}</td>
                <td style={{ padding: '8px 0', fontFamily: 'IBM Plex Mono', fontSize: 12, color: 'var(--text)' }}>{val}</td>
              </tr>
            ))}
          </tbody>
        </table>

        {/* Raw source */}
        <details style={{ marginBottom: 16 }}>
          <summary style={{ fontSize: 12, color: 'var(--text2)', cursor: 'pointer', marginBottom: 8 }}>
            Raw source data
          </summary>
          <pre style={{
            fontSize: 11, padding: 12, background: 'var(--bg3)',
            borderRadius: 6, overflow: 'auto', color: 'var(--text2)',
            fontFamily: 'IBM Plex Mono',
          }}>{JSON.stringify(row.raw_source_data, null, 2)}</pre>
        </details>

        {/* Audit log */}
        {row.audit_logs?.length > 0 && (
          <div style={{ marginBottom: 16 }}>
            <div style={{ fontSize: 11, color: 'var(--text3)', marginBottom: 8 }}>AUDIT TRAIL</div>
            {row.audit_logs.map(log => (
              <div key={log.id} style={{
                fontSize: 11, padding: '6px 0', borderBottom: '1px solid var(--border)',
                color: 'var(--text2)', fontFamily: 'IBM Plex Mono',
              }}>
                {log.timestamp.substring(0, 16)} · {log.user_name} · {log.action}
                {log.note && <span style={{ color: 'var(--text3)' }}> — {log.note}</span>}
              </div>
            ))}
          </div>
        )}

        {/* Actions */}
        {row.status !== 'locked' && (
          <div>
            <div style={{ fontSize: 11, color: 'var(--text3)', marginBottom: 8 }}>ANALYST NOTE</div>
            <textarea
              value={note}
              onChange={e => setNote(e.target.value)}
              rows={2}
              placeholder="Add a note (optional)…"
              style={{
                width: '100%', padding: '8px 12px',
                background: 'var(--bg3)', border: '1px solid var(--border2)',
                borderRadius: 6, color: 'var(--text)', fontSize: 13, marginBottom: 12, resize: 'vertical',
              }}
            />
            <div style={{ display: 'flex', gap: 8 }}>
              {row.status !== 'approved' && (
                <Btn variant="green" onClick={() => doAction('approved')} disabled={saving}>
                  ✓ Approve
                </Btn>
              )}
              {row.status !== 'flagged' && (
                <Btn variant="red" onClick={() => doAction('flagged')} disabled={saving}>
                  ⚑ Flag
                </Btn>
              )}
              {row.status !== 'pending' && (
                <Btn variant="ghost" onClick={() => doAction('pending')} disabled={saving}>
                  Reset to Pending
                </Btn>
              )}
            </div>
          </div>
        )}
        {row.status === 'locked' && (
          <div style={{ color: 'var(--blue)', fontSize: 12, fontFamily: 'IBM Plex Mono' }}>
            🔒 Locked for audit on {row.locked_at?.substring(0, 10)}
          </div>
        )}
      </div>
    </div>
  );
}

// ---- Main Dashboard ----
export default function Dashboard() {
  const { user, logout } = useAuth();
  const [tab, setTab] = useState('overview');
  const [stats, setStats] = useState(null);
  const [rows, setRows] = useState([]);
  const [rowsMeta, setRowsMeta] = useState({});
  const [runs, setRuns] = useState([]);
  const [filters, setFilters] = useState({ scope: '', status: '', suspicious: '', source_type: '' });
  const [selectedRow, setSelectedRow] = useState(null);
  const [page, setPage] = useState(1);

  const loadStats = useCallback(() => getStats().then(r => setStats(r.data)), []);
  const loadRows = useCallback((pg = 1) => {
    const params = { page: pg };
    if (filters.scope) params.scope = filters.scope;
    if (filters.status) params.status = filters.status;
    if (filters.suspicious) params.suspicious = filters.suspicious;
    if (filters.source_type) params.source_type = filters.source_type;
    getEmissions(params).then(r => {
      setRows(r.data.results || r.data);
      setRowsMeta(r.data);
    });
  }, [filters]);
  const loadRuns = useCallback(() => getIngestionRuns().then(r => setRuns(r.data.results || r.data)), []);

  useEffect(() => { loadStats(); loadRuns(); }, [loadStats, loadRuns]);
  useEffect(() => { if (tab === 'review') loadRows(page); }, [tab, filters, page, loadRows]);

  const fmtCO2 = (v) => v ? `${Number(v).toFixed(1)} tCO₂e` : '—';
  const fmtN = (v) => Number(v || 0).toLocaleString();

  const chartData = stats ? [
    { name: 'Scope 1', value: stats.by_scope.scope1.co2e, fill: '#f97316' },
    { name: 'Scope 2', value: stats.by_scope.scope2.co2e, fill: '#3b82f6' },
    { name: 'Scope 3', value: stats.by_scope.scope3.co2e, fill: '#a855f7' },
  ] : [];

  const tabs = [
    { id: 'overview', label: 'Overview' },
    { id: 'review', label: 'Review Queue' },
    { id: 'upload', label: 'Ingest Data' },
    { id: 'runs', label: 'Ingestion Runs' },
  ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', minHeight: '100vh', background: 'var(--bg)' }}>
      {/* Header */}
      <div style={{
        borderBottom: '1px solid var(--border)', padding: '0 28px',
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        background: 'var(--bg2)', height: 56,
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 28 }}>
          <div style={{ fontSize: 12, letterSpacing: 3, color: 'var(--teal)', fontFamily: 'IBM Plex Mono' }}>
            BREATHE ESG
          </div>
          <div style={{ display: 'flex', gap: 4 }}>
            {tabs.map(t => (
              <button key={t.id} onClick={() => setTab(t.id)} style={{
                padding: '6px 14px', borderRadius: 6, fontSize: 13,
                background: tab === t.id ? 'var(--bg3)' : 'transparent',
                color: tab === t.id ? 'var(--text)' : 'var(--text2)',
                border: tab === t.id ? '1px solid var(--border2)' : '1px solid transparent',
                cursor: 'pointer',
              }}>{t.label}</button>
            ))}
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
          <span style={{ fontSize: 12, color: 'var(--text2)' }}>
            {user?.first_name} {user?.last_name} · {user?.organisation_name}
          </span>
          <Btn onClick={logout} variant="ghost">Sign out</Btn>
        </div>
      </div>

      <div style={{ flex: 1, padding: '28px', maxWidth: 1280, width: '100%', margin: '0 auto' }}>

        {/* ---- OVERVIEW TAB ---- */}
        {tab === 'overview' && stats && (
          <div>
            <div style={{ marginBottom: 24 }}>
              <div style={{ fontSize: 20, fontWeight: 600 }}>{user?.organisation_name}</div>
              <div style={{ color: 'var(--text2)', fontSize: 13 }}>Emissions data pipeline · Q1 2024</div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 16, marginBottom: 28 }}>
              <Stat label="TOTAL ROWS" value={fmtN(stats.total_rows)} />
              <Stat label="PENDING REVIEW" value={fmtN(stats.pending)} color="var(--amber)" />
              <Stat label="SUSPICIOUS" value={fmtN(stats.suspicious)} color="var(--red)" />
              <Stat label="LOCKED FOR AUDIT" value={fmtN(stats.locked)} color="var(--blue)" />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20, marginBottom: 28 }}>
              {/* Scope breakdown */}
              <div style={{
                padding: 24, background: 'var(--bg2)', border: '1px solid var(--border)', borderRadius: 8,
              }}>
                <div style={{ fontSize: 11, color: 'var(--text3)', letterSpacing: 1, marginBottom: 20 }}>
                  ESTIMATED CO₂e BY SCOPE
                </div>
                <ResponsiveContainer width="100%" height={180}>
                  <BarChart data={chartData} barSize={40}>
                    <XAxis dataKey="name" tick={{ fill: '#8899aa', fontSize: 12 }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fill: '#8899aa', fontSize: 11 }} axisLine={false} tickLine={false}
                      tickFormatter={v => `${v.toFixed(0)} t`} />
                    <Tooltip
                      contentStyle={{ background: 'var(--bg3)', border: '1px solid var(--border2)', borderRadius: 6 }}
                      labelStyle={{ color: 'var(--text)' }}
                      formatter={(v) => [`${v.toFixed(2)} tCO₂e`, '']}
                    />
                    <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                      {chartData.map((entry, i) => <Cell key={i} fill={entry.fill} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
                <div style={{ marginTop: 16, display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 8 }}>
                  {[1, 2, 3].map(s => (
                    <div key={s} style={{ textAlign: 'center' }}>
                      <div style={{ fontSize: 11, color: scopeColor[s], marginBottom: 4 }}>Scope {s}</div>
                      <div style={{ fontSize: 18, fontWeight: 600, fontFamily: 'IBM Plex Mono' }}>
                        {stats.by_scope[`scope${s}`].co2e.toFixed(1)}
                      </div>
                      <div style={{ fontSize: 10, color: 'var(--text3)' }}>tCO₂e est.</div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Review status */}
              <div style={{
                padding: 24, background: 'var(--bg2)', border: '1px solid var(--border)', borderRadius: 8,
              }}>
                <div style={{ fontSize: 11, color: 'var(--text3)', letterSpacing: 1, marginBottom: 20 }}>
                  REVIEW STATUS
                </div>
                {[
                  { label: 'Pending', key: 'pending', color: '#f59e0b' },
                  { label: 'Approved', key: 'approved', color: '#22c55e' },
                  { label: 'Flagged', key: 'flagged', color: '#ef4444' },
                  { label: 'Locked', key: 'locked', color: '#3b82f6' },
                ].map(({ label, key, color }) => {
                  const v = stats[key];
                  const pct = stats.total_rows > 0 ? (v / stats.total_rows * 100) : 0;
                  return (
                    <div key={key} style={{ marginBottom: 14 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                        <span style={{ fontSize: 12, color: 'var(--text2)' }}>{label}</span>
                        <span style={{ fontSize: 12, fontFamily: 'IBM Plex Mono', color }}>{v} ({pct.toFixed(0)}%)</span>
                      </div>
                      <div style={{ height: 4, background: 'var(--bg3)', borderRadius: 2 }}>
                        <div style={{ width: `${pct}%`, height: '100%', background: color, borderRadius: 2, transition: 'width 0.5s' }} />
                      </div>
                    </div>
                  );
                })}

                <div style={{
                  marginTop: 20, padding: '12px 0', borderTop: '1px solid var(--border)',
                  display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                }}>
                  <span style={{ fontSize: 12, color: 'var(--text2)' }}>Total estimated CO₂e</span>
                  <span style={{ fontFamily: 'IBM Plex Mono', fontSize: 18, fontWeight: 600, color: 'var(--teal)' }}>
                    {stats.total_co2e.toFixed(1)} t
                  </span>
                </div>
              </div>
            </div>

            {/* Recent runs */}
            <div style={{
              padding: 24, background: 'var(--bg2)', border: '1px solid var(--border)', borderRadius: 8,
            }}>
              <div style={{ fontSize: 11, color: 'var(--text3)', letterSpacing: 1, marginBottom: 16 }}>
                RECENT INGESTION RUNS
              </div>
              {stats.recent_runs.map(run => (
                <div key={run.id} style={{
                  display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                  padding: '10px 0', borderBottom: '1px solid var(--border)',
                }}>
                  <div>
                    <span style={{ fontFamily: 'IBM Plex Mono', fontSize: 12, color: 'var(--text)' }}>
                      {run.source_type_display}
                    </span>
                    <span style={{ fontSize: 11, color: 'var(--text3)', marginLeft: 12 }}>
                      {run.raw_file_name}
                    </span>
                  </div>
                  <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
                    <span style={{ fontSize: 11, color: 'var(--text3)', fontFamily: 'IBM Plex Mono' }}>
                      {run.row_count} rows · {run.error_count} errors
                    </span>
                    <Badge color={run.status === 'done' ? '#22c55e' : '#f59e0b'}>{run.status}</Badge>
                    <span style={{ fontSize: 11, color: 'var(--text3)' }}>
                      {run.created_at?.substring(0, 10)}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* ---- REVIEW TAB ---- */}
        {tab === 'review' && (
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
              <div style={{ fontSize: 18, fontWeight: 600 }}>Review Queue</div>
              <div style={{ fontSize: 12, color: 'var(--text2)' }}>
                {rowsMeta.count || rows.length} rows
              </div>
            </div>

            {/* Filters */}
            <div style={{ display: 'flex', gap: 10, marginBottom: 18, flexWrap: 'wrap' }}>
              {[
                { key: 'status', label: 'Status', opts: ['', 'pending', 'approved', 'flagged', 'locked'] },
                { key: 'scope', label: 'Scope', opts: ['', '1', '2', '3'] },
                { key: 'source_type', label: 'Source', opts: ['', 'sap', 'utility', 'travel'] },
                { key: 'suspicious', label: 'Suspicious', opts: ['', 'true'] },
              ].map(({ key, label, opts }) => (
                <select key={key} value={filters[key]}
                  onChange={e => { setFilters(f => ({ ...f, [key]: e.target.value })); setPage(1); }}
                  style={{
                    padding: '7px 12px', background: 'var(--bg2)', color: 'var(--text2)',
                    border: '1px solid var(--border2)', borderRadius: 6, fontSize: 13,
                  }}>
                  {opts.map(o => <option key={o} value={o}>{o || `All ${label}s`}</option>)}
                </select>
              ))}
              <Btn variant="ghost" onClick={() => { setFilters({ scope: '', status: '', suspicious: '', source_type: '' }); setPage(1); }}>
                Clear
              </Btn>
            </div>

            {/* Table */}
            <div style={{
              background: 'var(--bg2)', border: '1px solid var(--border)', borderRadius: 8,
              overflow: 'hidden',
            }}>
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--border)' }}>
                    {['Date', 'Scope', 'Type', 'Site / Route', 'Quantity', 'Est. tCO₂e', 'Source', 'Status', ''].map(h => (
                      <th key={h} style={{
                        padding: '10px 14px', textAlign: 'left',
                        fontSize: 11, color: 'var(--text3)', letterSpacing: 1, fontWeight: 500,
                      }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map(row => (
                    <tr key={row.id} onClick={() => setSelectedRow(row)}
                      style={{
                        borderBottom: '1px solid var(--border)', cursor: 'pointer',
                        background: row.is_suspicious ? '#ef444408' : 'transparent',
                        transition: 'background 0.1s',
                      }}
                      onMouseEnter={e => e.currentTarget.style.background = row.is_suspicious ? '#ef444415' : 'var(--bg3)'}
                      onMouseLeave={e => e.currentTarget.style.background = row.is_suspicious ? '#ef444408' : 'transparent'}
                    >
                      <td style={{ padding: '10px 14px', fontFamily: 'IBM Plex Mono', fontSize: 12, color: 'var(--text2)' }}>
                        {row.activity_date}
                      </td>
                      <td style={{ padding: '10px 14px' }}><ScopeBadge s={row.scope} /></td>
                      <td style={{ padding: '10px 14px', fontSize: 12, color: 'var(--text)', maxWidth: 160 }}>
                        {row.emission_type}
                        {row.is_suspicious && <span style={{ color: 'var(--red)', marginLeft: 6 }}>⚠</span>}
                      </td>
                      <td style={{ padding: '10px 14px', fontSize: 12, color: 'var(--text2)' }}>
                        {row.origin ? `${row.origin}→${row.destination}` : (row.site_code || row.site_name || '—')}
                      </td>
                      <td style={{ padding: '10px 14px', fontFamily: 'IBM Plex Mono', fontSize: 12, color: 'var(--text)' }}>
                        {row.quantity_kwh != null && `${Number(row.quantity_kwh).toLocaleString()} kWh`}
                        {row.quantity_litres != null && `${Number(row.quantity_litres).toLocaleString()} L`}
                        {row.quantity_km != null && `${Number(row.quantity_km).toLocaleString()} km`}
                        {row.quantity_original != null && !row.quantity_kwh && !row.quantity_litres && !row.quantity_km &&
                          `${Number(row.quantity_original).toLocaleString()} ${row.unit_original}`}
                      </td>
                      <td style={{ padding: '10px 14px', fontFamily: 'IBM Plex Mono', fontSize: 12, color: 'var(--teal)' }}>
                        {row.co2e_tonnes ? Number(row.co2e_tonnes).toFixed(3) : '—'}
                      </td>
                      <td style={{ padding: '10px 14px', fontSize: 11, color: 'var(--text3)', fontFamily: 'IBM Plex Mono' }}>
                        {row.source_type}
                      </td>
                      <td style={{ padding: '10px 14px' }}><StatusBadge s={row.status} /></td>
                      <td style={{ padding: '10px 14px' }}>
                        <span style={{ color: 'var(--text3)', fontSize: 16 }}>›</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {rows.length === 0 && (
                <div style={{ padding: 40, textAlign: 'center', color: 'var(--text3)' }}>
                  No rows match the current filters.
                </div>
              )}
            </div>

            {/* Pagination */}
            {rowsMeta.count > 50 && (
              <div style={{ display: 'flex', gap: 8, justifyContent: 'center', marginTop: 16 }}>
                <Btn onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1} variant="ghost">← Prev</Btn>
                <span style={{ padding: '6px 12px', color: 'var(--text2)', fontSize: 13 }}>
                  Page {page} of {Math.ceil(rowsMeta.count / 50)}
                </span>
                <Btn onClick={() => setPage(p => p + 1)} disabled={page * 50 >= rowsMeta.count} variant="ghost">Next →</Btn>
              </div>
            )}
          </div>
        )}

        {/* ---- UPLOAD TAB ---- */}
        {tab === 'upload' && (
          <div style={{ maxWidth: 640 }}>
            <div style={{ fontSize: 18, fontWeight: 600, marginBottom: 8 }}>Ingest Data</div>
            <div style={{ fontSize: 13, color: 'var(--text2)', marginBottom: 24 }}>
              Upload a CSV from SAP (fuel/procurement), a utility portal, or a Navan/Concur travel report.
              Files are parsed immediately; rows appear in the Review Queue.
            </div>
            <UploadPanel onSuccess={() => { loadStats(); loadRuns(); }} />

            <div style={{
              marginTop: 24, padding: 20,
              background: 'var(--bg2)', border: '1px solid var(--border)', borderRadius: 8,
            }}>
              <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 12 }}>Expected formats</div>
              <div style={{ fontSize: 12, color: 'var(--text2)', lineHeight: 1.8 }}>
                <strong style={{ color: 'var(--text)' }}>SAP:</strong> MANDT, WERKS, LIFNR, NAME1, BUDAT (YYYYMMDD), MENGE, MEINS, MATNR, TXZ01<br />
                <strong style={{ color: 'var(--text)' }}>Utility:</strong> meter_id, site_name, country, period_start, period_end, consumption_kwh<br />
                <strong style={{ color: 'var(--text)' }}>Travel:</strong> trip_date, segment_type, origin, destination, class_of_service, distance_km
              </div>
            </div>
          </div>
        )}

        {/* ---- RUNS TAB ---- */}
        {tab === 'runs' && (
          <div>
            <div style={{ fontSize: 18, fontWeight: 600, marginBottom: 20 }}>Ingestion Runs</div>
            <div style={{
              background: 'var(--bg2)', border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden',
            }}>
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--border)' }}>
                    {['Source', 'File', 'Rows', 'Errors', 'Uploaded By', 'Date', 'Status'].map(h => (
                      <th key={h} style={{ padding: '10px 16px', textAlign: 'left', fontSize: 11, color: 'var(--text3)', letterSpacing: 1 }}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {runs.map(run => (
                    <tr key={run.id} style={{ borderBottom: '1px solid var(--border)' }}>
                      <td style={{ padding: '10px 16px', fontSize: 13 }}>{run.source_type_display}</td>
                      <td style={{ padding: '10px 16px', fontSize: 11, color: 'var(--text2)', fontFamily: 'IBM Plex Mono', maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {run.raw_file_name}
                      </td>
                      <td style={{ padding: '10px 16px', fontFamily: 'IBM Plex Mono', fontSize: 12, color: 'var(--green)' }}>{run.row_count}</td>
                      <td style={{ padding: '10px 16px', fontFamily: 'IBM Plex Mono', fontSize: 12, color: run.error_count > 0 ? 'var(--red)' : 'var(--text3)' }}>
                        {run.error_count}
                      </td>
                      <td style={{ padding: '10px 16px', fontSize: 12, color: 'var(--text2)' }}>{run.uploaded_by_name}</td>
                      <td style={{ padding: '10px 16px', fontSize: 11, color: 'var(--text3)', fontFamily: 'IBM Plex Mono' }}>
                        {run.created_at?.substring(0, 16)}
                      </td>
                      <td style={{ padding: '10px 16px' }}>
                        <Badge color={run.status === 'done' ? '#22c55e' : run.status === 'failed' ? '#ef4444' : '#f59e0b'}>
                          {run.status}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {selectedRow && (
        <RowModal
          row={selectedRow}
          onClose={() => setSelectedRow(null)}
          onUpdate={(updated) => {
            setRows(rs => rs.map(r => r.id === updated.id ? updated : r));
            setSelectedRow(null);
            loadStats();
          }}
        />
      )}
    </div>
  );
}
