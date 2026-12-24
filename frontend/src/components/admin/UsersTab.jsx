import React from 'react';
import { FaSearch } from 'react-icons/fa';
import PaginationControls from './PaginationControls';

const UsersTab = ({ filteredUsers, userSearchTerm, setUserSearchTerm, onDeleteUser, pagination }) => (
    <>
        <div className="users-table">
            <div className="agreements-header">
                <h2>User Management</h2>
                <div className="table-controls">
                    <div className="search-container">
                        <FaSearch className="search-icon" />
                        <input
                            type="text"
                            placeholder="Search by username, phone or email"
                            value={userSearchTerm}
                            onChange={(e) => setUserSearchTerm(e.target.value)}
                            className="search-input"
                        />
                    </div>
                </div>
            </div>
            {filteredUsers.length === 0 ? (
                <p>No users found.</p>
            ) : (
                <table>
                    <thead>
                        <tr>
                            <th>ID</th>
                            <th>Username</th>
                            <th>Email</th>
                            <th>Phone Number</th>
                            <th>Created At</th>
                            <th>Action</th>
                        </tr>
                    </thead>
                    <tbody>
                        {filteredUsers.map((user) => (
                            <tr key={user.id}>
                                <td data-label="ID">{user.id}</td>
                                <td className="text-truncate" data-label="Username">{user.username}</td>
                                <td className="text-truncate" data-label="Email">{user.email || 'N/A'}</td>
                                <td className="text-truncate" data-label="Phone Number">{user.phone_number || 'N/A'}</td>
                                <td className="text-truncate" data-label="Created At">
                                    {user.created_at ? new Date(user.created_at).toLocaleDateString() : 'N/A'}
                                </td>
                                <td>
                                    <button onClick={() => onDeleteUser(user.id)} className="delete-btn">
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
            label="user"
            count={pagination?.count ?? filteredUsers.length}
            hasPrevious={Boolean(pagination?.previous)}
            hasNext={Boolean(pagination?.next)}
            onPrevious={() => pagination?.onPage?.(pagination.previous)}
            onNext={() => pagination?.onPage?.(pagination.next)}
        />
    </>
);

export default UsersTab;
