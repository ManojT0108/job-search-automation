import React from 'react'

export default function ResumeOutput({ originalResume, tailoredResume }) {
  const copyToClipboard = () => {
    navigator.clipboard.writeText(tailoredResume || '')
  }

  const downloadTxt = () => {
    const blob = new Blob([tailoredResume || ''], { type: 'text/plain' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'tailored_resume.txt'
    a.click()
    URL.revokeObjectURL(url)
  }

  const containerStyle = {
    flex: 1,
    minWidth: '300px',
    background: '#0f0f0f',
    borderRadius: '8px',
    border: '1px solid #333',
    display: 'flex',
    flexDirection: 'column'
  }

  const headerStyle = {
    padding: '14px 18px',
    borderBottom: '1px solid #333',
    fontSize: '14px',
    fontWeight: 600,
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center'
  }

  const textStyle = {
    padding: '18px',
    whiteSpace: 'pre-wrap',
    fontSize: '13px',
    lineHeight: '1.7',
    color: '#ccc',
    maxHeight: '500px',
    overflowY: 'auto',
    margin: 0,
    flex: 1
  }

  const btnStyle = {
    padding: '6px 14px',
    borderRadius: '6px',
    border: '1px solid #333',
    background: 'transparent',
    color: '#e0e0e0',
    fontSize: '12px',
    cursor: 'pointer',
    fontWeight: 500
  }

  return (
    <div style={{
      background: '#1a1a1a',
      borderRadius: '12px',
      padding: '32px',
      border: '1px solid #333'
    }}>
      <h2 style={{ margin: '0 0 20px', fontSize: '20px', fontWeight: 600 }}>Resume Comparison</h2>

      <div style={{ display: 'flex', gap: '20px', flexWrap: 'wrap' }}>
        {/* Original */}
        <div style={containerStyle}>
          <div style={headerStyle}>
            <span>Original Resume</span>
          </div>
          <pre style={textStyle}>{originalResume || 'No original resume provided.'}</pre>
        </div>

        {/* Tailored */}
        <div style={containerStyle}>
          <div style={headerStyle}>
            <span style={{ color: '#4ade80' }}>Tailored Resume</span>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button onClick={copyToClipboard} style={btnStyle}>Copy</button>
              <button onClick={downloadTxt} style={btnStyle}>Download .txt</button>
            </div>
          </div>
          <pre style={textStyle}>{tailoredResume || 'No tailored resume generated.'}</pre>
        </div>
      </div>
    </div>
  )
}
