import React, { useEffect, useState } from 'react';
import { ACCESS_TOKEN } from '../../constants';

// Fetches protected agreement images with the JWT Authorization header.
const AuthenticatedImage = ({ src, alt, fallbackText, style }) => {
    const [objectUrl, setObjectUrl] = useState(null);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
        if (!src) return undefined;
        let cancelled = false;
        let createdUrl = null;
        setFailed(false);
        setObjectUrl(null);

        const load = async () => {
            try {
                const token = localStorage.getItem(ACCESS_TOKEN);
                const res = await fetch(src, {
                    headers: token ? { Authorization: `Bearer ${token}` } : {},
                    credentials: 'include',
                });
                if (!res.ok) throw new Error(`HTTP ${res.status}`);
                const blob = await res.blob();
                createdUrl = URL.createObjectURL(blob);
                if (!cancelled) {
                    setObjectUrl(createdUrl);
                } else {
                    URL.revokeObjectURL(createdUrl);
                }
            } catch (err) {
                console.error('Protected image failed to load:', src, err);
                if (!cancelled) setFailed(true);
            }
        };

        load();
        return () => {
            cancelled = true;
            if (createdUrl) URL.revokeObjectURL(createdUrl);
        };
    }, [src]);

    if (!src) return <span>{fallbackText}</span>;
    if (failed) return <span>Image failed to load</span>;
    if (!objectUrl) return <span>Loading...</span>;
    return <img src={objectUrl} alt={alt} style={style} />;
};

export default AuthenticatedImage;
