-- psql -X -v ON_ERROR_STOP=1 -v operation=grant|revoke -v slot=N -v member_id=UUID -v owner_id=UUID
BEGIN;
CREATE FUNCTION pg_temp.change_invited_etf_seat(operation text, slot_number smallint, member uuid, operator_id uuid)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    assignment public.invited_etf_seat_assignments%ROWTYPE;
BEGIN
    IF current_database() <> 'lagrange_invited_synthetic' OR current_user <> 'migration_owner'
       OR operation NOT IN ('grant', 'revoke') OR slot_number NOT BETWEEN 1 AND 5 THEN
        RAISE EXCEPTION 'invalid member seat operation or database';
    END IF;
    IF NOT EXISTS (SELECT FROM public.user_roles WHERE user_id = operator_id AND role_id = 'owner') THEN
        RAISE EXCEPTION 'an existing trial Owner identity is required';
    END IF;
    PERFORM set_config('app.actor_user_id', operator_id::text, true);
    PERFORM pg_advisory_xact_lock(190345720, 2);
    SELECT * INTO assignment FROM public.invited_etf_seat_assignments
    WHERE slot = slot_number AND revoked_at IS NULL FOR UPDATE;
    IF FOUND AND assignment.user_id <> member THEN
        RAISE EXCEPTION 'slot belongs to a different member';
    END IF;
    IF operation = 'revoke' THEN
        UPDATE public.invited_etf_access_grants
        SET revoked_at = now(), revoked_by_user_id = operator_id
        WHERE seat_assignment_id = assignment.id AND revoked_at IS NULL;
        UPDATE public.invited_etf_seat_assignments
        SET revoked_at = now(), revoked_by_user_id = operator_id WHERE id = assignment.id;
        RETURN;
    END IF;
    IF NOT EXISTS (SELECT FROM public.invitations
                   WHERE user_id = operator_id AND redeemed_by_user_id = member
                     AND status = 'REDEEMED' AND role_id = 'member')
       OR NOT EXISTS (SELECT FROM public.user_roles WHERE user_id = member AND role_id = 'member')
       OR EXISTS (SELECT FROM public.user_roles WHERE user_id = member AND role_id = 'owner') THEN
        RAISE EXCEPTION 'the trial Member must redeem the Owner invitation first';
    END IF;
    IF assignment.id IS NULL THEN
        INSERT INTO public.invited_etf_seat_assignments(slot, user_id, granted_by_user_id)
        VALUES (slot_number, member, operator_id) RETURNING * INTO assignment;
    END IF;
    INSERT INTO public.invited_etf_access_grants(seat_assignment_id, user_id, dataset_version, use_kind, granted_by_user_id)
        SELECT assignment.id, member, 'invited-synthetic-etf-v1', purpose, operator_id
        FROM (VALUES ('recommendation'), ('backtest')) AS uses(purpose)
        ON CONFLICT (seat_assignment_id, dataset_version, use_kind) WHERE revoked_at IS NULL DO NOTHING;
END
$$;
SELECT pg_temp.change_invited_etf_seat(:'operation', :'slot'::smallint, :'member_id'::uuid, :'owner_id'::uuid);
COMMIT;
