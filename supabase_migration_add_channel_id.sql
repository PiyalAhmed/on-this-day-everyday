-- Migration: Add channel columns to youtube_tokens table
-- Run this in your Supabase SQL Editor

-- Add channel_id and channel_name columns to youtube_tokens table
ALTER TABLE youtube_tokens
ADD COLUMN IF NOT EXISTS channel_id TEXT,
ADD COLUMN IF NOT EXISTS channel_name TEXT;

-- Add index for faster lookups
CREATE INDEX IF NOT EXISTS idx_youtube_tokens_channel_id ON youtube_tokens(channel_id);
