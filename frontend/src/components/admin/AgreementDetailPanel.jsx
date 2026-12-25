import React from 'react';
import { FaDownload } from 'react-icons/fa';
import api from '../../api';
import AuthenticatedImage from './AuthenticatedImage';

const getImageUrl = (path) => {
    if (!path) return null;
    return path.startsWith('http') ? path : `${api.defaults.baseURL}${path}`;
};

const AgreementDetailPanel = ({ agreement, loading, error, onDownloadPdf, onBack }) => {
    if (loading) {
        return <div className="loading">Loading agreement details...</div>;
    }
    if (error) {
        return <div className="error-message">{error}</div>;
    }
    if (!agreement) {
        return <div className="not-found">Agreement not found.</div>;
    }

    return (
        <div className="agreement-detail-content">
            <div className="detail-grid">
                <div className="info-column">
                    <div className="agreement-form-section">
                        <h2>Personal Information</h2>
                        <div className="info-group">
                            <strong>Name</strong>
                            <span>{agreement.your_name || 'N/A'}</span>
                        </div>
                        <div className="info-group">
                            <strong>Father&apos;s Name</strong>
                            <span>{agreement.father_name || 'N/A'}</span>
                        </div>
                        <div className="info-group">
                            <strong>Grand Father&apos;s Name</strong>
                            <span>{agreement.grand_father_name || 'N/A'}</span>
                        </div>
                        <div className="info-group">
                            <strong>National ID (Fayda FAN/FCN)</strong>
                            <span>
                                {agreement.national_id
                                    ? `${agreement.national_id}${agreement.national_id_verified ? ' ✓ Verified' : ''}`
                                    : 'N/A'}
                            </span>
                        </div>
                        <div className="info-group">
                            <strong>Gender</strong>
                            <span>{agreement.gender_display || agreement.gender || 'N/A'}</span>
                        </div>
                        <div className="info-group">
                            <strong>Nationality</strong>
                            <span>{agreement.nationality || 'N/A'}</span>
                        </div>
                        <div className="info-group">
                            <strong>City/Town</strong>
                            <span>{agreement.city || 'N/A'}</span>
                        </div>
                        <div className="info-group">
                            <strong>Werda/kebel</strong>
                            <span>{agreement.address || 'N/A'}</span>
                        </div>
                    </div>
                    <div className="agreement-form-section">
                        <h2>Contact Information</h2>
                        <div className="info-group">
                            <strong>Phone Number</strong>
                            <span>{agreement.phone_number || 'N/A'}</span>
                        </div>
                        <div className="info-group">
                            <strong>Email account</strong>
                            <span>{agreement.email_account || 'N/A'}</span>
                        </div>
                    </div>
                    <div className="agreement-form-section">
                        <h2>Signed Paper</h2>
                        <div className="info-group">
                            <strong>Agreement paper</strong>
                            <span>{agreement.pdf_agreement_name || 'N/A'}</span>
                        </div>
                        <div className="info-group">
                            <strong>Status</strong>
                            <span className={`status-badge status-${agreement.status}`}>
                                {(agreement.status_display || agreement.status || 'N/A').toUpperCase()}
                            </span>
                        </div>
                        {agreement.verification_code && (
                            <>
                                <div className="info-group">
                                    <strong>Verification Code</strong>
                                    <span style={{ fontFamily: 'monospace', fontSize: '0.82rem', wordBreak: 'break-all' }}>
                                        {agreement.verification_code}
                                    </span>
                                </div>
                                <div className="info-group">
                                    <strong>SHA-256 Hash</strong>
                                    <span style={{ fontFamily: 'monospace', fontSize: '0.78rem', wordBreak: 'break-all' }}>
                                        {agreement.document_hash || '—'}
                                    </span>
                                </div>
                                <div className="info-group">
                                    <strong>Public Verify Page</strong>
                                    <a
                                        href={`/verify/${agreement.verification_code}`}
                                        target="_blank"
                                        rel="noreferrer"
                                    >
                                        Open Verification Certificate
                                    </a>
                                </div>
                            </>
                        )}
                    </div>
                </div>
                <div className="signature-column">
                    <div><strong>Signature</strong></div>
                    <div className="signature-box">
                        <AuthenticatedImage
                            src={getImageUrl(agreement.signature)}
                            alt="User Signature"
                            fallbackText="No signature available"
                            style={{ maxWidth: '100%', maxHeight: '200px' }}
                        />
                    </div>
                    <div><strong>Profile Photo</strong></div>
                    <div className="signature-box">
                        <AuthenticatedImage
                            src={getImageUrl(agreement.profile_photo)}
                            alt="User profile"
                            fallbackText="No profile photo available"
                            style={{ maxWidth: '100%', maxHeight: '200px' }}
                        />
                    </div>
                    <div><strong>ID Card Photo</strong></div>
                    <div className="signature-box">
                        <AuthenticatedImage
                            src={getImageUrl(agreement.photo_of_userID)}
                            alt="User ID card"
                            fallbackText="No ID photo uploaded"
                            style={{ maxWidth: '100%', maxHeight: '200px' }}
                        />
                    </div>
                </div>
            </div>
            <div className="detail-actions">
                <button
                    className="btn-primary"
                    onClick={() => onDownloadPdf(agreement.id, agreement.your_name)}
                >
                    <FaDownload /> Download Summary PDF
                </button>
                <button className="back-btn" onClick={onBack}>Back</button>
            </div>
        </div>
    );
};

export default AgreementDetailPanel;
