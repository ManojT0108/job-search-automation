import React, { useState, useEffect, useMemo } from 'react'
import { getJobs, updateStatus } from '../api'

const STATUS_OPTIONS = ['Applied', 'Phone Screen', 'Technical', 'Final Round', 'Offer', 'Rejected', 'Ghosted']

const STATUS_COLORS = {
  'Applied': '#888',
  'Phone Screen': '#eab308',
  'Technical': '#3b82f6',
  'Final Round': '#a855f7',
  'Offer': '#4ade80',
  'Rejected': '#ef4444',
  'Ghosted': '#666'
}

export default function JobTracker() {
  const [jobs, setJobs] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [filterStatus, setFilterStatus] = useState('')
  const [sortField, setSortField] = useState(null)
  const [sortDir, setSortDir] = useState('asc')

  useEffect(() => {
    fetchJobs()
  }, [])

  const fetchJobs = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await getJobs()
      setJobs(Array.isArray(data) ? data : data.jobs || [])
    } catch (err) {
      setError(err.message || 'Failed to fetch jobs')
    } finally {
      setLoading(false)
    }
  }

  const handleStatusChange = async (rowId, newStatus) => {
    try {
      await updateStatus(rowId, newStatus)
      setJobs((prev) =>
        prev.map((j) => (j.row_id === rowId ? { ...j, status: newStatus } : j))
      )
    } catch (err) {
      console.error('Failed to update status:', err)
    }
  }

  const handleSort = (field) => {
    if (sortField === field) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortField(field)
      setSortDir('asc')
    }
  }

  const sortIndicator = (field) => {
    if (sortField !== field) return ''
    return sortDir === 'asc' ? ' \u25B2' : ' \u25BC'
  }

  const filteredAndSorted = useMemo(() => {
    let result = [...jobs]
    if (filterStatus) {
      result = result.filter((j) => j.status === filterStatus)
    }
    if (sortField) {
      result.sort((a, b) => {
        let aVal = a[sortField]
        let bVal = b[sortField]
        if (sortField === 'score' || sortField === 'match_score') {
          aVal = Number(aVal) || 0
          bVal = Number(bVal) || 0
        } else {
          aVal = String(aVal || '').toLowerCase()
          bVal = String(bVal || '').toLowerCase()
        }
        if (aVal < bVal) return sortDir === 'asc' ? -1 : 1
        if (aVal > bVal) return sortDir === 'asc' ? 1 : -1
        return 0
      })
    }
    return result
  }, [jobs, filterStatus, sortField, sortDir])

  const thStyle = {
    padding: '12px 16px',
    textAlign: 'left',
    fontSize: '12px',
    fontWeight: 600,
    color: '#888',
    textTransform: 'uppercase',
    letterSpacing: '0.05em',
    borderBottom: '1px solid #333',
    cursor: 'pointer',
    userSelect: 'none',
    whiteSpace: 'nowrap'
  }

  const tdStyle = {
    padding: '12px 16px',
    fontSize: '14px',
    borderBottom: '1px solid #222'
  }

  if (loading) {
    return (
      <div style={{
        background: '#1a1a1a',
        borderRadius: '12px',
        padding: '60px 32px',
        border: '1px solid #333',
        textAlign: 'center',
        color: '#888'
      }}>
        Loading jobs...
      </div>
    )
  }

  if (error) {
    return (
      <div style={{
        background: '#1a1a1a',
        borderRadius: '12px',
        padding: '32px',
        border: '1px solid #333',
        color: '#ef4444',
        textAlign: 'center'
      }}>
        {error}
      </div>
    )
  }

  return (
    <div style={{
      background: '#1a1a1a',
      borderRadius: '12px',
      padding: '32px',
      border: '1px solid #333'
    }}>
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginBottom: '24px'
      }}>
        <h2 style={{ margin: 0, fontSize: '20px', fontWeight: 600 }}>Job Tracker</h2>
        <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
          <label style={{ fontSize: '13px', color: '#888' }}>Filter:</label>
          <select
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            style={{
              padding: '8px 14px',
              borderRadius: '6px',
              border: '1px solid #333',
              background: '#0f0f0f',
              color: '#e0e0e0',
              fontSize: '13px',
              outline: 'none'
            }}
          >
            <option value="">All Statuses</option>
            {STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>
      </div>

      {filteredAndSorted.length === 0 ? (
        <div style={{ textAlign: 'center', padding: '48px 0', color: '#555', fontSize: '15px' }}>
          {filterStatus ? `No jobs with status "${filterStatus}"` : 'No jobs tracked yet. Submit a job posting to get started.'}
        </div>
      ) : (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse' }}>
            <thead>
              <tr>
                <th style={thStyle} onClick={() => handleSort('row_id')}>#{sortIndicator('row_id')}</th>
                <th style={thStyle} onClick={() => handleSort('company')}>Company{sortIndicator('company')}</th>
                <th style={thStyle} onClick={() => handleSort('role')}>Role{sortIndicator('role')}</th>
                <th style={thStyle} onClick={() => handleSort('match_score')}>Score{sortIndicator('match_score')}</th>
                <th style={thStyle}>Status</th>
                <th style={thStyle} onClick={() => handleSort('date_applied')}>Date Applied{sortIndicator('date_applied')}</th>
              </tr>
            </thead>
            <tbody>
              {filteredAndSorted.map((job, idx) => (
                <tr key={job.row_id || idx} style={{ transition: 'background 0.15s' }}
                    onMouseEnter={(e) => e.currentTarget.style.background = '#222'}
                    onMouseLeave={(e) => e.currentTarget.style.background = 'transparent'}
                >
                  <td style={{ ...tdStyle, color: '#555' }}>{job.row_id || idx + 1}</td>
                  <td style={{ ...tdStyle, fontWeight: 600 }}>{job.company || '-'}</td>
                  <td style={tdStyle}>{job.role || '-'}</td>
                  <td style={tdStyle}>
                    <span style={{
                      color: (job.match_score || job.score || 0) >= 75 ? '#4ade80'
                           : (job.match_score || job.score || 0) >= 60 ? '#eab308'
                           : '#ef4444',
                      fontWeight: 700
                    }}>
                      {job.match_score || job.score || '-'}
                    </span>
                  </td>
                  <td style={tdStyle}>
                    <select
                      value={job.status || 'Applied'}
                      onChange={(e) => handleStatusChange(job.row_id, e.target.value)}
                      style={{
                        padding: '6px 12px',
                        borderRadius: '6px',
                        border: '1px solid #333',
                        background: '#0f0f0f',
                        color: STATUS_COLORS[job.status] || '#888',
                        fontSize: '13px',
                        fontWeight: 600,
                        outline: 'none',
                        cursor: 'pointer'
                      }}
                    >
                      {STATUS_OPTIONS.map((s) => (
                        <option key={s} value={s} style={{ color: STATUS_COLORS[s] }}>{s}</option>
                      ))}
                    </select>
                  </td>
                  <td style={{ ...tdStyle, color: '#888' }}>{job.date_applied || '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
