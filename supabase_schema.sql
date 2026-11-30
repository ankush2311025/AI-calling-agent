-- Run this in your Supabase SQL Editor (optional, for persistent cloud transcripts)
create table if not exists public.call_logs (
    id uuid primary key default gen_random_uuid(),
    call_sid text unique not null,
    direction text not null default 'inbound',
    caller_number text,
    callee_number text,
    service_name text,
    status text not null default 'in_progress',
    transcript jsonb not null default '[]'::jsonb,
    summary text,
    started_at timestamptz not null default now(),
    ended_at timestamptz
);

create index if not exists idx_call_logs_started_at on public.call_logs (started_at desc);
