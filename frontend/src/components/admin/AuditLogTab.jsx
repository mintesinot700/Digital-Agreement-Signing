import React from 'react';
import { FaHistory } from 'react-icons/fa';
import PaginationControls from './PaginationControls';

const AuditLogTab = ({ auditLoading, auditLogs, onRefresh, pagination }) => (
    <>
        <div className="audit-trail-table">
            <div className="agreements-header">
                <h2>Audit Trail</h2>
                <div className="table-controls">
                    <button className="btn-secondary" onClick={onRefresh}>
                        <FaHistory /> Refresh
                    </button>
                </div>
            </div>
            {auditLoading ? (
                <p>Loading audit trail...</p>
            ) : auditLogs.length === 0 ? (
                <p>No audit entries yet. Actions on agreements will appear here.</p>
            ) : (
                <table>
                    <thead>
                        <tr>
                            <th>Time</th>
                            <th>Action</th>
                            <th>Agreement</th>
                            <th>Actor</th>
                            <th>Details</th>
                        </tr>
                    </thead>
                    <tbody>
                        {auditLogs.map((entry) => (
                            <tr key={entry.id}>
                                <td data-label="Time">{new Date(entry.timestamp).toLocaleString()}</td>
                                <td data-label="Action">
                                    <span className={`audit-action audit-${entry.action}`}>
                                        {entry.action.replace('_', ' ')}
                                    </span>
                                </td>
                                <td className="text-truncate" data-label="Agreement">
                                    {entry.agreement_name || '—'}
                                    {entry.agreement_id ? ` (#${entry.agreement_id})` : ''}
                                </td>
                                <td data-label="Actor">{entry.actor || entry.actor_name || 'system'}</td>
                                <td className="text-truncate" data-label="Details">{entry.details || '—'}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            )}
        </div>
        <PaginationControls
            label="entry"
            count={pagination?.count ?? auditLogs.length}
            hasPrevious={Boolean(pagination?.previous)}
            hasNext={Boolean(pagination?.next)}
            onPrevious={() => pagination?.onPage?.(pagination.previous)}
            onNext={() => pagination?.onPage?.(pagination.next)}
        />
    </>
);

export default AuditLogTab;
