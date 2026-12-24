import React from 'react';

const PaginationControls = ({ label, count, hasPrevious, hasNext, onPrevious, onNext }) => {
    if (!hasPrevious && !hasNext) {
        return (
            <div className="pagination">
                <span>
                    Showing {count} {label}{count === 1 ? '' : 's'}
                </span>
            </div>
        );
    }

    return (
        <div className="pagination" style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', justifyContent: 'center' }}>
            <button type="button" className="btn-secondary" disabled={!hasPrevious} onClick={onPrevious}>
                Previous
            </button>
            <span>
                {count} {label}{count === 1 ? '' : 's'} total
            </span>
            <button type="button" className="btn-secondary" disabled={!hasNext} onClick={onNext}>
                Next
            </button>
        </div>
    );
};

export default PaginationControls;
