import React, { useState, useEffect, useRef } from 'react'
import { processJob } from '../api'

const STEPS = [
  'Scraping JD...',
  'Analyzing...',
  'Scoring...',
  'Tailoring...',
  'Logging...'
]

export default function JobForm({ onResult }) {
  const [url, setUrl] = useState('')
  const [loading, setLoading] = useState(false)
  const [currentStep, setCurrentStep] = useState(0)
  const [error, setError] = useState(null)
  const stepInterval = useRef(null)

  useEffect(() => {
    if (loading) {
      setCurrentStep(0)
      stepInterval.current = setInterval(() => {
        setCurrentStep((prev) => {
          if (prev < STEPS.length - 1) return prev + 1
          return prev
        })
      }, 3000)
    } else {
      if (stepInterval.current) {
        clearInterval(stepInterval.current)
        stepInterval.current = null
      }
    }
    return () => {
      if (stepInterval.current) clearInterval(stepInterval.current)
    }
  }, [loading])

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!url.trim()) return
    setError(null)
    setLoading(true)
    try {
      const data = await processJob(url.trim())
      onResult(data)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Something went wrong')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={{
      background: '#1a1a1a',
      borderRadius: '12px',
      padding: '32px',
      border: '1px solid #333'
    }}>
      <h2 style={{ margin: '0 0 20px', fontSize: '20px', fontWeight: 600 }}>Submit Job Posting</h2>
      <form onSubmit={handleSubmit} style={{ display: 'flex', gap: '12px' }}>
        <input
          type="url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="Paste job posting URL..."
          required
          disabled={loading}
          style={{
            flex: 1,
            padding: '14px 18px',
            borderRadius: '8px',
            border: '1px solid #333',
            background: '#0f0f0f',
            color: '#e0e0e0',
            fontSize: '15px',
            outline: 'none'
          }}
        />
        <button
          type="submit"
          disabled={loading || !url.trim()}
          style={{
            padding: '14px 32px',
            borderRadius: '8px',
            border: 'none',
            background: loading ? '#333' : '#4ade80',
            color: loading ? '#888' : '#0f0f0f',
            fontSize: '15px',
            fontWeight: 700,
            cursor: loading ? 'not-allowed' : 'pointer',
            transition: 'all 0.2s',
            whiteSpace: 'nowrap'
          }}
        >
          {loading ? 'Processing...' : 'Analyze Job'}
        </button>
      </form>

      {loading && (
        <div style={{ marginTop: '24px' }}>
          {STEPS.map((step, i) => (
            <div
              key={step}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '10px',
                padding: '8px 0',
                color: i < currentStep ? '#4ade80' : i === currentStep ? '#e0e0e0' : '#555',
                fontSize: '14px',
                transition: 'color 0.3s'
              }}
            >
              <span style={{
                width: '20px',
                height: '20px',
                borderRadius: '50%',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                fontSize: '12px',
                background: i < currentStep ? '#4ade80' : i === currentStep ? '#333' : 'transparent',
                color: i < currentStep ? '#0f0f0f' : '#e0e0e0',
                border: i <= currentStep ? 'none' : '1px solid #555'
              }}>
                {i < currentStep ? '\u2713' : i + 1}
              </span>
              {step}
              {i === currentStep && (
                <span style={{ marginLeft: '4px', animation: 'none' }}>...</span>
              )}
            </div>
          ))}
        </div>
      )}

      {error && (
        <div style={{
          marginTop: '16px',
          padding: '14px 18px',
          borderRadius: '8px',
          background: 'rgba(239, 68, 68, 0.1)',
          border: '1px solid #ef4444',
          color: '#ef4444',
          fontSize: '14px'
        }}>
          {error}
        </div>
      )}
    </div>
  )
}
