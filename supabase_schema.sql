-- Chronous Database Schema for Supabase
-- Run this SQL in your Supabase SQL Editor to set up the database

-- Enable UUID extension (usually already enabled)
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================
-- VIDEOS TABLE
-- ============================================
-- Main table for tracking all generated videos
CREATE TABLE IF NOT EXISTS videos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Video metadata
    title TEXT NOT NULL,
    description TEXT,
    tags TEXT[] DEFAULT '{}',
    hashtags TEXT[] DEFAULT '{}',

    -- File paths (local to the server)
    video_path TEXT NOT NULL,
    metadata_path TEXT,
    thumbnail_path TEXT,

    -- Status tracking
    -- 'generating': Currently being generated
    -- 'pending': Generated, awaiting review
    -- 'scheduled': Approved and scheduled for upload
    -- 'rejected': User rejected this video
    -- 'uploaded': Successfully uploaded to YouTube
    -- 'failed': Upload failed
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('generating', 'pending', 'scheduled', 'rejected', 'uploaded', 'failed')),

    -- Scheduling
    scheduled_at TIMESTAMPTZ,           -- When the video is scheduled to upload
    uploaded_at TIMESTAMPTZ,            -- When it was actually uploaded
    youtube_video_id TEXT,              -- YouTube video ID after upload
    youtube_url TEXT,                   -- Full YouTube URL

    -- Generation info
    generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    generation_date DATE NOT NULL,      -- The "day" this video is for (e.g., 2025-12-18)

    -- Script data for regeneration
    script_json JSONB,                  -- Full script as JSON for regeneration

    -- Rejection tracking
    rejected_at TIMESTAMPTZ,
    rejection_reason TEXT,

    -- Regeneration tracking
    regeneration_count INT DEFAULT 0,
    parent_video_id UUID REFERENCES videos(id) ON DELETE SET NULL,

    -- Content metadata
    duration_seconds INT,
    source_url TEXT,
    source_title TEXT,
    fact_checked BOOLEAN DEFAULT FALSE,

    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes for common queries
CREATE INDEX IF NOT EXISTS idx_videos_generation_date ON videos(generation_date DESC);
CREATE INDEX IF NOT EXISTS idx_videos_status ON videos(status);
CREATE INDEX IF NOT EXISTS idx_videos_scheduled_at ON videos(scheduled_at);
CREATE INDEX IF NOT EXISTS idx_videos_created_at ON videos(created_at DESC);

-- ============================================
-- UPLOAD_SCHEDULE TABLE
-- ============================================
-- Enforces one upload per day constraint
CREATE TABLE IF NOT EXISTS upload_schedule (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    video_id UUID REFERENCES videos(id) ON DELETE CASCADE,
    scheduled_date DATE NOT NULL UNIQUE,    -- Only one entry per date
    scheduled_time TIMESTAMPTZ NOT NULL,
    status TEXT DEFAULT 'pending' CHECK (status IN ('pending', 'completed', 'skipped', 'failed')),
    uploaded_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_upload_schedule_date ON upload_schedule(scheduled_date);
CREATE INDEX IF NOT EXISTS idx_upload_schedule_status ON upload_schedule(status);

-- ============================================
-- SETTINGS TABLE
-- ============================================
-- Key-value store for application settings
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value JSONB NOT NULL,
    description TEXT,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Default settings
INSERT INTO settings (key, value, description) VALUES
    ('generation_time', '"04:00"', 'Daily video generation time (24h format, MYT)'),
    ('upload_time_range', '{"start": "17:00", "end": "20:00"}', 'Random upload time window (24h format, MYT)'),
    ('timezone', '"Asia/Kuala_Lumpur"', 'Application timezone'),
    ('youtube_connected', 'false', 'Whether YouTube OAuth is connected'),
    ('auto_schedule', 'true', 'Automatically schedule videos after generation')
ON CONFLICT (key) DO NOTHING;

-- ============================================
-- YOUTUBE_TOKENS TABLE
-- ============================================
-- Store YouTube OAuth tokens securely
CREATE TABLE IF NOT EXISTS youtube_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    access_token TEXT NOT NULL,
    refresh_token TEXT NOT NULL,
    token_uri TEXT NOT NULL,
    client_id TEXT NOT NULL,
    client_secret TEXT NOT NULL,
    scopes TEXT[] NOT NULL,
    expiry TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Only keep one token record (latest)
CREATE UNIQUE INDEX IF NOT EXISTS idx_youtube_tokens_single ON youtube_tokens((TRUE));

-- ============================================
-- GENERATION_LOG TABLE
-- ============================================
-- Log of all generation attempts (for debugging)
CREATE TABLE IF NOT EXISTS generation_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    video_id UUID REFERENCES videos(id) ON DELETE SET NULL,
    action TEXT NOT NULL,  -- 'generate', 'regenerate', 'regenerate_from_step'
    step_from INT,         -- For partial regeneration
    status TEXT NOT NULL,  -- 'started', 'completed', 'failed'
    error_message TEXT,
    duration_seconds FLOAT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_generation_log_created_at ON generation_log(created_at DESC);

-- ============================================
-- FUNCTIONS & TRIGGERS
-- ============================================

-- Function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Triggers for auto-updating updated_at
DROP TRIGGER IF EXISTS update_videos_updated_at ON videos;
CREATE TRIGGER update_videos_updated_at
    BEFORE UPDATE ON videos
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS update_upload_schedule_updated_at ON upload_schedule;
CREATE TRIGGER update_upload_schedule_updated_at
    BEFORE UPDATE ON upload_schedule
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS update_settings_updated_at ON settings;
CREATE TRIGGER update_settings_updated_at
    BEFORE UPDATE ON settings
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS update_youtube_tokens_updated_at ON youtube_tokens;
CREATE TRIGGER update_youtube_tokens_updated_at
    BEFORE UPDATE ON youtube_tokens
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- ============================================
-- ROW LEVEL SECURITY
-- ============================================
-- Enable RLS on all tables for security

ALTER TABLE videos ENABLE ROW LEVEL SECURITY;
ALTER TABLE upload_schedule ENABLE ROW LEVEL SECURITY;
ALTER TABLE settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE youtube_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE generation_log ENABLE ROW LEVEL SECURITY;

-- Create a table to track authorized users (owner)
CREATE TABLE IF NOT EXISTS authorized_users (
    email TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Insert the owner's email
INSERT INTO authorized_users (email) VALUES ('piyal.salamence@gmail.com')
ON CONFLICT (email) DO NOTHING;

-- RLS Policies for videos table
-- Allow all operations for authenticated users whose email is in authorized_users
CREATE POLICY "videos_select_policy" ON videos
    FOR SELECT
    USING (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

CREATE POLICY "videos_insert_policy" ON videos
    FOR INSERT
    WITH CHECK (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

CREATE POLICY "videos_update_policy" ON videos
    FOR UPDATE
    USING (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

CREATE POLICY "videos_delete_policy" ON videos
    FOR DELETE
    USING (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

-- RLS Policies for upload_schedule table
CREATE POLICY "upload_schedule_select_policy" ON upload_schedule
    FOR SELECT
    USING (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

CREATE POLICY "upload_schedule_insert_policy" ON upload_schedule
    FOR INSERT
    WITH CHECK (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

CREATE POLICY "upload_schedule_update_policy" ON upload_schedule
    FOR UPDATE
    USING (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

CREATE POLICY "upload_schedule_delete_policy" ON upload_schedule
    FOR DELETE
    USING (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

-- RLS Policies for settings table
CREATE POLICY "settings_select_policy" ON settings
    FOR SELECT
    USING (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

CREATE POLICY "settings_insert_policy" ON settings
    FOR INSERT
    WITH CHECK (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

CREATE POLICY "settings_update_policy" ON settings
    FOR UPDATE
    USING (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

-- RLS Policies for youtube_tokens table
CREATE POLICY "youtube_tokens_select_policy" ON youtube_tokens
    FOR SELECT
    USING (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

CREATE POLICY "youtube_tokens_insert_policy" ON youtube_tokens
    FOR INSERT
    WITH CHECK (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

CREATE POLICY "youtube_tokens_update_policy" ON youtube_tokens
    FOR UPDATE
    USING (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

CREATE POLICY "youtube_tokens_delete_policy" ON youtube_tokens
    FOR DELETE
    USING (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

-- RLS Policies for generation_log table
CREATE POLICY "generation_log_select_policy" ON generation_log
    FOR SELECT
    USING (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

CREATE POLICY "generation_log_insert_policy" ON generation_log
    FOR INSERT
    WITH CHECK (
        auth.jwt() ->> 'email' IN (SELECT email FROM authorized_users)
        OR auth.role() = 'service_role'
    );

-- RLS for authorized_users table itself (only service_role can modify)
ALTER TABLE authorized_users ENABLE ROW LEVEL SECURITY;

CREATE POLICY "authorized_users_select_policy" ON authorized_users
    FOR SELECT
    USING (auth.role() = 'service_role');

CREATE POLICY "authorized_users_insert_policy" ON authorized_users
    FOR INSERT
    WITH CHECK (auth.role() = 'service_role');

CREATE POLICY "authorized_users_delete_policy" ON authorized_users
    FOR DELETE
    USING (auth.role() = 'service_role');

-- ============================================
-- VIEWS (Helpful queries)
-- ============================================

-- View for today's videos
CREATE OR REPLACE VIEW today_videos AS
SELECT * FROM videos
WHERE generation_date = CURRENT_DATE
ORDER BY created_at DESC;

-- View for pending uploads
CREATE OR REPLACE VIEW pending_uploads AS
SELECT
    us.id as schedule_id,
    us.scheduled_date,
    us.scheduled_time,
    us.status as schedule_status,
    v.*
FROM upload_schedule us
JOIN videos v ON us.video_id = v.id
WHERE us.status = 'pending'
  AND us.scheduled_time <= NOW()
ORDER BY us.scheduled_time;

-- View for video statistics
CREATE OR REPLACE VIEW video_stats AS
SELECT
    generation_date,
    COUNT(*) as total_videos,
    COUNT(*) FILTER (WHERE status = 'uploaded') as uploaded,
    COUNT(*) FILTER (WHERE status = 'scheduled') as scheduled,
    COUNT(*) FILTER (WHERE status = 'pending') as pending,
    COUNT(*) FILTER (WHERE status = 'rejected') as rejected,
    COUNT(*) FILTER (WHERE status = 'failed') as failed
FROM videos
GROUP BY generation_date
ORDER BY generation_date DESC;

-- ============================================
-- SAMPLE DATA (Optional - for testing)
-- ============================================
-- Uncomment to insert test data
/*
INSERT INTO videos (title, description, video_path, status, generation_date, duration_seconds)
VALUES
    ('Test Video 1', 'Test description', '/path/to/video1.mp4', 'pending', CURRENT_DATE, 45),
    ('Test Video 2', 'Test description 2', '/path/to/video2.mp4', 'scheduled', CURRENT_DATE, 52);
*/
