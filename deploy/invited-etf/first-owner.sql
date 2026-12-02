-- Run interactively inside the isolated migration container with the Owner's verified OIDC identity.
\prompt 'Auth0 subject for this application: ' oidc_subject
\prompt 'Verified Owner email: ' owner_email
BEGIN;
SELECT pg_advisory_xact_lock(190345720, 2);
CREATE FUNCTION pg_temp.bind_first_trial_owner(issuer text, subject text, email text)
RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    uid uuid;
BEGIN
    IF current_database() <> 'lagrange_invited_synthetic' OR current_user <> 'migration_owner'
       OR issuer !~ '^https://[a-zA-Z0-9.-]+/$' OR btrim(subject) = ''
       OR btrim(email) !~ '^[^[:space:]@]+@[^[:space:]@]+$' THEN
        RAISE EXCEPTION 'invalid trial database or OIDC identity';
    END IF;
    -- Migration 0044 seeds this non-login service identity before enrollment.
    IF EXISTS (SELECT FROM public.users u WHERE
               (u.id, u.issuer, u.subject) IS DISTINCT FROM
               ('00000000-0000-4000-8000-000000000042'::uuid,
                'urn:lagrange:internal'::text, 'candidate-scheduler-v1'::text))
       OR EXISTS (SELECT FROM public.user_roles WHERE role_id = 'owner') THEN
        RAISE EXCEPTION 'the trial already has an enrolled identity';
    END IF;
    INSERT INTO public.users (issuer, subject, email) VALUES (issuer, subject, lower(btrim(email)))
    RETURNING id INTO uid;
    INSERT INTO public.user_roles (user_id, role_id) VALUES (uid, 'owner');
    RETURN uid;
END
$$;
SELECT pg_temp.bind_first_trial_owner(:'issuer', :'oidc_subject', :'owner_email') AS trial_owner_id;
COMMIT;
