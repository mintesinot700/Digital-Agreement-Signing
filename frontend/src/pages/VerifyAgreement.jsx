import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  FaCheckCircle,
  FaCopy,
  FaExclamationTriangle,
  FaFileSignature,
  FaHistory,
  FaShieldAlt,
} from 'react-icons/fa';
import api from '../api';
import { API_ENDPOINTS } from '../constants';
import '../styles/VerifyAgreement.css';

function VerifyAgreement() {
  const { code } = useParams();
  const [loading, setLoading] = useState(true);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let active = true;
    const verify = async () => {
      setLoading(true);
      setError('');
      try {
        const res = await api.get(`${API_ENDPOINTS.VERIFY}${code}/`);
        if (active) setResult(res.data);
      } catch (err) {
        if (!active) return;
        if (err.response?.status === 404) {
          setError('No signed agreement matches this verification code.');
        } else {
          setError('Could not verify this document right now. Please try again.');
        }
      } finally {
        if (active) setLoading(false);
      }
    };
    verify();
    return () => {
      active = false;
    };
  }, [code]);

  const handleCopyHash = async () => {
    if (!result?.document_hash) return;
    try {
      await navigator.clipboard.writeText(result.document_hash);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  const statusClass = (status) =>
    status === 'approved'
      ? 'verify-status approved'
      : status === 'rejected'
      ? 'verify-status rejected'
      : 'verify-status pending';

  return (
    <div className="verify-page">
      <header className="verify-topbar">
        <Link to="/login" className="verify-brand">
          <FaFileSignature />
          <span>SignFlow</span>
        </Link>
        <span className="verify-topbar-tag">
          <FaShieldAlt /> Document Verification
        </span>
      </header>

      <main className="verify-container">
        {loading && (
          <div className="verify-card verify-state">
            <p>Checking document integrity…</p>
          </div>
        )}

        {!loading && error && (
          <div className="verify-card verify-state verify-error">
            <FaExclamationTriangle className="verify-big-icon error" />
            <h1>Verification Failed</h1>
            <p>{error}</p>
            <code className="verify-code-pill">{code}</code>
            <div className="verify-actions">
              <Link to="/login" className="verify-link-btn">Go to SignFlow</Link>
            </div>
          </div>
        )}

        {!loading && result?.valid && (
          <div className="verify-card">
            <div className="verify-banner">
              <FaCheckCircle className="verify-big-icon ok" />
              <div>
                <h1>Verified Agreement Record</h1>
                <p>
                  This verification code matches an authentic record stored in SignFlow.
                  Private identity documents are never exposed on this page.
                </p>
              </div>
            </div>

            <div className="verify-grid">
              <div className="verify-field">
                <label>Agreement Type</label>
                <span>{result.agreement_type}</span>
              </div>
              <div className="verify-field">
                <label>Signer Name</label>
                <span>{result.signer_name}</span>
              </div>
              {(result.national_id_masked || result.national_id_verified) && (
                <div className="verify-field">
                  <label>National ID (Fayda)</label>
                  <span>
                    {result.national_id_method === 'fayda_oidc'
                      ? 'VeriFayda 2.0 (OIDC) ✓ Verified'
                      : `${result.national_id_masked}${result.national_id_verified ? ' ✓ Verified' : ''}`}
                  </span>
                </div>
              )}
              <div className="verify-field">
                <label>Current Status</label>
                <span>
                  <span className={statusClass(result.status)}>
                    {(result.status_display || result.status).toUpperCase()}
                  </span>
                </span>
              </div>
              <div className="verify-field">
                <label>Submitted On</label>
                <span>
                  {result.submitted_at
                    ? new Date(result.submitted_at).toLocaleString()
                    : '—'}
                </span>
              </div>
            </div>

            <div className="verify-hash-box">
              <div className="verify-hash-header">
                <label>Verification Code</label>
              </div>
              <code>{result.verification_code}</code>
            </div>

            <div className="verify-hash-box">
              <div className="verify-hash-header">
                <label>Document SHA-256 Hash</label>
                <button
                  type="button"
                  className="verify-copy-btn"
                  onClick={handleCopyHash}
                >
                  <FaCopy /> {copied ? 'Copied' : 'Copy'}
                </button>
              </div>
              <code className="verify-hash-value">{result.document_hash || '—'}</code>
            </div>

            <section className="verify-events">
              <h2>
                <FaHistory /> Audit Timeline
              </h2>
              {Array.isArray(result.events) && result.events.length > 0 ? (
                <ul className="verify-timeline">
                  {result.events.map((ev, idx) => (
                    <li key={`${ev.action}-${idx}`}>
                      <strong>{ev.action_display || ev.action}</strong>
                      <span>
                        {ev.timestamp ? new Date(ev.timestamp).toLocaleString() : '—'}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="verify-empty">No events recorded yet.</p>
              )}
            </section>
          </div>
        )}
      </main>
    </div>
  );
}

export default VerifyAgreement;
