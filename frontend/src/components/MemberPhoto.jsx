import { useEffect, useState } from 'react';
import { api } from '../lib/api';
import { Avatar } from './ui';

/** The member's photo from their record, or their initials while it loads or if there is none. */
export function MemberPhoto({ id, name, size = 56, hasPhoto = true, version = 0 }) {
  const [src, setSrc] = useState(null);
  useEffect(() => {
    if (!hasPhoto || !id) { setSrc(null); return undefined; }
    let url = null;
    let live = true;
    api.get(`/members/${id}/photo`, { raw: true })
      .then((res) => res.blob())
      .then((b) => { if (live) { url = URL.createObjectURL(b); setSrc(url); } })
      .catch(() => live && setSrc(null));
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [id, hasPhoto, version]);
  if (!src) return <Avatar name={name} size={size} />;
  return <img className="member-photo" src={src} alt={name} width={size} height={size} loading="lazy" decoding="async" style={{ width: size, height: size }} />;
}
