-- IF-4B.2 candidate: apply ONLY to generated disposable lifecycle test DBs.
-- Uses the existing audited request actor; this is not a permission engine.
CREATE FUNCTION fc_inbox.guard_receipt_review() RETURNS trigger
LANGUAGE plpgsql SECURITY INVOKER
SET search_path = pg_catalog, public, fc_inbox
AS $$
DECLARE
    link fc_inbox.dispatches%ROWTYPE;
    item fc_inbox.work_items%ROWTYPE;
    receipt fc_inbox.receipts%ROWTYPE;
    source_marked boolean;
BEGIN
    source_marked := COALESCE(NEW.client_op_id LIKE 'if:%', false);
    IF TG_OP = 'UPDATE' THEN
        source_marked := source_marked OR COALESCE(OLD.client_op_id LIKE 'if:%', false);
        SELECT * INTO link FROM fc_inbox.dispatches
            WHERE tenant_id = OLD.tenant_id AND submission_id = OLD.id;
    ELSE
        SELECT * INTO link FROM fc_inbox.dispatches
            WHERE tenant_id = NEW.tenant_id AND submission_id = NEW.id;
    END IF;
    IF link.submission_id IS NULL AND NOT source_marked THEN
        RETURN NEW;  -- ordinary existing deployment submissions retain their behavior
    END IF;
    IF TG_OP = 'UPDATE' THEN
        IF ROW(NEW.tenant_id,NEW.id,NEW.design_id,NEW.deployment_id,NEW.kind,NEW.target_kind,
               NEW.target_id,NEW.payload,NEW.base_updated_at,NEW.submitted_by,NEW.client_op_id)
           IS DISTINCT FROM
           ROW(OLD.tenant_id,OLD.id,OLD.design_id,OLD.deployment_id,OLD.kind,OLD.target_kind,
               OLD.target_id,OLD.payload,OLD.base_updated_at,OLD.submitted_by,OLD.client_op_id)
           OR (OLD.status IN ('ACCEPTED','REJECTED') AND NEW.status IS DISTINCT FROM OLD.status) THEN
            RAISE EXCEPTION 'Receipt-backed submission provenance is immutable'
                USING ERRCODE = 'PIF01', CONSTRAINT = 'if_receipt_review_guard';
        END IF;
    END IF;
    IF NEW.status NOT IN ('ACCEPTED','REJECTED') THEN
        RETURN NEW;  -- link is inserted after the pending submission and evidence
    END IF;
    IF link.submission_id IS NULL THEN
        RAISE EXCEPTION 'Receipt-backed review requires its retained source link'
            USING ERRCODE = 'PIF01', CONSTRAINT = 'if_receipt_review_guard';
    END IF;
    -- Generic acceptance locks design then submission before reaching here;
    -- receipt wrappers match that order before locking work item/receipt.
    SELECT * INTO receipt FROM fc_inbox.receipts
        WHERE tenant_id = NEW.tenant_id AND id = link.receipt_id FOR UPDATE;
    -- Read immutable assignment fields without a work-item row lock. Generic
    -- acceptance already holds the target lock; forward holds work-item then
    -- target, so locking work-item here would introduce the opposite order.
    -- App grants permit only active to change; evaluate it after receipt wait.
    SELECT * INTO item FROM fc_inbox.work_items
        WHERE tenant_id = NEW.tenant_id AND id = link.work_item_id;
    IF item.id IS NULL OR receipt.id IS NULL
       OR NEW.tenant_id::text IS DISTINCT FROM NULLIF(current_setting('app.tenant_id',true),'')
       OR NEW.reviewed_by IS DISTINCT FROM item.reviewer_user_id
       OR NEW.reviewed_by IS NOT DISTINCT FROM item.assigned_user_id
       OR NEW.reviewed_by::text IS DISTINCT FROM NULLIF(current_setting('app.user_id',true),'')
       OR NOT EXISTS (SELECT 1 FROM public.users u WHERE u.id = NEW.reviewed_by
                      AND u.tenant_id = NEW.tenant_id AND u.is_active AND NOT u.is_deleted)
       OR NEW.submitted_by IS DISTINCT FROM item.assigned_user_id
       OR ROW(NEW.design_id,NEW.deployment_id,NEW.target_id,NEW.kind,NEW.target_kind)
          IS DISTINCT FROM ROW(item.design_id,item.deployment_id,item.target_id,'ASSET_POSITION'::text,'asset'::text)
       OR ROW(receipt.connection_id,receipt.project_id,receipt.form_id,receipt.form_version)
          IS DISTINCT FROM ROW(item.connection_id,item.project_id,item.form_id,item.form_version) THEN
        RAISE EXCEPTION 'Receipt review requires its current assigned reviewer and matching source'
            USING ERRCODE = 'PIF01', CONSTRAINT = 'if_receipt_review_guard';
    END IF;
    IF NEW.status = 'ACCEPTED' AND
       (NOT item.active OR receipt.status <> 'RECEIVED' OR cardinality(receipt.issues) <> 0) THEN
        RAISE EXCEPTION 'Only active, complete and conflict-free receipt work can be accepted'
            USING ERRCODE = 'PIF01', CONSTRAINT = 'if_receipt_review_guard';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION fc_inbox.guard_receipt_review() FROM PUBLIC;
CREATE TRIGGER if_receipt_review_guard
BEFORE INSERT OR UPDATE ON public.field_submissions
FOR EACH ROW EXECUTE FUNCTION fc_inbox.guard_receipt_review();
