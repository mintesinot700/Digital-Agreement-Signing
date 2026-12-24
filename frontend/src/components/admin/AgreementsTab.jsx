import React from 'react';
import {
    FaChartBar,
    FaCheckCircle,
    FaDownload,
    FaHistory,
    FaSearch,
    FaTimesCircle,
} from 'react-icons/fa';
import PaginationControls from './PaginationControls';

const AgreementsTab = ({
    agreements,
    filteredAgreements,
    agreementSearchTerm,
    setAgreementSearchTerm,
    statusFilter,
    setStatusFilter,
    sortOption,
    onSortChange,
    onStatusChange,
    onView,
    onDownloadPdf,
    onDelete,
    onSelectStat,
    pagination,
}) => {
    const countByStatus = (status) => agreements.filter((ag) => ag.status === status).length;
    const stats = [
        { key: '', label: 'Total Agreements', value: pagination?.count ?? agreements.length, icon: FaChartBar, tone: 'primary' },
        { key: 'pending', label: 'Pending Review', value: countByStatus('pending'), icon: FaHistory, tone: 'warn' },
        { key: 'approved', label: 'Approved', value: countByStatus('approved'), icon: FaCheckCircle, tone: 'success' },
        { key: 'rejected', label: 'Rejected', value: countByStatus('rejected'), icon: FaTimesCircle, tone: 'danger' },
    ];

    return (
        <>
            <div className="stat-cards">
                {stats.map((stat) => (
                    <button
                        key={stat.label}
                        type="button"
                        className={`stat-card tone-${stat.tone} ${statusFilter === stat.key ? 'selected' : ''}`}
                        onClick={() => onSelectStat(stat.key)}
                        title={stat.key ? `Filter by ${stat.key}` : 'Show all'}
                    >
                        <span className="stat-icon"><stat.icon /></span>
                        <span className="stat-meta">
                            <span className="stat-value">{stat.value}</span>
                            <span className="stat-label">{stat.label}</span>
                        </span>
                    </button>
                ))}
            </div>

            <div className="agreements-table">
                <div className="agreements-header">
                    <div className="agreements-header-title">
                        <div className="agreements-subheader-info">
                            <h3>All Agreements</h3>
                        </div>
                    </div>
                    <div className="table-controls">
                        <div className="search-container">
                            <FaSearch className="search-icon" />
                            <input
                                type="text"
                                placeholder="Search by phone, email, name, or father's name"
                                value={agreementSearchTerm}
                                onChange={(e) => setAgreementSearchTerm(e.target.value)}
                                className="search-input"
                            />
                        </div>
                        <div className="sort-by-dropdown">
                            <span>Status:</span>
                            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                                <option value="">All</option>
                                <option value="pending">Pending</option>
                                <option value="approved">Approved</option>
                                <option value="rejected">Rejected</option>
                            </select>
                            <span>Sort by:</span>
                            <select value={sortOption} onChange={onSortChange}>
                                <option value="Newest">Newest</option>
                                <option value="Oldest">Oldest</option>
                            </select>
                        </div>
                    </div>
                </div>

                {filteredAgreements.length === 0 ? (
                    <p>No agreements found.</p>
                ) : (
                    <table>
                        <thead>
                            <tr>
                                <th>Name</th>
                                <th>Phone Number</th>
                                <th>Email</th>
                                <th>Gender</th>
                                <th>Status</th>
                                <th>Action</th>
                            </tr>
                        </thead>
                        <tbody>
                            {filteredAgreements.map((agreement) => (
                                <tr key={agreement.id}>
                                    <td className="text-truncate" data-label="Name">
                                        {`${agreement.your_name || 'N/A'} ${agreement.father_name || ''}`.trim()}
                                    </td>
                                    <td className="text-truncate" data-label="Phone_number">
                                        {agreement.phone_number || 'N/A'}
                                    </td>
                                    <td className="text-truncate" data-label="Email">
                                        {agreement.email_account || 'N/A'}
                                    </td>
                                    <td className="text-truncate" data-label="Gender">
                                        {agreement.gender || 'N/A'}
                                    </td>
                                    <td className="text-truncate" data-label="Status">
                                        <select
                                            className={`status-dropdown status-${agreement.status.toLowerCase()}`}
                                            value={agreement.status.toLowerCase()}
                                            onChange={(e) => onStatusChange(agreement.id, e.target.value)}
                                        >
                                            <option value="approved">Approved</option>
                                            <option value="rejected">Rejected</option>
                                            <option value="pending">Pending</option>
                                        </select>
                                    </td>
                                    <td data-label="Action">
                                        <button onClick={() => onView(agreement.id)} className="view-btn">
                                            View
                                        </button>
                                        <button
                                            onClick={() => onDownloadPdf(agreement.id, agreement.your_name)}
                                            className="view-btn"
                                            title="Download summary PDF"
                                        >
                                            <FaDownload />
                                        </button>
                                        <button onClick={() => onDelete(agreement.id)} className="delete-btn">
                                            Delete
                                        </button>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                )}
            </div>

            <PaginationControls
                label="agreement"
                count={pagination?.count ?? filteredAgreements.length}
                hasPrevious={Boolean(pagination?.previous)}
                hasNext={Boolean(pagination?.next)}
                onPrevious={() => pagination?.onPage?.(pagination.previous)}
                onNext={() => pagination?.onPage?.(pagination.next)}
            />
        </>
    );
};

export default AgreementsTab;
