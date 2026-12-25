import React, { useEffect, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import {
    FaBars,
    FaChartBar,
    FaFilePdf,
    FaHistory,
    FaSignOutAlt,
    FaTimes,
    FaUsers,
} from 'react-icons/fa';
import api, { downloadAuthedFile } from '../api';
import '../styles/AdminDashboard.css';
import '../styles/PdfAgreement.css';
import '../styles/AgreementDetail.css';
import { ACCESS_TOKEN, API_ENDPOINTS, IS_ADMIN } from '../constants';
import AgreementDetailPanel from '../components/admin/AgreementDetailPanel';
import AgreementsTab from '../components/admin/AgreementsTab';
import UsersTab from '../components/admin/UsersTab';
import TemplatesTab, { TemplateUploadForm } from '../components/admin/TemplatesTab';
import AuditLogTab from '../components/admin/AuditLogTab';

const PdfViewer = ({ pdfUrl, onClose }) => (
    <div className="pdf-viewer-overlay">
        <div className="pdf-viewer-modal-container">
            <button className="close-pdf-btn" onClick={onClose}>&times;</button>
            <iframe src={pdfUrl} width="100%" height="100%" title="PDF Viewer"></iframe>
        </div>
    </div>
);

const CustomConfirm = ({ message, onConfirm, onCancel }) => (
    <div className="custom-modal-backdrop">
        <div className="custom-modal">
            <div className="custom-modal-content">
                <p>{message}</p>
                <div className="custom-modal-actions">
                    <button onClick={onConfirm} className="confirm-btn">Confirm</button>
                    <button onClick={onCancel} className="cancel-btn">Cancel</button>
                </div>
            </div>
        </div>
    </div>
);

const extractPage = (data) => {
    if (Array.isArray(data)) {
        return { results: data, count: data.length, next: null, previous: null };
    }
    return {
        results: Array.isArray(data?.results) ? data.results : [],
        count: typeof data?.count === 'number' ? data.count : 0,
        next: data?.next || null,
        previous: data?.previous || null,
    };
};

const normalizeAgreements = (rows) =>
    rows.map((ag) => ({
        ...ag,
        submitted: ag.submited_date ? new Date(ag.submited_date) : null,
        status: (ag.status || 'pending').toLowerCase(),
    }));

const TAB_TITLES = {
    agreements: 'Agreement Management',
    users: 'User Management',
    'pdf-agreements': 'PDF Agreements',
    'pdf-upload': 'Upload PDF Agreement',
    audit: 'Audit Trail',
};

const AdminDashboard = () => {
    const navigate = useNavigate();
    const location = useLocation();
    const { id } = useParams();

    const [activeTab, setActiveTab] = useState('agreements');
    const [agreements, setAgreements] = useState([]);
    const [agreementMeta, setAgreementMeta] = useState({ count: 0, next: null, previous: null });
    const [filteredAgreements, setFilteredAgreements] = useState([]);
    const [users, setUsers] = useState([]);
    const [userMeta, setUserMeta] = useState({ count: 0, next: null, previous: null });
    const [filteredUsers, setFilteredUsers] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [agreementSearchTerm, setAgreementSearchTerm] = useState('');
    const [userSearchTerm, setUserSearchTerm] = useState('');
    const [sortOption, setSortOption] = useState('Newest');
    const [isSidebarOpen, setIsSidebarOpen] = useState(false);
    const [isConfirmModalOpen, setIsConfirmModalOpen] = useState(false);
    const [confirmAction, setConfirmAction] = useState(null);
    const [confirmMessage, setConfirmMessage] = useState('');

    // PDF templates state
    const [pdfAgreements, setPdfAgreements] = useState([]);
    const [pdfAgreementTitle, setPdfAgreementTitle] = useState('');
    const [pdfAgreementFile, setPdfAgreementFile] = useState(null);
    const [pdfEditingId, setPdfEditingId] = useState(null);
    const [pdfLoading, setPdfLoading] = useState(true);
    const [pdfError, setPdfError] = useState(null);
    const isAdmin = localStorage.getItem(IS_ADMIN) === 'true';

    // Detail view state
    const [agreement, setAgreement] = useState(null);
    const [loadingDetail, setLoadingDetail] = useState(false);
    const [errorDetail, setErrorDetail] = useState('');

    // Audit trail state
    const [auditLogs, setAuditLogs] = useState([]);
    const [auditMeta, setAuditMeta] = useState({ count: 0, next: null, previous: null });
    const [auditLoading, setAuditLoading] = useState(false);
    const [statusFilter, setStatusFilter] = useState('');

    // PDF viewer modal state
    const [isPdfViewerOpen, setIsPdfViewerOpen] = useState(false);
    const [currentPdfUrl, setCurrentPdfUrl] = useState('');

    const handleOpenConfirm = (message, action) => {
        setConfirmMessage(message);
        setConfirmAction(() => action);
        setIsConfirmModalOpen(true);
    };

    const handleConfirm = () => {
        if (confirmAction) confirmAction();
        setIsConfirmModalOpen(false);
        setConfirmAction(null);
    };

    const handleCancel = () => {
        setIsConfirmModalOpen(false);
        setConfirmAction(null);
    };

    const handleTabClick = (tab) => {
        setIsSidebarOpen(false);
        setActiveTab(tab);
        navigate(`/admin/dashboard?tab=${tab}`);
    };

    const handleLogout = () => {
        setIsSidebarOpen(false);
        navigate('/logout');
    };

    const loadAgreements = async (url = API_ENDPOINTS.AGREEMENT_LIST) => {
        const res = await api.get(url);
        const page = extractPage(res.data);
        const normalized = normalizeAgreements(page.results);
        setAgreements(normalized);
        setFilteredAgreements(normalized);
        setAgreementMeta({ count: page.count, next: page.next, previous: page.previous });
    };

    const loadUsers = async (url = API_ENDPOINTS.USER_LIST) => {
        const res = await api.get(url);
        const page = extractPage(res.data);
        setUsers(page.results);
        setFilteredUsers(page.results);
        setUserMeta({ count: page.count, next: page.next, previous: page.previous });
    };

    const fetchAuditLogs = async (url = API_ENDPOINTS.AUDIT_LOG) => {
        setAuditLoading(true);
        try {
            const res = await api.get(url);
            const page = extractPage(res.data);
            setAuditLogs(page.results);
            setAuditMeta({ count: page.count, next: page.next, previous: page.previous });
        } catch (err) {
            console.error('Failed to fetch audit logs:', err);
            setAuditLogs([]);
        } finally {
            setAuditLoading(false);
        }
    };

    const getPdfAgreements = async () => {
        try {
            const res = await api.get('/api/pdf_agreement/');
            const sorted = [...res.data].sort((a, b) => b.id - a.id);
            setPdfAgreements(sorted);
        } catch (err) {
            console.error('Failed to fetch PDF agreements:', err);
            setPdfError('Failed to load agreements.');
        } finally {
            setPdfLoading(false);
        }
    };

    const fetchAgreementDetail = async (agreementId) => {
        setLoadingDetail(true);
        setErrorDetail('');
        try {
            const res = await api.get(`/api/agreement/${agreementId}/`);
            setAgreement(res.data);
        } catch (err) {
            setErrorDetail(err.message || 'Failed to fetch agreement details.');
            console.error('Error fetching agreement details:', err);
        } finally {
            setLoadingDetail(false);
        }
    };

    const handleStatusChange = async (agreementId, newStatus) => {
        try {
            setError('');
            await api.patch(`api/agreement/${agreementId}/`, { status: newStatus });
            const update = (list) =>
                list.map((item) => (item.id === agreementId ? { ...item, status: newStatus } : item));
            setAgreements(update);
            setFilteredAgreements(update);
        } catch (err) {
            const detail = err.response?.data?.detail ? ` - ${err.response.data.detail}` : '';
            setError(
                err.response
                    ? `Failed to update status: ${err.response.status} ${err.response.statusText}${detail}`
                    : 'Failed to update status. Please try again.'
            );
            if (err.response?.status === 401) navigate('/login');
        }
    };

    const handleDeleteAgreement = (agreementId) => {
        handleOpenConfirm('Are you sure you want to delete this agreement?', async () => {
            try {
                setError('');
                await api.delete(`api/agreement/${agreementId}/`);
                setAgreements((prev) => prev.filter((item) => item.id !== agreementId));
                setFilteredAgreements((prev) => prev.filter((item) => item.id !== agreementId));
                setAgreementMeta((prev) => ({ ...prev, count: Math.max(0, prev.count - 1) }));
            } catch (err) {
                const detail = err.response?.data?.detail ? ` - ${err.response.data.detail}` : '';
                setError(
                    err.response
                        ? `Failed to delete agreement: ${err.response.status} ${err.response.statusText}${detail}`
                        : 'Failed to delete agreement. Please try again.'
                );
                if (err.response?.status === 401) navigate('/login');
            }
        });
    };

    const handleDeleteUser = (userId) => {
        handleOpenConfirm('Are you sure you want to delete this user?', async () => {
            try {
                setError('');
                await api.delete(`api/users/${userId}/`);
                setUsers((prev) => prev.filter((user) => user.id !== userId));
                setFilteredUsers((prev) => prev.filter((user) => user.id !== userId));
                setUserMeta((prev) => ({ ...prev, count: Math.max(0, prev.count - 1) }));
            } catch (err) {
                const detail = err.response?.data?.detail ? ` - ${err.response.data.detail}` : '';
                setError(
                    err.response
                        ? `Failed to delete user: ${err.response.status} ${err.response.statusText}${detail}`
                        : 'Failed to delete user. Please try again.'
                );
                if (err.response?.status === 401) navigate('/login');
            }
        });
    };

    const handlePdfUpload = async (e) => {
        e.preventDefault();
        const formData = new FormData();
        formData.append('type_of_agreement', pdfAgreementTitle);
        if (pdfAgreementFile) formData.append('pdf_file', pdfAgreementFile);

        try {
            if (pdfEditingId) {
                await api.patch(`/api/pdf_agreement/${pdfEditingId}/`, formData, {
                    headers: { 'Content-Type': 'multipart/form-data' },
                });
            } else {
                await api.post('/api/pdf_agreement/create/', formData, {
                    headers: { 'Content-Type': 'multipart/form-data' },
                });
            }
            setPdfAgreementTitle('');
            setPdfAgreementFile(null);
            setPdfEditingId(null);
            setActiveTab('pdf-agreements');
            getPdfAgreements();
        } catch (err) {
            console.error('Failed to upload/edit PDF agreement:', err);
            alert('Failed to save agreement. Please check your inputs and try again.');
        }
    };

    const handlePdfEdit = (templateId) => {
        const target = pdfAgreements.find((item) => item.id === templateId);
        if (target) {
            setPdfAgreementTitle(target.type_of_agreement);
            setPdfEditingId(templateId);
            setActiveTab('pdf-upload');
        }
    };

    const handlePdfDelete = async (templateId) => {
        if (!window.confirm('Are you sure you want to delete this agreement?')) return;
        try {
            await api.delete(`/api/pdf_agreement/${templateId}/`);
            getPdfAgreements();
        } catch (err) {
            console.error('Failed to delete PDF agreement:', err);
            alert('Failed to delete agreement.');
        }
    };

    const handleViewPdf = (pdfUrl) => {
        setCurrentPdfUrl(pdfUrl);
        setIsPdfViewerOpen(true);
    };

    const handleDownloadPdf = async (agreementId, name) => {
        try {
            const filename = `agreement_${agreementId}_${(name || 'summary').replace(/\s+/g, '_')}.pdf`;
            await downloadAuthedFile(`/api/agreement/${agreementId}/pdf/`, filename);
        } catch (err) {
            console.error('PDF download failed:', err);
            setError('Failed to download the agreement PDF. Please try again.');
        }
    };

    useEffect(() => {
        const init = async () => {
            if (!localStorage.getItem(ACCESS_TOKEN) || localStorage.getItem(IS_ADMIN) !== 'true') {
                navigate('/login');
                return;
            }
            try {
                await Promise.all([loadAgreements(), loadUsers()]);
            } catch (err) {
                const detail = err.response?.data?.detail ? ` - ${err.response.data.detail}` : '';
                setError(
                    err.response
                        ? `Failed to load data: ${err.response.status} ${err.response.statusText}${detail}`
                        : 'Failed to load dashboard data. Please ensure the backend is running and you are authenticated.'
                );
                if (err.response?.status === 401) navigate('/login');
            } finally {
                setLoading(false);
            }
            getPdfAgreements();
        };
        init();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [navigate]);

    useEffect(() => {
        const params = new URLSearchParams(location.search);
        const tabParam = params.get('tab');
        if (tabParam && ['agreements', 'users', 'pdf-agreements', 'pdf-upload', 'audit'].includes(tabParam)) {
            setActiveTab(tabParam);
        } else if (location.pathname === '/admin/pdf-agreements') {
            setActiveTab('pdf-agreements');
        }
    }, [location.search, location.pathname]);

    useEffect(() => {
        const needle = agreementSearchTerm.toLowerCase();
        const filtered = agreements.filter(
            (item) =>
                (item.phone_number || '').toLowerCase().includes(needle) ||
                (item.email_account || '').toLowerCase().includes(needle) ||
                (item.your_name || '').toLowerCase().includes(needle) ||
                (item.father_name || '').toLowerCase().includes(needle)
        );
        const sorted = [...filtered].sort((a, b) => {
            const timeA = a.submitted ? a.submitted.getTime() : 0;
            const timeB = b.submitted ? b.submitted.getTime() : 0;
            return sortOption === 'Newest' ? timeB - timeA : timeA - timeB;
        });
        setFilteredAgreements(statusFilter ? sorted.filter((item) => item.status === statusFilter) : sorted);
    }, [agreements, agreementSearchTerm, sortOption, statusFilter]);

    useEffect(() => {
        const needle = userSearchTerm.toLowerCase();
        setFilteredUsers(
            users.filter(
                (user) =>
                    (user.phone_number || '').toLowerCase().includes(needle) ||
                    (user.email || '').toLowerCase().includes(needle) ||
                    (user.username || '').toLowerCase().includes(needle)
            )
        );
    }, [users, userSearchTerm]);

    useEffect(() => {
        if (id) fetchAgreementDetail(id);
    }, [id]);

    useEffect(() => {
        if (activeTab === 'audit') fetchAuditLogs();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [activeTab]);

    if (loading) {
        return <div className="admin-loading">Loading dashboard...</div>;
    }

    const navLinks = (
        <>
            <div className={`nav-item ${activeTab === 'agreements' ? 'active' : ''}`} onClick={() => handleTabClick('agreements')}>
                <FaChartBar className="nav-icon" /> Agreements
            </div>
            <div className={`nav-item ${activeTab === 'users' ? 'active' : ''}`} onClick={() => handleTabClick('users')}>
                <FaUsers className="nav-icon" /> Users
            </div>
            <div className={`nav-item ${activeTab === 'pdf-agreements' || activeTab === 'pdf-upload' ? 'active' : ''}`} onClick={() => handleTabClick('pdf-agreements')}>
                <FaFilePdf className="nav-icon" /> PDF Agreements
            </div>
            <div className={`nav-item ${activeTab === 'audit' ? 'active' : ''}`} onClick={() => handleTabClick('audit')}>
                <FaHistory className="nav-icon" /> Audit Trail
            </div>
            <div className="nav-item" onClick={handleLogout}>
                <FaSignOutAlt className="nav-icon" /> Log Out
            </div>
        </>
    );

    return (
        <div className="admin-dashboard-layout">
            {isConfirmModalOpen && <CustomConfirm message={confirmMessage} onConfirm={handleConfirm} onCancel={handleCancel} />}
            {isSidebarOpen && <div className="backdrop" onClick={() => setIsSidebarOpen(false)}></div>}

            <button className="hamburger-menu-btn" onClick={() => setIsSidebarOpen(true)}>
                <FaBars />
            </button>

            <nav className="admin-main-nav">
                <div className="admin-nav-header">
                    <div className="logo-main">Ashewa</div>
                    <div className="logo-sub">Cloud Business Trading S.C.</div>
                </div>
                <div className="admin-nav-links">{navLinks}</div>
            </nav>

            <aside className={`mobile-sidebar ${isSidebarOpen ? 'open' : ''}`}>
                <div className="sidebar-logo">
                    <div className="logo-main">Ashewa</div>
                    <div className="logo-sub">Cloud Enterprise and Technology</div>
                </div>
                <div className="mobile-sidebar-header">
                    <button className="close-menu-btn" onClick={() => setIsSidebarOpen(false)}>
                        <FaTimes />
                    </button>
                </div>
                <div className="sidebar-section">
                    <div className="sidebar-section-title">MENU</div>
                    <nav className="mobile-sidebar-nav">{navLinks}</nav>
                </div>
            </aside>

            <main className="main-content">
                <header className="admin-header">
                    <h1>{TAB_TITLES[activeTab] || 'Agreement Management'}</h1>
                </header>
                {error && (
                    <div className="error-message">
                        {error.split('\n').map((line, i) => <div key={i}>{line}</div>)}
                    </div>
                )}
                <div className="admin-content-card">
                    {id ? (
                        <AgreementDetailPanel
                            agreement={agreement}
                            loading={loadingDetail}
                            error={errorDetail}
                            onDownloadPdf={handleDownloadPdf}
                            onBack={() => navigate(-1)}
                        />
                    ) : (
                        <>
                            {activeTab === 'agreements' && (
                                <AgreementsTab
                                    agreements={agreements}
                                    filteredAgreements={filteredAgreements}
                                    agreementSearchTerm={agreementSearchTerm}
                                    setAgreementSearchTerm={setAgreementSearchTerm}
                                    statusFilter={statusFilter}
                                    setStatusFilter={setStatusFilter}
                                    sortOption={sortOption}
                                    onSortChange={(e) => setSortOption(e.target.value)}
                                    onStatusChange={handleStatusChange}
                                    onView={(agreementId) => navigate(`/agreements/${agreementId}`)}
                                    onDownloadPdf={handleDownloadPdf}
                                    onDelete={handleDeleteAgreement}
                                    onSelectStat={(key) => {
                                        setStatusFilter(key);
                                        handleTabClick('agreements');
                                    }}
                                    pagination={{ ...agreementMeta, onPage: (url) => loadAgreements(url) }}
                                />
                            )}
                            {activeTab === 'users' && (
                                <UsersTab
                                    filteredUsers={filteredUsers}
                                    userSearchTerm={userSearchTerm}
                                    setUserSearchTerm={setUserSearchTerm}
                                    onDeleteUser={handleDeleteUser}
                                    pagination={{ ...userMeta, onPage: (url) => loadUsers(url) }}
                                />
                            )}
                            {activeTab === 'pdf-agreements' && (
                                <TemplatesTab
                                    isAdmin={isAdmin}
                                    pdfLoading={pdfLoading}
                                    pdfError={pdfError}
                                    pdfAgreements={pdfAgreements}
                                    onViewPdf={handleViewPdf}
                                    onAddNew={() => {
                                        setActiveTab('pdf-upload');
                                        setPdfAgreementTitle('');
                                        setPdfAgreementFile(null);
                                        setPdfEditingId(null);
                                    }}
                                    onEdit={handlePdfEdit}
                                    onDelete={handlePdfDelete}
                                />
                            )}
                            {activeTab === 'pdf-upload' && (
                                <TemplateUploadForm
                                    editingId={pdfEditingId}
                                    title={pdfAgreementTitle}
                                    onTitleChange={(e) => setPdfAgreementTitle(e.target.value)}
                                    onFileChange={(e) => setPdfAgreementFile(e.target.files[0])}
                                    onSubmit={handlePdfUpload}
                                    onCancel={() => {
                                        setActiveTab('pdf-agreements');
                                        setPdfAgreementTitle('');
                                        setPdfAgreementFile(null);
                                        setPdfEditingId(null);
                                    }}
                                />
                            )}
                            {activeTab === 'audit' && (
                                <AuditLogTab
                                    auditLoading={auditLoading}
                                    auditLogs={auditLogs}
                                    onRefresh={() => fetchAuditLogs()}
                                    pagination={{ ...auditMeta, onPage: (url) => fetchAuditLogs(url) }}
                                />
                            )}
                        </>
                    )}
                </div>
            </main>

            {isPdfViewerOpen && (
                <PdfViewer pdfUrl={currentPdfUrl} onClose={() => setIsPdfViewerOpen(false)} />
            )}
        </div>
    );
};

export default AdminDashboard;