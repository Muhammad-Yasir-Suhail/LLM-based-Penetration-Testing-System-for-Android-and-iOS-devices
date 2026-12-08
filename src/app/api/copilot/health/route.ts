import { NextResponse } from 'next/server';
import { modelHealth } from '@/lib/security/copilotModel';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

export async function GET() {
  const health = await modelHealth();
  return NextResponse.json({ online: health.state === 'ready', model: health.model },
    { headers: { 'Cache-Control': 'no-store' } });
}
