CREATE TABLE IF NOT EXISTS "__EFMigrationsHistory" (
    "MigrationId" character varying(150) NOT NULL,
    "ProductVersion" character varying(32) NOT NULL,
    CONSTRAINT "PK___EFMigrationsHistory" PRIMARY KEY ("MigrationId")
);

CREATE TABLE app_users (
    id uuid NOT NULL,
    display_name character varying(120) NOT NULL,
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    disabled_at timestamp with time zone,
    user_name character varying(256),
    normalized_user_name character varying(256),
    email character varying(256),
    normalized_email character varying(256),
    email_confirmed boolean NOT NULL,
    password_hash text,
    security_stamp text,
    concurrency_stamp text,
    phone_number text,
    phone_number_confirmed boolean NOT NULL,
    two_factor_enabled boolean NOT NULL,
    lockout_end timestamp with time zone,
    lockout_enabled boolean NOT NULL,
    access_failed_count integer NOT NULL,
    CONSTRAINT "PK_app_users" PRIMARY KEY (id),
    CONSTRAINT users_display_name_check CHECK (char_length(btrim(display_name)) BETWEEN 1 AND 120)
);

CREATE TABLE index_outbox (
    id uuid NOT NULL,
    item_id uuid NOT NULL,
    document_version bigint NOT NULL,
    event_kind text NOT NULL,
    payload jsonb NOT NULL,
    payload_sha256 text NOT NULL,
    status text NOT NULL DEFAULT 'pending',
    attempts integer NOT NULL DEFAULT 0,
    max_attempts integer NOT NULL,
    next_attempt_at timestamp with time zone NOT NULL DEFAULT (now()),
    lease_token uuid,
    lease_until timestamp with time zone,
    last_error_code text,
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    finished_at timestamp with time zone,
    CONSTRAINT "PK_index_outbox" PRIMARY KEY (id),
    CONSTRAINT outbox_attempts_check CHECK (attempts >= 0 AND max_attempts > 0 AND attempts <= max_attempts),
    CONSTRAINT outbox_finished_check CHECK ((status IN ('succeeded', 'failed', 'obsolete')) = (finished_at IS NOT NULL)),
    CONSTRAINT outbox_hash_check CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT outbox_kind_check CHECK (event_kind IN ('snapshot', 'tombstone')),
    CONSTRAINT outbox_lease_check CHECK ((status = 'running' AND lease_token IS NOT NULL AND lease_until IS NOT NULL) OR (status <> 'running' AND lease_token IS NULL AND lease_until IS NULL)),
    CONSTRAINT outbox_payload_check CHECK (jsonb_typeof(payload) = 'object'),
    CONSTRAINT outbox_status_check CHECK (status IN ('pending', 'running', 'retry', 'succeeded', 'failed', 'obsolete')),
    CONSTRAINT outbox_version_check CHECK (document_version > 0)
);

CREATE TABLE reception_points (
    id uuid NOT NULL,
    name text NOT NULL,
    public_address text NOT NULL,
    directions text,
    active boolean NOT NULL DEFAULT TRUE,
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    CONSTRAINT "PK_reception_points" PRIMARY KEY (id),
    CONSTRAINT points_address_check CHECK (btrim(public_address) <> ''),
    CONSTRAINT points_name_check CHECK (btrim(name) <> '')
);

CREATE TABLE roles (
    id uuid NOT NULL,
    name character varying(256),
    normalized_name character varying(256),
    concurrency_stamp text,
    CONSTRAINT "PK_roles" PRIMARY KEY (id)
);

CREATE TABLE idempotency_keys (
    actor_user_id uuid NOT NULL,
    idempotency_key uuid NOT NULL,
    operation text NOT NULL,
    request_sha256 text NOT NULL,
    resource_type text NOT NULL,
    resource_id uuid NOT NULL,
    response_status smallint NOT NULL,
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    CONSTRAINT "PK_idempotency_keys" PRIMARY KEY (actor_user_id, idempotency_key),
    CONSTRAINT idempotency_hash_check CHECK (request_sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT idempotency_operation_check CHECK (btrim(operation) <> ''),
    CONSTRAINT idempotency_resource_check CHECK (resource_type IN ('item', 'image', 'claim', 'intake', 'custody_event')),
    CONSTRAINT idempotency_response_check CHECK (response_status BETWEEN 200 AND 299),
    CONSTRAINT "FK_idempotency_keys_app_users_actor_user_id" FOREIGN KEY (actor_user_id) REFERENCES app_users (id) ON DELETE RESTRICT
);

CREATE TABLE stored_objects (
    id uuid NOT NULL,
    owner_user_id uuid NOT NULL,
    bucket text NOT NULL,
    object_key text NOT NULL,
    object_kind text NOT NULL DEFAULT 'processed',
    object_state text NOT NULL DEFAULT 'reserved',
    sha256 text,
    content_type text,
    byte_size bigint,
    width integer,
    height integer,
    expires_at timestamp with time zone,
    cleanup_next_at timestamp with time zone,
    cleanup_attempts integer NOT NULL DEFAULT 0,
    last_error_code text,
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    validated_at timestamp with time zone,
    deleted_at timestamp with time zone,
    CONSTRAINT "PK_stored_objects" PRIMARY KEY (id),
    CONSTRAINT objects_attempts_check CHECK (cleanup_attempts >= 0),
    CONSTRAINT objects_deleted_check CHECK ((object_state = 'deleted') = (deleted_at IS NOT NULL)),
    CONSTRAINT objects_dimensions_check CHECK (byte_size > 0 AND width > 0 AND height > 0),
    CONSTRAINT objects_hash_check CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT objects_key_check CHECK (btrim(bucket) <> '' AND btrim(object_key) <> ''),
    CONSTRAINT objects_kind_check CHECK (object_kind = 'processed'),
    CONSTRAINT objects_reserved_check CHECK (object_state <> 'reserved' OR expires_at IS NOT NULL),
    CONSTRAINT objects_state_check CHECK (object_state IN ('reserved', 'validated', 'delete_pending', 'deleted')),
    CONSTRAINT objects_type_check CHECK (content_type IN ('image/jpeg', 'image/png', 'image/webp')),
    CONSTRAINT objects_validated_check CHECK (object_state <> 'validated' OR (sha256 IS NOT NULL AND content_type IS NOT NULL AND byte_size IS NOT NULL AND width IS NOT NULL AND height IS NOT NULL AND validated_at IS NOT NULL)),
    CONSTRAINT "FK_stored_objects_app_users_owner_user_id" FOREIGN KEY (owner_user_id) REFERENCES app_users (id) ON DELETE RESTRICT
);

CREATE TABLE user_claims (
    id integer GENERATED BY DEFAULT AS IDENTITY,
    user_id uuid NOT NULL,
    claim_type text,
    claim_value text,
    CONSTRAINT "PK_user_claims" PRIMARY KEY (id),
    CONSTRAINT "FK_user_claims_app_users_user_id" FOREIGN KEY (user_id) REFERENCES app_users (id) ON DELETE RESTRICT
);

CREATE TABLE user_logins (
    login_provider text NOT NULL,
    provider_key text NOT NULL,
    provider_display_name text,
    user_id uuid NOT NULL,
    CONSTRAINT "PK_user_logins" PRIMARY KEY (login_provider, provider_key),
    CONSTRAINT "FK_user_logins_app_users_user_id" FOREIGN KEY (user_id) REFERENCES app_users (id) ON DELETE RESTRICT
);

CREATE TABLE user_tokens (
    user_id uuid NOT NULL,
    login_provider text NOT NULL,
    name text NOT NULL,
    value text,
    CONSTRAINT "PK_user_tokens" PRIMARY KEY (user_id, login_provider, name),
    CONSTRAINT "FK_user_tokens_app_users_user_id" FOREIGN KEY (user_id) REFERENCES app_users (id) ON DELETE RESTRICT
);

CREATE TABLE items (
    id uuid NOT NULL,
    posted_by uuid NOT NULL,
    title character varying(200) NOT NULL,
    public_description character varying(5000) NOT NULL,
    found_area text NOT NULL,
    found_time_precision text NOT NULL DEFAULT 'unknown',
    found_on date,
    found_from timestamp with time zone,
    found_until timestamp with time zone,
    found_timezone text NOT NULL DEFAULT 'Asia/Ho_Chi_Minh',
    custody_kind text NOT NULL,
    holder_user_id uuid,
    holder_point_id uuid,
    external_name text,
    external_public_address text,
    external_instructions text,
    lifecycle text NOT NULL DEFAULT 'active',
    publication_state text NOT NULL DEFAULT 'draft',
    content_version bigint NOT NULL DEFAULT 1,
    custody_version bigint NOT NULL DEFAULT 1,
    row_version bigint NOT NULL DEFAULT 1,
    document_version bigint NOT NULL DEFAULT 1,
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    updated_at timestamp with time zone NOT NULL DEFAULT (now()),
    CONSTRAINT "PK_items" PRIMARY KEY (id),
    CONSTRAINT items_area_check CHECK (btrim(found_area) <> ''),
    CONSTRAINT items_custody_check CHECK ((custody_kind = 'person' AND holder_user_id IS NOT NULL AND holder_point_id IS NULL AND external_name IS NULL AND external_public_address IS NULL AND external_instructions IS NULL) OR
(custody_kind = 'point' AND holder_user_id IS NULL AND holder_point_id IS NOT NULL AND external_name IS NULL AND external_public_address IS NULL AND external_instructions IS NULL) OR
(custody_kind = 'external' AND holder_user_id IS NULL AND holder_point_id IS NULL AND external_name IS NOT NULL AND btrim(external_name) <> '' AND external_public_address IS NOT NULL AND btrim(external_public_address) <> '')),
    CONSTRAINT items_description_check CHECK (char_length(btrim(public_description)) BETWEEN 1 AND 5000),
    CONSTRAINT items_found_time_check CHECK ((found_time_precision = 'unknown' AND found_on IS NULL AND found_from IS NULL AND found_until IS NULL) OR
(found_time_precision = 'date' AND found_on IS NOT NULL AND found_from IS NULL AND found_until IS NULL) OR
(found_time_precision = 'exact' AND found_on IS NULL AND found_from IS NOT NULL AND found_until IS NULL) OR
(found_time_precision = 'range' AND found_on IS NULL AND found_from IS NOT NULL AND found_until IS NOT NULL AND found_from <= found_until)),
    CONSTRAINT items_lifecycle_check CHECK (lifecycle IN ('active', 'returned')),
    CONSTRAINT items_publication_check CHECK (publication_state IN ('draft', 'published', 'hidden')),
    CONSTRAINT items_timezone_check CHECK (btrim(found_timezone) <> ''),
    CONSTRAINT items_title_check CHECK (char_length(btrim(title)) BETWEEN 1 AND 200),
    CONSTRAINT items_versions_check CHECK (content_version > 0 AND custody_version > 0 AND row_version > 0 AND document_version > 0),
    CONSTRAINT "FK_items_app_users_holder_user_id" FOREIGN KEY (holder_user_id) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_items_app_users_posted_by" FOREIGN KEY (posted_by) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_items_reception_points_holder_point_id" FOREIGN KEY (holder_point_id) REFERENCES reception_points (id) ON DELETE RESTRICT
);

CREATE TABLE point_staff (
    point_id uuid NOT NULL,
    user_id uuid NOT NULL,
    can_receive boolean NOT NULL,
    can_return boolean NOT NULL,
    assigned_at timestamp with time zone NOT NULL DEFAULT (now()),
    revoked_at timestamp with time zone,
    CONSTRAINT "PK_point_staff" PRIMARY KEY (point_id, user_id),
    CONSTRAINT staff_permissions_check CHECK (can_receive OR can_return),
    CONSTRAINT "FK_point_staff_app_users_user_id" FOREIGN KEY (user_id) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_point_staff_reception_points_point_id" FOREIGN KEY (point_id) REFERENCES reception_points (id) ON DELETE RESTRICT
);

CREATE TABLE role_claims (
    id integer GENERATED BY DEFAULT AS IDENTITY,
    role_id uuid NOT NULL,
    claim_type text,
    claim_value text,
    CONSTRAINT "PK_role_claims" PRIMARY KEY (id),
    CONSTRAINT "FK_role_claims_roles_role_id" FOREIGN KEY (role_id) REFERENCES roles (id) ON DELETE RESTRICT
);

CREATE TABLE user_roles (
    user_id uuid NOT NULL,
    role_id uuid NOT NULL,
    CONSTRAINT "PK_user_roles" PRIMARY KEY (user_id, role_id),
    CONSTRAINT "FK_user_roles_app_users_user_id" FOREIGN KEY (user_id) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_user_roles_roles_role_id" FOREIGN KEY (role_id) REFERENCES roles (id) ON DELETE RESTRICT
);

CREATE TABLE claims (
    id uuid NOT NULL,
    item_id uuid NOT NULL,
    claimant_user_id uuid NOT NULL,
    reviewer_user_id uuid NOT NULL,
    source_custody_version bigint NOT NULL,
    status text NOT NULL DEFAULT 'pending',
    decided_by uuid,
    decided_at timestamp with time zone,
    decision_note character varying(2000),
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    CONSTRAINT "PK_claims" PRIMARY KEY (id),
    CONSTRAINT "AK_claims_id_item_id" UNIQUE (id, item_id),
    CONSTRAINT "AK_claims_id_status" UNIQUE (id, status),
    CONSTRAINT claims_decision_check CHECK ((status = 'pending' AND decided_by IS NULL AND decided_at IS NULL) OR (status <> 'pending' AND decided_by IS NOT NULL AND decided_by = reviewer_user_id AND decided_at IS NOT NULL)),
    CONSTRAINT claims_participants_check CHECK (claimant_user_id <> reviewer_user_id),
    CONSTRAINT claims_status_check CHECK (status IN ('pending', 'approved', 'rejected')),
    CONSTRAINT claims_version_check CHECK (source_custody_version > 0),
    CONSTRAINT "FK_claims_app_users_claimant_user_id" FOREIGN KEY (claimant_user_id) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_claims_app_users_decided_by" FOREIGN KEY (decided_by) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_claims_app_users_reviewer_user_id" FOREIGN KEY (reviewer_user_id) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_claims_items_item_id" FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE RESTRICT
);

CREATE TABLE intake_requests (
    id uuid NOT NULL,
    item_id uuid NOT NULL,
    requested_by uuid NOT NULL,
    target_point_id uuid NOT NULL,
    source_custody_version bigint NOT NULL,
    status text NOT NULL DEFAULT 'pending',
    decided_by uuid,
    decided_at timestamp with time zone,
    decision_note character varying(2000),
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    CONSTRAINT "PK_intake_requests" PRIMARY KEY (id),
    CONSTRAINT "AK_intake_requests_id_item_id" UNIQUE (id, item_id),
    CONSTRAINT intake_decision_check CHECK ((status = 'pending' AND decided_by IS NULL AND decided_at IS NULL) OR (status <> 'pending' AND decided_by IS NOT NULL AND decided_at IS NOT NULL)),
    CONSTRAINT intake_status_check CHECK (status IN ('pending', 'received', 'rejected')),
    CONSTRAINT intake_version_check CHECK (source_custody_version > 0),
    CONSTRAINT "FK_intake_requests_app_users_decided_by" FOREIGN KEY (decided_by) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_intake_requests_app_users_requested_by" FOREIGN KEY (requested_by) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_intake_requests_items_item_id" FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_intake_requests_reception_points_target_point_id" FOREIGN KEY (target_point_id) REFERENCES reception_points (id) ON DELETE RESTRICT
);

CREATE TABLE item_images (
    id uuid NOT NULL,
    item_id uuid NOT NULL,
    position smallint NOT NULL,
    processed_object_id uuid,
    content_version bigint NOT NULL DEFAULT 1,
    processing_state text NOT NULL DEFAULT 'pending',
    review_state text NOT NULL DEFAULT 'pending',
    sensitive_regions jsonb,
    redaction_model_id text,
    redaction_model_revision text,
    redaction_profile text,
    reviewed_by uuid,
    reviewed_at timestamp with time zone,
    failure_code text,
    retired_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    CONSTRAINT "PK_item_images" PRIMARY KEY (id),
    CONSTRAINT "AK_item_images_id_item_id" UNIQUE (id, item_id),
    CONSTRAINT images_output_check CHECK (processing_state NOT IN ('needs_review', 'ready') OR (processed_object_id IS NOT NULL AND redaction_model_id IS NOT NULL AND redaction_model_revision IS NOT NULL AND redaction_profile IS NOT NULL)),
    CONSTRAINT images_position_check CHECK (position > 0 AND content_version > 0),
    CONSTRAINT images_processing_check CHECK (processing_state IN ('pending', 'processing', 'needs_review', 'ready', 'failed', 'rejected')),
    CONSTRAINT images_ready_check CHECK (processing_state <> 'ready' OR review_state = 'approved'),
    CONSTRAINT images_regions_check CHECK (jsonb_typeof(sensitive_regions) = 'array'),
    CONSTRAINT images_rejected_check CHECK (processing_state <> 'rejected' OR review_state = 'rejected'),
    CONSTRAINT images_review_check CHECK (review_state IN ('pending', 'approved', 'rejected')),
    CONSTRAINT images_reviewer_check CHECK ((review_state = 'pending' AND reviewed_by IS NULL AND reviewed_at IS NULL) OR (review_state IN ('approved', 'rejected') AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)),
    CONSTRAINT "FK_item_images_app_users_reviewed_by" FOREIGN KEY (reviewed_by) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_item_images_items_item_id" FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_item_images_stored_objects_processed_object_id" FOREIGN KEY (processed_object_id) REFERENCES stored_objects (id) ON DELETE RESTRICT
);

CREATE TABLE verification_questions (
    item_id uuid NOT NULL,
    slot smallint NOT NULL,
    question_text character varying(500) NOT NULL,
    CONSTRAINT "PK_verification_questions" PRIMARY KEY (item_id, slot),
    CONSTRAINT questions_slot_check CHECK (slot BETWEEN 1 AND 3),
    CONSTRAINT questions_text_check CHECK (char_length(btrim(question_text)) BETWEEN 1 AND 500),
    CONSTRAINT "FK_verification_questions_items_item_id" FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE RESTRICT
);

CREATE TABLE claim_answers (
    claim_id uuid NOT NULL,
    slot smallint NOT NULL,
    question_text_snapshot character varying(500) NOT NULL,
    answer_text character varying(2000),
    CONSTRAINT "PK_claim_answers" PRIMARY KEY (claim_id, slot),
    CONSTRAINT answers_question_check CHECK (char_length(btrim(question_text_snapshot)) BETWEEN 1 AND 500),
    CONSTRAINT answers_slot_check CHECK (slot BETWEEN 1 AND 3),
    CONSTRAINT answers_text_check CHECK (char_length(btrim(answer_text)) BETWEEN 1 AND 2000),
    CONSTRAINT "FK_claim_answers_claims_claim_id" FOREIGN KEY (claim_id) REFERENCES claims (id) ON DELETE RESTRICT
);

CREATE TABLE conversations (
    claim_id uuid NOT NULL,
    approval_status text NOT NULL DEFAULT 'approved',
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    CONSTRAINT "PK_conversations" PRIMARY KEY (claim_id),
    CONSTRAINT conversations_approval_check CHECK (approval_status = 'approved'),
    CONSTRAINT "FK_conversations_claims_claim_id_approval_status" FOREIGN KEY (claim_id, approval_status) REFERENCES claims (id, status) ON DELETE RESTRICT
);

CREATE TABLE custody_events (
    id uuid NOT NULL,
    item_id uuid NOT NULL,
    event_kind text NOT NULL,
    custody_version bigint NOT NULL,
    actor_user_id uuid NOT NULL,
    intake_request_id uuid,
    claim_id uuid,
    recipient_user_id uuid,
    from_custody jsonb,
    to_custody jsonb,
    verification_note character varying(2000),
    occurred_at timestamp with time zone NOT NULL,
    recorded_at timestamp with time zone NOT NULL DEFAULT (now()),
    CONSTRAINT "PK_custody_events" PRIMARY KEY (id),
    CONSTRAINT custody_event_check CHECK ((event_kind = 'registered' AND from_custody IS NULL AND to_custody IS NOT NULL AND intake_request_id IS NULL AND claim_id IS NULL AND recipient_user_id IS NULL) OR
(event_kind = 'received' AND from_custody IS NOT NULL AND to_custody IS NOT NULL AND intake_request_id IS NOT NULL AND claim_id IS NULL AND recipient_user_id IS NULL) OR
(event_kind = 'returned' AND from_custody IS NOT NULL AND to_custody IS NULL AND intake_request_id IS NULL)),
    CONSTRAINT custody_from_check CHECK (jsonb_typeof(from_custody) = 'object'),
    CONSTRAINT custody_to_check CHECK (jsonb_typeof(to_custody) = 'object'),
    CONSTRAINT custody_version_check CHECK (custody_version > 0),
    CONSTRAINT "FK_custody_events_app_users_actor_user_id" FOREIGN KEY (actor_user_id) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_custody_events_app_users_recipient_user_id" FOREIGN KEY (recipient_user_id) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_custody_events_claims_claim_id_item_id" FOREIGN KEY (claim_id, item_id) REFERENCES claims (id, item_id) ON DELETE RESTRICT,
    CONSTRAINT "FK_custody_events_intake_requests_intake_request_id_item_id" FOREIGN KEY (intake_request_id, item_id) REFERENCES intake_requests (id, item_id) ON DELETE RESTRICT,
    CONSTRAINT "FK_custody_events_items_item_id" FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE RESTRICT
);

CREATE TABLE ai_jobs (
    id uuid NOT NULL,
    item_id uuid NOT NULL,
    image_id uuid,
    job_kind text NOT NULL,
    source_version bigint NOT NULL,
    source_sha256 text NOT NULL,
    model_id text NOT NULL,
    model_revision text NOT NULL,
    processing_profile text NOT NULL,
    status text NOT NULL DEFAULT 'pending',
    attempts integer NOT NULL DEFAULT 0,
    max_attempts integer NOT NULL,
    next_attempt_at timestamp with time zone NOT NULL DEFAULT (now()),
    lease_token uuid,
    lease_until timestamp with time zone,
    last_error_code text,
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    finished_at timestamp with time zone,
    CONSTRAINT "PK_ai_jobs" PRIMARY KEY (id),
    CONSTRAINT jobs_attempts_check CHECK (attempts >= 0 AND max_attempts > 0 AND attempts <= max_attempts),
    CONSTRAINT jobs_finished_check CHECK ((status IN ('succeeded', 'failed', 'obsolete')) = (finished_at IS NOT NULL)),
    CONSTRAINT jobs_kind_check CHECK ((job_kind = 'embed_text' AND image_id IS NULL) OR (job_kind = 'embed_image' AND image_id IS NOT NULL)),
    CONSTRAINT jobs_lease_check CHECK ((status = 'running' AND lease_token IS NOT NULL AND lease_until IS NOT NULL) OR (status <> 'running' AND lease_token IS NULL AND lease_until IS NULL)),
    CONSTRAINT jobs_model_check CHECK (btrim(model_id) <> '' AND btrim(model_revision) <> '' AND btrim(processing_profile) <> ''),
    CONSTRAINT jobs_source_check CHECK (source_version > 0 AND source_sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT jobs_status_check CHECK (status IN ('pending', 'running', 'retry', 'succeeded', 'failed', 'obsolete')),
    CONSTRAINT "FK_ai_jobs_item_images_image_id_item_id" FOREIGN KEY (image_id, item_id) REFERENCES item_images (id, item_id) ON DELETE RESTRICT,
    CONSTRAINT "FK_ai_jobs_items_item_id" FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE RESTRICT
);

CREATE TABLE messages (
    id uuid NOT NULL,
    conversation_id uuid NOT NULL,
    sender_user_id uuid NOT NULL,
    client_message_id uuid NOT NULL,
    message_sequence bigint GENERATED ALWAYS AS IDENTITY,
    body character varying(4000) NOT NULL,
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    CONSTRAINT "PK_messages" PRIMARY KEY (id),
    CONSTRAINT messages_body_check CHECK (char_length(btrim(body)) BETWEEN 1 AND 4000),
    CONSTRAINT "FK_messages_app_users_sender_user_id" FOREIGN KEY (sender_user_id) REFERENCES app_users (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_messages_conversations_conversation_id" FOREIGN KEY (conversation_id) REFERENCES conversations (claim_id) ON DELETE RESTRICT
);

CREATE INDEX "IX_ai_jobs_image_id_item_id" ON ai_jobs (image_id, item_id);

CREATE UNIQUE INDEX "IX_ai_jobs_image_id_source_version_job_kind_model_id_model_rev~" ON ai_jobs (image_id, source_version, job_kind, model_id, model_revision, processing_profile) WHERE image_id IS NOT NULL;

CREATE UNIQUE INDEX "IX_ai_jobs_item_id_source_version_job_kind_model_id_model_revi~" ON ai_jobs (item_id, source_version, job_kind, model_id, model_revision, processing_profile) WHERE image_id IS NULL;

CREATE INDEX "IX_ai_jobs_lease_until" ON ai_jobs (lease_until) WHERE status = 'running';

CREATE INDEX "IX_ai_jobs_next_attempt_at_id" ON ai_jobs (next_attempt_at, id) WHERE status IN ('pending', 'retry');

CREATE UNIQUE INDEX "EmailIndex" ON app_users (normalized_email) WHERE normalized_email IS NOT NULL;

CREATE UNIQUE INDEX "UserNameIndex" ON app_users (normalized_user_name);

CREATE INDEX "IX_claims_claimant_user_id_created_at" ON claims (claimant_user_id, created_at DESC);

CREATE INDEX "IX_claims_decided_by" ON claims (decided_by);

CREATE INDEX "IX_claims_item_id_status_created_at" ON claims (item_id, status, created_at);

CREATE INDEX "IX_claims_reviewer_user_id_status_created_at" ON claims (reviewer_user_id, status, created_at);

CREATE UNIQUE INDEX "IX_conversations_claim_id_approval_status" ON conversations (claim_id, approval_status);

CREATE UNIQUE INDEX custody_one_registration ON custody_events (item_id) WHERE event_kind = 'registered';

CREATE UNIQUE INDEX custody_one_return ON custody_events (item_id) WHERE event_kind = 'returned';

CREATE INDEX "IX_custody_events_actor_user_id" ON custody_events (actor_user_id);

CREATE INDEX "IX_custody_events_claim_id_item_id" ON custody_events (claim_id, item_id);

CREATE UNIQUE INDEX "IX_custody_events_intake_request_id" ON custody_events (intake_request_id);

CREATE INDEX "IX_custody_events_intake_request_id_item_id" ON custody_events (intake_request_id, item_id);

CREATE UNIQUE INDEX "IX_custody_events_item_id_custody_version" ON custody_events (item_id, custody_version);

CREATE INDEX "IX_custody_events_item_id_occurred_at_id" ON custody_events (item_id, occurred_at, id);

CREATE INDEX "IX_custody_events_recipient_user_id" ON custody_events (recipient_user_id);

CREATE UNIQUE INDEX "IX_index_outbox_item_id_document_version" ON index_outbox (item_id, document_version);

CREATE INDEX "IX_index_outbox_lease_until" ON index_outbox (lease_until) WHERE status = 'running';

CREATE INDEX "IX_index_outbox_next_attempt_at_id" ON index_outbox (next_attempt_at, id) WHERE status IN ('pending', 'retry');

CREATE INDEX "IX_intake_requests_decided_by" ON intake_requests (decided_by);

CREATE INDEX "IX_intake_requests_item_id_status" ON intake_requests (item_id, status);

CREATE INDEX "IX_intake_requests_requested_by_created_at" ON intake_requests (requested_by, created_at DESC);

CREATE INDEX "IX_intake_requests_target_point_id_status_created_at" ON intake_requests (target_point_id, status, created_at);

CREATE UNIQUE INDEX "IX_item_images_item_id_position" ON item_images (item_id, position) WHERE retired_at IS NULL;

CREATE UNIQUE INDEX "IX_item_images_processed_object_id" ON item_images (processed_object_id);

CREATE INDEX "IX_item_images_reviewed_by" ON item_images (reviewed_by);

CREATE INDEX "IX_items_created_at_id" ON items (created_at DESC, id) WHERE publication_state = 'published' AND lifecycle = 'active';

CREATE INDEX "IX_items_found_from_found_until" ON items (found_from, found_until) WHERE found_from IS NOT NULL;

CREATE INDEX "IX_items_found_on" ON items (found_on) WHERE found_on IS NOT NULL;

CREATE INDEX "IX_items_holder_point_id" ON items (holder_point_id);

CREATE INDEX "IX_items_holder_user_id" ON items (holder_user_id);

CREATE INDEX "IX_items_posted_by_created_at" ON items (posted_by, created_at DESC);

CREATE INDEX "IX_messages_conversation_id_message_sequence" ON messages (conversation_id, message_sequence);

CREATE UNIQUE INDEX "IX_messages_conversation_id_sender_user_id_client_message_id" ON messages (conversation_id, sender_user_id, client_message_id);

CREATE UNIQUE INDEX "IX_messages_message_sequence" ON messages (message_sequence);

CREATE INDEX "IX_messages_sender_user_id" ON messages (sender_user_id);

CREATE INDEX "IX_point_staff_user_id" ON point_staff (user_id) WHERE revoked_at IS NULL;

CREATE INDEX "IX_reception_points_name_id" ON reception_points (name, id) WHERE active;

CREATE INDEX "IX_role_claims_role_id" ON role_claims (role_id);

CREATE UNIQUE INDEX "RoleNameIndex" ON roles (normalized_name);

CREATE UNIQUE INDEX "IX_stored_objects_bucket_object_key" ON stored_objects (bucket, object_key);

CREATE INDEX "IX_stored_objects_cleanup_next_at_expires_at" ON stored_objects (cleanup_next_at, expires_at) WHERE object_state <> 'deleted';

CREATE INDEX "IX_stored_objects_owner_user_id" ON stored_objects (owner_user_id);

CREATE INDEX "IX_user_claims_user_id" ON user_claims (user_id);

CREATE INDEX "IX_user_logins_user_id" ON user_logins (user_id);

CREATE INDEX "IX_user_roles_role_id" ON user_roles (role_id);

INSERT INTO "__EFMigrationsHistory" ("MigrationId", "ProductVersion")
VALUES ('20261024035503_InitialIdentityAndDomain', '10.0.13');


ALTER TABLE items DROP CONSTRAINT items_lifecycle_check;

ALTER TABLE items ADD CONSTRAINT items_lifecycle_check CHECK (lifecycle IN ('active', 'returned', 'deleted'));

INSERT INTO "__EFMigrationsHistory" ("MigrationId", "ProductVersion")
VALUES ('20261030080748_AddItemDeletion', '10.0.13');


ALTER TABLE item_images ADD original_embedding jsonb;

INSERT INTO "__EFMigrationsHistory" ("MigrationId", "ProductVersion")
VALUES ('20261104143626_AddOriginalImageEmbedding', '10.0.13');


ALTER TABLE idempotency_keys DROP CONSTRAINT idempotency_resource_check;

CREATE TABLE saved_searches (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    text character varying(2000),
    area character varying(200),
    "from" date,
    until date,
    lost_at timestamp with time zone,
    image_embeddings jsonb NOT NULL,
    model_id text NOT NULL,
    model_revision text NOT NULL,
    dimensions integer NOT NULL,
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    next_check_at timestamp with time zone NOT NULL,
    after_item_id uuid,
    last_checked_at timestamp with time zone,
    needs_refresh boolean NOT NULL,
    lease_token uuid,
    lease_until timestamp with time zone,
    CONSTRAINT "PK_saved_searches" PRIMARY KEY (id),
    CONSTRAINT saved_search_dates_check CHECK ("from" IS NULL OR until IS NULL OR "from" <= until),
    CONSTRAINT saved_search_images_check CHECK (jsonb_typeof(image_embeddings) = 'array' AND jsonb_array_length(image_embeddings) <= 3),
    CONSTRAINT saved_search_input_check CHECK ((text IS NOT NULL AND char_length(btrim(text)) BETWEEN 1 AND 2000) OR jsonb_array_length(image_embeddings) > 0),
    CONSTRAINT saved_search_lease_check CHECK ((lease_token IS NULL) = (lease_until IS NULL)),
    CONSTRAINT "FK_saved_searches_app_users_user_id" FOREIGN KEY (user_id) REFERENCES app_users (id) ON DELETE RESTRICT
);

CREATE TABLE saved_search_matches (
    saved_search_id uuid NOT NULL,
    item_id uuid NOT NULL,
    document_version bigint NOT NULL,
    score double precision NOT NULL,
    created_at timestamp with time zone NOT NULL DEFAULT (now()),
    read_at timestamp with time zone,
    CONSTRAINT "PK_saved_search_matches" PRIMARY KEY (saved_search_id, item_id),
    CONSTRAINT saved_search_match_score_check CHECK (score >= 0.85 AND score <= 1 AND document_version > 0),
    CONSTRAINT "FK_saved_search_matches_items_item_id" FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE RESTRICT,
    CONSTRAINT "FK_saved_search_matches_saved_searches_saved_search_id" FOREIGN KEY (saved_search_id) REFERENCES saved_searches (id) ON DELETE RESTRICT
);

ALTER TABLE idempotency_keys ADD CONSTRAINT idempotency_resource_check CHECK (resource_type IN ('item', 'image', 'claim', 'intake', 'custody_event', 'saved_search'));

CREATE INDEX "IX_saved_search_matches_item_id" ON saved_search_matches (item_id);

CREATE INDEX "IX_saved_searches_next_check_at_id" ON saved_searches (next_check_at, id) WHERE NOT needs_refresh;

CREATE INDEX "IX_saved_searches_user_id_created_at" ON saved_searches (user_id, created_at);

INSERT INTO "__EFMigrationsHistory" ("MigrationId", "ProductVersion")
VALUES ('20261107212731_AddSavedSearches', '10.0.13');

