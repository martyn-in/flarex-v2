import type { SosAlert, SosStatus } from '@/types';

export const pilotUrl = process.env.NEXT_PUBLIC_SOS_URL?.replace(/\/$/, '');
let key = '';
let version = 0;
export function unlock(value: string) { key = value; version++; }
export function lock() { unlock(''); }

const states = { pending:'ACTIVE', verified:'ACKNOWLEDGED', dispatched:'DISPATCHED',
  dismissed:'RESOLVED', resolved:'RESOLVED' } as const;
type Row = {
  id:string; lat:number|null; lon:number|null; contact:string; landmark:string;
  accuracy:number|null; status:keyof typeof states; created_at:string; note:string;
};

async function request(path:string, body?:object) {
  if (!pilotUrl || !key) throw Error('Operator key required');
  const url = new URL(pilotUrl);
  if (url.protocol !== 'https:' && !['localhost','127.0.0.1'].includes(url.hostname))
    throw Error('HTTPS required');
  const response = await fetch(pilotUrl + '/api/sos' + path, {
    method: body ? 'PATCH' : 'GET', cache:'no-store', redirect:'error',
    headers:{Authorization:'Bearer ' + key, 'Content-Type':'application/json'},
    body:body ? JSON.stringify(body) : undefined, signal:AbortSignal.timeout(8000)
  });
  if (!response.ok) throw Error('Check operator access and current status');
  return response.json();
}

export async function pilotFeed() {
  const cycle = ++version;
  const rows:Row[] = key ? await request('') : [];
  if (cycle !== version) return new Response(null,{status:409});
  const alerts:SosAlert[] = rows.map(r=>({
    id:r.id, sosCode:r.id.slice(0,8).toUpperCase(), senderName:'Mobile reporter',
    phone:r.contact || null, latitude:r.lat ?? NaN, longitude:r.lon ?? NaN,
    accuracyMeters:r.accuracy, locationName:r.landmark || 'GPS location',
    emergencyType:'SOS', severity:'CRITICAL', status:states[r.status],
    source:'FLAREX_PILOT', createdAt:r.created_at,
    message:[r.status.toUpperCase(),r.landmark,r.accuracy == null ? '' : '±' + Math.ceil(r.accuracy) + ' m',r.note].filter(Boolean).join(' · ')
  }));
  // Preserve the in-memory absence of GPS until the context filters the map layer.
  return {ok:true, json:async()=>({alerts,backendConfig:{
    upstreamStatus:key ? 'CONNECTED' : 'UNCONFIGURED', upstreamError:null
  }})};
}

export async function pilotDecision(row:SosAlert, target:SosStatus) {
  const status = target === 'ACKNOWLEDGED' ? 'verified' :
    target === 'DISPATCHED' ? 'dispatched' :
    row.status === 'DISPATCHED' ? 'resolved' : 'dismissed';
  const note = window.prompt(status === 'verified' ?
    'Describe FlareX evidence and independent confirmation for verification.' :
    status === 'dispatched' ? 'Confirm actual dispatch with the team name and reference.' :
    'Reason for marking this report ' + status + '?')?.trim();
  if (!note) return false;
  if (note.length < 3 || note.length > 240) { window.alert('Use 3–240 characters.'); return false; }
  await request('/' + row.id, {status,note});
  return true;
}
