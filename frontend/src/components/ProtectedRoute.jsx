import { Navigate, useLocation } from 'react-router-dom';
import { jwtDecode } from 'jwt-decode';
import api from '../api';
import { ACCESS_TOKEN, IS_ADMIN, API_ENDPOINTS } from '../constants';
import { useState, useEffect } from 'react';

function ProtectedRoute({ children, adminOnly = false }) {
  const [authStatus, setAuthStatus] = useState('checking');
  const location = useLocation();

  useEffect(() => {
    let active = true;

    const refreshAccessToken = async () => {
      const res = await api.post(API_ENDPOINTS.REFRESH, {});
      if (res.status === 200 && res.data?.access) {
        localStorage.setItem(ACCESS_TOKEN, res.data.access);
        return res.data.access;
      }
      throw new Error('Refresh failed');
    };

    const verifyAuth = async () => {
      let token = localStorage.getItem(ACCESS_TOKEN);

      try {
        if (!token) {
          token = await refreshAccessToken();
        } else {
          const decoded = jwtDecode(token);
          if (decoded.exp < Date.now() / 1000) {
            token = await refreshAccessToken();
          }
        }

        // Verify admin status if required
        if (adminOnly) {
          const verifyRes = await api.get(API_ENDPOINTS.VERIFY_ADMIN);
          if (!verifyRes.data.is_admin) {
            throw new Error('Admin access required');
          }
          localStorage.setItem(IS_ADMIN, 'true');
        }

        if (active) setAuthStatus('authorized');
      } catch (error) {
        console.error('Auth verification failed:', error);
        localStorage.removeItem(ACCESS_TOKEN);
        localStorage.removeItem(IS_ADMIN);
        if (active) setAuthStatus('unauthorized');
      }
    };

    verifyAuth();
    return () => {
      active = false;
    };
  }, [location, adminOnly]);

  if (authStatus === 'checking') {
    return <div className="flex items-center justify-center min-h-screen">
      <div className="text-2xl text-gray-700">Loading...</div>
    </div>;
  }

  if (authStatus === 'unauthorized') {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return children;
}

export default ProtectedRoute;