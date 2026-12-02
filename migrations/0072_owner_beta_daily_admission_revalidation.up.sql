-- Preserve the publication gate and expose only the exact transient race where
-- a still-valid run is revalidated while a new admission poll is in flight.
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

DO $migration$
DECLARE
    definition text := pg_get_functiondef('public.daily_0060_gate(uuid)'::regprocedure);
    old_gate constant text := $old_gate$    IF NOT public.daily_0060_admission_usable(c,r.daily_pins->>'admission_sha256',true) THEN RAISE EXCEPTION 'daily admission unavailable' USING ERRCODE='23514'; END IF;
    expected:=public.daily_0060_expected(c);$old_gate$;
    new_gate constant text := $new_gate$    IF NOT public.daily_0060_admission_usable(c,r.daily_pins->>'admission_sha256',true) THEN
        expected:=public.daily_0060_expected(c);
        IF expected IS NOT NULL AND expected=r.as_of AND expected>=c.first_auto_session
           AND j.locked_at>clock_timestamp()-make_interval(secs=>c.lease_seconds)
           AND public.daily_0060_admission_usable(c,r.daily_pins->>'admission_sha256',false)
           AND EXISTS (
               SELECT 1
               FROM public.owner_beta_daily_admissions pinned
               JOIN public.owner_beta_daily_reservations reservation
                 ON reservation.admission_sha256=pinned.admission_sha256
               JOIN public.owner_beta_daily_poll_state poll_state
                 ON poll_state.stage='ADMISSION'
               JOIN public.owner_beta_daily_poll_receipts revalidation
                 ON revalidation.receipt_id=poll_state.latest_receipt_id
               JOIN LATERAL (
                   SELECT prior.owner_user_id,prior.policy_sha256,prior.activation_epoch,
                          prior.result_code,prior.completed_at,prior.admission_sha256,prior.event_sha256
                   FROM public.owner_beta_daily_poll_receipts prior
                   WHERE prior.stage='ADMISSION'
                     AND (prior.started_at,prior.receipt_id)<
                         (revalidation.started_at,revalidation.receipt_id)
                   ORDER BY prior.started_at DESC,prior.receipt_id DESC
                   LIMIT 1
               ) previous ON true
               WHERE pinned.admission_sha256=r.daily_pins->>'admission_sha256'
                 AND pinned.owner_user_id=c.owner_user_id
                 AND pinned.policy_sha256=c.policy_sha256
                 AND pinned.range_end=expected
                 AND reservation.run_id=r.id
                 AND reservation.job_id=j.id
                 AND reservation.owner_user_id=c.owner_user_id
                 AND poll_state.verified_admission_sha256 IS NULL
                 AND poll_state.source_frontier_sha256 IS NULL
                 AND poll_state.last_completed_at IS NULL
                 AND poll_state.last_result_code IS NULL
                 AND revalidation.stage='ADMISSION'
                 AND revalidation.owner_user_id=c.owner_user_id
                 AND revalidation.policy_sha256=c.policy_sha256
                 AND revalidation.activation_epoch=c.activation_epoch
                 AND revalidation.completed_at IS NULL
                 AND revalidation.result_code IS NULL
                 AND revalidation.started_at>reservation.created_at
                 AND EXISTS (
                     SELECT 1
                     FROM public.owner_beta_daily_poll_receipts verified_at_reservation
                     WHERE verified_at_reservation.stage='ADMISSION'
                       AND verified_at_reservation.owner_user_id=c.owner_user_id
                       AND verified_at_reservation.policy_sha256=c.policy_sha256
                       AND verified_at_reservation.activation_epoch=c.activation_epoch
                       AND verified_at_reservation.result_code='VERIFIED'
                       AND verified_at_reservation.completed_at<=reservation.created_at
                       AND verified_at_reservation.completed_at>=reservation.created_at-interval '180 seconds'
                       AND verified_at_reservation.admission_sha256=pinned.admission_sha256
                 )
                 AND previous.owner_user_id=c.owner_user_id
                 AND previous.policy_sha256=c.policy_sha256
                 AND previous.activation_epoch=c.activation_epoch
                 AND previous.result_code='VERIFIED'
                 AND previous.completed_at IS NOT NULL
                 AND previous.completed_at<=revalidation.started_at
                 AND previous.admission_sha256=pinned.admission_sha256
                 AND previous.event_sha256 IS NULL
                 AND NOT EXISTS (
                     SELECT 1
                     FROM public.owner_beta_daily_admissions newer
                     WHERE newer.owner_user_id=c.owner_user_id
                       AND newer.policy_sha256=c.policy_sha256
                       AND newer.range_end>pinned.range_end
                       AND public.daily_0060_admission_usable(c,newer.admission_sha256,false)
                 )
           )
        THEN RAISE EXCEPTION 'daily admission revalidation in progress' USING ERRCODE='LR001'; END IF;
        RAISE EXCEPTION 'daily admission unavailable' USING ERRCODE='23514';
    END IF;
    expected:=public.daily_0060_expected(c);$new_gate$;
BEGIN
    IF (length(definition)-length(replace(definition,old_gate,''))) <> length(old_gate)
       OR strpos(definition,new_gate) <> 0
    THEN
        RAISE EXCEPTION '0072 unexpected Daily publication gate predecessor' USING ERRCODE='55000';
    END IF;
    IF (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex')
        FROM pg_proc WHERE oid='public.daily_0060_gate(uuid)'::regprocedure)
       IS DISTINCT FROM '5c4615715e27aa90281a4c62c58784e7dcf69fc53d281c8354bcae97dc61481f'
    THEN
        RAISE EXCEPTION '0072 Daily publication gate predecessor body mismatch' USING ERRCODE='55000';
    END IF;
    EXECUTE replace(definition,old_gate,new_gate);
    IF (SELECT encode(sha256(convert_to(prosrc,'UTF8')),'hex')
        FROM pg_proc WHERE oid='public.daily_0060_gate(uuid)'::regprocedure)
       IS DISTINCT FROM 'ec5d359d4a5249ba46fba6549aa2d000454c6ca4791e207796fa0c5aa940b67c'
    THEN
        RAISE EXCEPTION '0072 Daily publication gate replacement body mismatch' USING ERRCODE='55000';
    END IF;
END
$migration$;
