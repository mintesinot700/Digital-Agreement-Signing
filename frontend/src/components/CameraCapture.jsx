import React, { useEffect, useRef, useState, useCallback } from 'react';
import { FaCamera, FaSyncAlt, FaTimes, FaRedo } from 'react-icons/fa';
import '../styles/CameraCapture.css';

const CameraCapture = ({ onCapture, onClose, title = 'Take Live Photo' }) => {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const streamRef = useRef(null);

  const [facingMode, setFacingMode] = useState('user');
  const [error, setError] = useState('');
  const [capturedUrl, setCapturedUrl] = useState(null);
  const [capturedBlob, setCapturedBlob] = useState(null);
  const [starting, setStarting] = useState(true);

  const stopStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  }, []);

  const startCamera = useCallback(async (mode) => {
    stopStream();
    setError('');
    setStarting(true);

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setError('Camera access is not supported in this browser. Please use HTTPS or a modern browser.');
      setStarting(false);
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: mode,
          width: { ideal: 640 },
          height: { ideal: 640 },
        },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => {});
      }
    } catch (err) {
      if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
        setError('Camera permission was denied. Please allow camera access in your browser settings.');
      } else if (err.name === 'NotFoundError' || err.name === 'DevicesNotFoundError') {
        setError('No camera was found on this device.');
      } else {
        setError('Could not start the camera. Please try again.');
      }
    } finally {
      setStarting(false);
    }
  }, [stopStream]);

  useEffect(() => {
    if (!capturedUrl) {
      startCamera(facingMode);
    }
    return () => stopStream();
  }, [facingMode, capturedUrl, startCamera, stopStream]);

  const handleSnap = () => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas) return;

    const width = video.videoWidth || 640;
    const height = video.videoHeight || 480;
    canvas.width = width;
    canvas.height = height;

    const ctx = canvas.getContext('2d');
    if (facingMode === 'user') {
      // Mirror front camera capture so it matches the live preview.
      ctx.translate(width, 0);
      ctx.scale(-1, 1);
    }
    ctx.drawImage(video, 0, 0, width, height);

    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const preview = URL.createObjectURL(blob);
        setCapturedBlob(blob);
        setCapturedUrl(preview);
        stopStream();
      },
      'image/jpeg',
      0.9
    );
  };

  const handleRetake = () => {
    if (capturedUrl) URL.revokeObjectURL(capturedUrl);
    setCapturedUrl(null);
    setCapturedBlob(null);
  };

  const handleUsePhoto = () => {
    if (!capturedBlob) return;
    const file = new File([capturedBlob], `profile_photo_${Date.now()}.jpg`, {
      type: 'image/jpeg',
    });
    const finalPreview = URL.createObjectURL(file);
    if (capturedUrl) URL.revokeObjectURL(capturedUrl);
    stopStream();
    onCapture(file, finalPreview);
  };

  const handleSwitchCamera = () => {
    setFacingMode((prev) => (prev === 'user' ? 'environment' : 'user'));
  };

  const handleClose = () => {
    if (capturedUrl) URL.revokeObjectURL(capturedUrl);
    stopStream();
    onClose();
  };

  return (
    <div className="camera-modal-overlay" role="dialog" aria-modal="true" aria-label={title}>
      <div className="camera-modal">
        <div className="camera-modal-header">
          <h3><FaCamera /> {title}</h3>
          <button type="button" className="camera-close-btn" onClick={handleClose} aria-label="Close camera">
            <FaTimes />
          </button>
        </div>

        <div className="camera-viewport">
          {error ? (
            <div className="camera-error" role="alert">{error}</div>
          ) : capturedUrl ? (
            <img src={capturedUrl} alt="Captured preview" className="camera-preview-img" />
          ) : (
            <>
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                className={`camera-video ${facingMode === 'user' ? 'mirrored' : ''}`}
              />
              {starting && <div className="camera-loading">Starting camera…</div>}
            </>
          )}
          <canvas ref={canvasRef} style={{ display: 'none' }} />
        </div>

        <div className="camera-modal-actions">
          {!capturedUrl ? (
            <>
              <button
                type="button"
                className="btn-secondary camera-action-btn"
                onClick={handleSwitchCamera}
                disabled={!!error}
              >
                <FaSyncAlt /> Flip
              </button>
              <button
                type="button"
                className="btn-primary camera-action-btn"
                onClick={handleSnap}
                disabled={!!error || starting}
              >
                <FaCamera /> Capture Photo
              </button>
            </>
          ) : (
            <>
              <button type="button" className="btn-secondary camera-action-btn" onClick={handleRetake}>
                <FaRedo /> Retake
              </button>
              <button type="button" className="btn-primary camera-action-btn" onClick={handleUsePhoto}>
                Use This Photo
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
};

export default CameraCapture;
