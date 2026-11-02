import { useEffect, useRef, useState } from 'react';
import { Modal } from './ui';

const SIZE = 480;

/** Crops the centre of an image or video frame to a square and returns a small JPEG data URL. */
function toJpeg(source, w, h) {
  const side = Math.min(w, h);
  const canvas = document.createElement('canvas');
  canvas.width = SIZE;
  canvas.height = SIZE;
  canvas.getContext('2d').drawImage(source, (w - side) / 2, (h - side) / 2, side, side, 0, 0, SIZE, SIZE);
  return canvas.toDataURL('image/jpeg', 0.82);
}

function fileToJpeg(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => { resolve(toJpeg(img, img.naturalWidth, img.naturalHeight)); URL.revokeObjectURL(img.src); };
    img.onerror = () => reject(new Error("That file isn't a photo we can read"));
    img.src = URL.createObjectURL(file);
  });
}

/**
 * Takes a client's photo with the device camera (front or back), or picks one from the gallery.
 * Calls onDone(dataUrl) with a 480 x 480 JPEG of about 40 KB.
 */
export function PhotoCapture({ onDone, onClose }) {
  const video = useRef(null);
  const stream = useRef(null);
  const [facing, setFacing] = useState('user');
  const [shot, setShot] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    if (shot) return undefined;
    let live = true;
    setError('');
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('This browser cannot open the camera. Choose a photo instead.');
      return undefined;
    }
    navigator.mediaDevices.getUserMedia({ video: { facingMode: facing, width: { ideal: 960 }, height: { ideal: 960 } }, audio: false })
      .then((s) => {
        if (!live) { s.getTracks().forEach((t) => t.stop()); return; }
        stream.current = s;
        if (video.current) video.current.srcObject = s;
      })
      .catch(() => live && setError('Camera access was blocked. Allow the camera for this site, or choose a photo instead.'));
    return () => {
      live = false;
      stream.current?.getTracks().forEach((t) => t.stop());
      stream.current = null;
    };
  }, [facing, shot]);

  function take() {
    const v = video.current;
    if (!v || !v.videoWidth) return;
    setShot(toJpeg(v, v.videoWidth, v.videoHeight));
  }

  async function pick(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      setShot(await fileToJpeg(file));
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <Modal title="Client photo" subtitle="Face the camera in good light. The photo is kept with their record." narrow onClose={onClose}>
      <div className="stack">
        <div className="photo-frame">
          {shot ? <img src={shot} alt="Captured" /> : <video ref={video} autoPlay playsInline muted style={facing === 'user' ? { transform: 'scaleX(-1)' } : undefined} />}
        </div>
        {error && <div className="alert warn">{error}</div>}
        <div className="row-between">
          {shot ? (
            <button type="button" className="ghost" onClick={() => setShot(null)}>Retake</button>
          ) : (
            <span className="row">
              <button type="button" className="ghost small" onClick={() => setFacing(facing === 'user' ? 'environment' : 'user')}>Switch camera</button>
              <label className="btn secondary small" style={{ cursor: 'pointer' }}>
                Choose photo
                <input type="file" accept="image/*" capture="user" onChange={pick} hidden />
              </label>
            </span>
          )}
          {shot ? <button type="button" onClick={() => onDone(shot)}>Use photo</button>
            : <button type="button" onClick={take} disabled={Boolean(error)}>Take photo</button>}
        </div>
      </div>
    </Modal>
  );
}
