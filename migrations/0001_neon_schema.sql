BEGIN;

CREATE SCHEMA IF NOT EXISTS bounty_agent;
CREATE FUNCTION bounty_agent.request_user_id()
RETURNS uuid
LANGUAGE sql
STABLE
AS $$
    SELECT nullif(current_setting('bounty_agent.user_id', true), '')::uuid
$$;

CREATE TABLE bounty_agent.users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    github_user_id bigint NOT NULL UNIQUE,
    github_login text NOT NULL,
    role text NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    attributes jsonb NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(attributes) = 'object'),
    auth_version integer NOT NULL DEFAULT 1 CHECK (auth_version > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE bounty_agent.login_sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES bounty_agent.users(id) ON DELETE CASCADE,
    token_hash bytea NOT NULL UNIQUE CHECK (octet_length(token_hash) = 32),
    auth_version integer NOT NULL CHECK (auth_version > 0),
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX login_sessions_user_expiry_idx
    ON bounty_agent.login_sessions (user_id, expires_at DESC);

CREATE TABLE bounty_agent.user_context (
    user_id uuid PRIMARY KEY REFERENCES bounty_agent.users(id) ON DELETE CASCADE,
    facts jsonb NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(facts) = 'object'),
    preferences jsonb NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(preferences) = 'object'),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE bounty_agent.applicant_profiles (
    user_id uuid PRIMARY KEY REFERENCES bounty_agent.users(id) ON DELETE CASCADE,
    profile jsonb NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(profile) = 'object'),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE bounty_agent.agent_conversations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES bounty_agent.users(id) ON DELETE CASCADE,
    title text NOT NULL DEFAULT 'New conversation',
    summary jsonb NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(summary) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '30 days',
    UNIQUE (id, user_id)
);

CREATE TABLE bounty_agent.agent_messages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES bounty_agent.users(id) ON DELETE CASCADE,
    conversation_id uuid NOT NULL,
    role text NOT NULL CHECK (role IN ('user', 'assistant', 'tool')),
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL DEFAULT now() + interval '30 days',
    FOREIGN KEY (conversation_id, user_id)
        REFERENCES bounty_agent.agent_conversations(id, user_id)
        ON DELETE CASCADE
);

CREATE INDEX agent_messages_history_idx
    ON bounty_agent.agent_messages (user_id, conversation_id, id DESC);
CREATE INDEX agent_messages_expiry_idx
    ON bounty_agent.agent_messages (expires_at);
CREATE INDEX agent_conversations_user_activity_idx
    ON bounty_agent.agent_conversations (user_id, updated_at DESC);
CREATE INDEX agent_conversations_expiry_idx
    ON bounty_agent.agent_conversations (expires_at);

CREATE TABLE bounty_agent.applications (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES bounty_agent.users(id) ON DELETE CASCADE,
    source text NOT NULL,
    source_id text NOT NULL,
    opportunity_url text NOT NULL,
    opportunity_title text NOT NULL,
    status text NOT NULL DEFAULT 'saved'
        CHECK (status IN ('saved', 'reviewing', 'drafting', 'applied', 'working',
                          'accepted', 'rejected', 'paid', 'withdrawn')),
    draft jsonb NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(draft) = 'object'),
    notes text,
    payment_amount numeric(14, 2) CHECK (payment_amount IS NULL OR payment_amount >= 0),
    payment_currency text,
    payment_recorded_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (user_id, source, source_id),
    UNIQUE (id, user_id)
);

CREATE INDEX applications_user_updated_idx
    ON bounty_agent.applications (user_id, updated_at DESC);

CREATE TABLE bounty_agent.ai_processing_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES bounty_agent.users(id) ON DELETE CASCADE,
    feature text NOT NULL
        CHECK (feature IN ('summary', 'opportunity_match', 'application_draft')),
    provider text NOT NULL,
    model text NOT NULL,
    content_categories text[] NOT NULL
        CHECK (cardinality(content_categories) > 0),
    conversation_id uuid,
    application_id uuid,
    consented_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (conversation_id, user_id)
        REFERENCES bounty_agent.agent_conversations(id, user_id)
        ON DELETE CASCADE,
    FOREIGN KEY (application_id, user_id)
        REFERENCES bounty_agent.applications(id, user_id)
        ON DELETE CASCADE
);

CREATE INDEX ai_processing_events_user_created_idx
    ON bounty_agent.ai_processing_events (user_id, created_at DESC);

ALTER TABLE bounty_agent.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE bounty_agent.login_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE bounty_agent.user_context ENABLE ROW LEVEL SECURITY;
ALTER TABLE bounty_agent.applicant_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE bounty_agent.agent_conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE bounty_agent.agent_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE bounty_agent.applications ENABLE ROW LEVEL SECURITY;
ALTER TABLE bounty_agent.ai_processing_events ENABLE ROW LEVEL SECURITY;

CREATE POLICY users_read_self
    ON bounty_agent.users FOR SELECT
    USING (id = bounty_agent.request_user_id());

CREATE POLICY login_sessions_owner
    ON bounty_agent.login_sessions FOR ALL
    USING (user_id = bounty_agent.request_user_id())
    WITH CHECK (user_id = bounty_agent.request_user_id());

CREATE FUNCTION bounty_agent.resolve_login_session(p_token_hash bytea)
RETURNS TABLE (user_id uuid, auth_version integer)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, bounty_agent
AS $$
    SELECT session.user_id, session.auth_version
      FROM bounty_agent.login_sessions AS session
      JOIN bounty_agent.users AS account ON account.id = session.user_id
     WHERE session.token_hash = p_token_hash
       AND session.revoked_at IS NULL
       AND session.expires_at > now()
       AND session.auth_version = account.auth_version
$$;

REVOKE ALL ON FUNCTION bounty_agent.resolve_login_session(bytea) FROM PUBLIC;

CREATE POLICY user_context_owner
    ON bounty_agent.user_context FOR ALL
    USING (user_id = bounty_agent.request_user_id())
    WITH CHECK (user_id = bounty_agent.request_user_id());

CREATE POLICY applicant_profiles_owner
    ON bounty_agent.applicant_profiles FOR ALL
    USING (user_id = bounty_agent.request_user_id())
    WITH CHECK (user_id = bounty_agent.request_user_id());

CREATE POLICY agent_conversations_owner
    ON bounty_agent.agent_conversations FOR ALL
    USING (user_id = bounty_agent.request_user_id())
    WITH CHECK (user_id = bounty_agent.request_user_id());

CREATE POLICY agent_messages_owner
    ON bounty_agent.agent_messages FOR ALL
    USING (user_id = bounty_agent.request_user_id())
    WITH CHECK (user_id = bounty_agent.request_user_id());

CREATE POLICY applications_owner
    ON bounty_agent.applications FOR ALL
    USING (user_id = bounty_agent.request_user_id())
    WITH CHECK (user_id = bounty_agent.request_user_id());

CREATE POLICY ai_processing_events_owner
    ON bounty_agent.ai_processing_events FOR ALL
    USING (user_id = bounty_agent.request_user_id())
    WITH CHECK (user_id = bounty_agent.request_user_id());

CREATE FUNCTION bounty_agent.touch_conversation()
RETURNS trigger
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = pg_catalog, bounty_agent
AS $$
BEGIN
    UPDATE bounty_agent.agent_conversations
       SET updated_at = now(),
           expires_at = now() + interval '30 days'
     WHERE id = NEW.conversation_id
       AND user_id = NEW.user_id;
    RETURN NEW;
END
$$;

CREATE TRIGGER agent_messages_touch_conversation
    AFTER INSERT ON bounty_agent.agent_messages
    FOR EACH ROW
    EXECUTE FUNCTION bounty_agent.touch_conversation();

CREATE FUNCTION bounty_agent.purge_expired_chat_data()
RETURNS bigint
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, bounty_agent
AS $$
DECLARE
    deleted_count bigint;
    messages_deleted bigint;
    conversations_deleted bigint;
BEGIN
    DELETE FROM bounty_agent.agent_messages WHERE expires_at <= now();
    GET DIAGNOSTICS messages_deleted = ROW_COUNT;

    DELETE FROM bounty_agent.agent_conversations WHERE expires_at <= now();
    GET DIAGNOSTICS conversations_deleted = ROW_COUNT;

    deleted_count := messages_deleted + conversations_deleted;
    RETURN deleted_count;
END
$$;

REVOKE ALL ON FUNCTION bounty_agent.purge_expired_chat_data() FROM PUBLIC;

COMMIT;
