import React from 'react';
import { FaEdit, FaFilePdf, FaPlus, FaTrashAlt } from 'react-icons/fa';

export const TemplateUploadForm = ({
    editingId,
    title,
    onTitleChange,
    onFileChange,
    onSubmit,
    onCancel,
}) => (
    <div className="upload-container">
        <h2>{editingId ? 'Edit PDF Agreement' : 'Upload New PDF Agreement'}</h2>
        <form onSubmit={onSubmit}>
            <div className="form-group">
                <label htmlFor="title">Agreement Title</label>
                <input
                    type="text"
                    id="title"
                    value={title}
                    onChange={onTitleChange}
                    placeholder="e.g., Non-Disclosure Agreement"
                    required
                />
            </div>
            <div className="form-group">
                <label htmlFor="pdf-file">PDF File</label>
                <input
                    type="file"
                    id="pdf-file"
                    accept="application/pdf"
                    onChange={onFileChange}
                    required={!editingId}
                />
            </div>
            <div className="button-group">
                <button type="submit" className="btn-primary">{editingId ? 'Save Changes' : 'Upload'}</button>
                <button type="button" className="btn-secondary" onClick={onCancel}>Cancel</button>
            </div>
        </form>
    </div>
);

const TemplatesTab = ({
    isAdmin,
    pdfLoading,
    pdfError,
    pdfAgreements,
    onViewPdf,
    onAddNew,
    onEdit,
    onDelete,
}) => (
    <div className="list-container">
        <div className="list-header">
            <h2>PDF Agreement Titles</h2>
            {isAdmin && (
                <div className="admin-actions">
                    <button
                        className="btn-secondary"
                        onClick={() => onViewPdf(`${window.location.origin}/api/pdf/sample/`)}
                    >
                        <FaFilePdf /> View Sample
                    </button>
                    <button className="btn-primary" onClick={onAddNew}>
                        <FaPlus /> Add New
                    </button>
                </div>
            )}
        </div>
        {pdfLoading ? (
            <p>Loading PDF agreements...</p>
        ) : pdfError ? (
            <p style={{ color: 'red' }}>{pdfError}</p>
        ) : pdfAgreements.length > 0 ? (
            <ul className="agreement-list">
                {pdfAgreements.map((agreement) => (
                    <li
                        key={agreement.id}
                        className="agreement-item"
                        onClick={() => onViewPdf(agreement.pdf_url)}
                    >
                        <span className="agreement-title">{agreement.type_of_agreement}</span>
                        <div className="actions">
                            {isAdmin && (
                                <>
                                    <button
                                        className="btn-edit"
                                        onClick={(e) => {
                                            e.stopPropagation();
                                            onEdit(agreement.id);
                                        }}
                                    >
                                        <FaEdit /> Edit
                                    </button>
                                    <button
                                        className="btn-delete"
                                        onClick={(e) => {
                                            e.stopPropagation();
                                            onDelete(agreement.id);
                                        }}
                                    >
                                        <FaTrashAlt /> Delete
                                    </button>
                                </>
                            )}
                        </div>
                    </li>
                ))}
            </ul>
        ) : (
            <div className="empty-state">
                <p>No PDF agreements found. Add a new one to get started.</p>
                <button
                    className="btn-secondary"
                    onClick={() => onViewPdf(`${window.location.origin}/api/pdf/sample/`)}
                >
                    <FaFilePdf /> View Sample Agreement
                </button>
            </div>
        )}
    </div>
);

export default TemplatesTab;
