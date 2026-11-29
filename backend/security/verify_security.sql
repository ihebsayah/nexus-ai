-- Read-only assertions after an independently approved security deployment.
-- Execute in a READ ONLY transaction. Missing roles/relations are a failed precondition.
WITH
runtime_roles(role_name) AS (VALUES ('nexus_app'), ('nexus_tool')),
roles(role_name) AS (VALUES ('nexus_owner'), ('nexus_app'), ('nexus_tool')),
objects(object_name, is_view) AS (VALUES
    ('customers', false), ('orders', false), ('shipment_events', false),
    ('audit_events', false), ('alembic_version', false),
    ('v_customers', true), ('v_orders', true), ('v_shipment_events', true)
),
writer_columns(column_name) AS (VALUES
    ('request_id'), ('event_type'), ('actor_id'), ('tool_name'), ('args_hash'),
    ('decision'), ('row_count'), ('latency_ms'), ('model'), ('error_code'), ('created_at')
),
view_contract(view_name, source_name, columns, types) AS (VALUES
    ('v_customers', 'customers', ARRAY['id','name','email'], ARRAY['uuid','text','text']),
    ('v_orders', 'orders', ARRAY['id','customer_id','status','created_at','expected_delivery_at'],
     ARRAY['uuid','uuid','text','timestamp with time zone','timestamp with time zone']),
    ('v_shipment_events', 'shipment_events', ARRAY['id','order_id','event_type','occurred_at'],
     ARRAY['uuid','uuid','text','timestamp with time zone'])
),
-- NULL means object defaults, while an explicitly empty array means no entries.
-- Expand one ACL item at a time: aclexplode('{}') raises on a zero-dimensional array.
-- Indexes have no independent grantable ACL; their table privileges are checked below.
relation_acl_entries AS (
    SELECT c.relname, a.*
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace,
      LATERAL unnest(coalesce(c.relacl,
        acldefault((CASE WHEN c.relkind = 'S' THEN 's' ELSE 'r' END)::"char", c.relowner))) item(acl),
      LATERAL aclexplode(ARRAY[item.acl]) a
    WHERE n.nspname = 'public' AND c.relkind IN ('r','p','v','m','f','S')
),
column_acl_entries AS (
    SELECT c.relname, p.attname, a.*
    FROM pg_attribute p JOIN pg_class c ON c.oid = p.attrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace,
      LATERAL unnest(coalesce(p.attacl, acldefault('c', c.relowner))) item(acl),
      LATERAL aclexplode(ARRAY[item.acl]) a
    WHERE n.nspname = 'public' AND c.relkind IN ('r','p','v','m','f')
      AND p.attnum > 0 AND NOT p.attisdropped
),
view_definitions AS (
    SELECT v.view_name, pg_get_viewdef(c.oid, true) AS definition
    FROM view_contract v JOIN pg_namespace n ON n.nspname = 'public'
      JOIN pg_class c ON c.relnamespace = n.oid AND c.relname = v.view_name AND c.relkind = 'v'
),
-- A closed projection grammar, not whitespace/qualification stripping:
-- SELECT ordered plain column references FROM one approved relation, then semicolon.
-- Every non-whitespace character is tokenized; expressions, aliases, joins, filters,
-- comments, extra clauses and extra statements cannot disappear during comparison.
view_structure AS (
    SELECT v.view_name, EXISTS (
        SELECT 1
        FROM (VALUES (''), (v.source_name || '.'), ('public.' || v.source_name || '.')) cp(prefix)
        CROSS JOIN (VALUES (''), ('public.')) sp(prefix)
        WHERE ARRAY(
            SELECT lower(m.token[1]) FROM regexp_matches(d.definition,
              '([A-Za-z_][A-Za-z_0-9]*|[^[:space:]])', 'g') WITH ORDINALITY m(token, position)
            ORDER BY m.position
        ) = ARRAY(
            SELECT lower(m.token[1]) FROM regexp_matches(
              'SELECT ' || (SELECT string_agg(cp.prefix || f.col, ', ' ORDER BY f.position)
                           FROM unnest(v.columns) WITH ORDINALITY f(col, position))
                || ' FROM ' || sp.prefix || v.source_name || ';',
              '([A-Za-z_][A-Za-z_0-9]*|[^[:space:]])', 'g') WITH ORDINALITY m(token, position)
            ORDER BY m.position
        )
    ) AS exact_projection
    FROM view_contract v LEFT JOIN view_definitions d ON d.view_name = v.view_name
),
checks(check_name, ok) AS (
    SELECT 'target_database', current_database() = 'nexus_ai'
    UNION ALL SELECT 'server_major_16', current_setting('server_version_num')::integer / 10000 = 16
    UNION ALL SELECT 'database_owner_unchanged',
        (SELECT pg_get_userbyid(datdba) = 'postgres' FROM pg_database WHERE datname = current_database())
    UNION ALL SELECT 'three_safe_roles',
        (SELECT count(*) = 3 AND bool_and(NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolinherit OR rolreplication OR rolbypassrls))
         FROM pg_roles WHERE rolname IN (SELECT role_name FROM roles))
    UNION ALL SELECT 'owner_cannot_login', NOT (SELECT rolcanlogin FROM pg_roles WHERE rolname = 'nexus_owner')
    UNION ALL SELECT 'no_memberships_in_either_direction', NOT EXISTS (
        SELECT 1 FROM pg_auth_members m
        WHERE m.roleid IN (SELECT oid FROM pg_roles WHERE rolname IN (SELECT role_name FROM roles))
           OR m.member IN (SELECT oid FROM pg_roles WHERE rolname IN (SELECT role_name FROM roles))
    )
    UNION ALL SELECT 'designated_object_ownership', (
        SELECT count(*) = 9 AND bool_and(pg_get_userbyid(c.relowner) = 'nexus_owner')
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND
            (c.relname IN (SELECT object_name FROM objects) OR c.relname = 'audit_events_id_seq')
    )
    UNION ALL SELECT 'public_relation_count',
        (SELECT count(*) = 22 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public')
    UNION ALL SELECT 'no_public_functions',
        NOT EXISTS (SELECT 1 FROM pg_proc WHERE pronamespace = 'public'::regnamespace)
    UNION ALL SELECT 'schema_owner',
        (SELECT pg_get_userbyid(nspowner) = 'nexus_owner' FROM pg_namespace WHERE nspname = 'public')
    UNION ALL SELECT 'runtime_database_scope', bool_and(
        has_database_privilege(role_name::name, current_database(), 'CONNECT')
        AND NOT has_database_privilege(role_name::name, current_database(), 'CREATE')
        AND NOT has_database_privilege(role_name::name, current_database(), 'TEMP')
        AND NOT has_database_privilege(role_name::name, current_database(), 'CONNECT WITH GRANT OPTION')
    ) FROM runtime_roles
    UNION ALL SELECT 'runtime_schema_scope', bool_and(
        has_schema_privilege(role_name::name, 'public', 'USAGE')
        AND NOT has_schema_privilege(role_name::name, 'public', 'CREATE')
        AND NOT has_schema_privilege(role_name::name, 'public', 'USAGE WITH GRANT OPTION')
    ) FROM runtime_roles
    UNION ALL SELECT 'public_database_revoked', NOT EXISTS (
        SELECT 1 FROM pg_database d,
            LATERAL unnest(coalesce(d.datacl, acldefault('d', d.datdba))) item(acl),
            LATERAL aclexplode(ARRAY[item.acl]) a
        WHERE d.datname = current_database() AND a.grantee = 0
    )
    UNION ALL SELECT 'public_schema_revoked', NOT EXISTS (
        SELECT 1 FROM pg_namespace n,
            LATERAL unnest(coalesce(n.nspacl, acldefault('n', n.nspowner))) item(acl),
            LATERAL aclexplode(ARRAY[item.acl]) a
        WHERE n.nspname = 'public' AND a.grantee = 0
    )
    UNION ALL SELECT 'public_relation_and_column_revoked', NOT EXISTS (
        SELECT 1 FROM relation_acl_entries WHERE grantee = 0
        UNION ALL SELECT 1 FROM column_acl_entries WHERE grantee = 0
    )
    UNION ALL SELECT 'exact_effective_table_privileges', bool_and(
        has_table_privilege(r.role_name::name, 'public.' || o.object_name, p.privilege)
            = (r.role_name = 'nexus_tool' AND o.is_view AND p.privilege = 'SELECT')
        AND NOT has_table_privilege(r.role_name::name, 'public.' || o.object_name, p.privilege || ' WITH GRANT OPTION')
    ) FROM runtime_roles r CROSS JOIN objects o CROSS JOIN
        (VALUES ('SELECT'), ('INSERT'), ('UPDATE'), ('DELETE'), ('TRUNCATE'), ('REFERENCES'), ('TRIGGER')) p(privilege)
    UNION ALL SELECT 'exact_effective_column_privileges', bool_and(
        has_column_privilege(r.role_name::name, c.oid, a.attnum, p.privilege) =
          ((r.role_name = 'nexus_tool' AND o.is_view AND p.privilege = 'SELECT') OR
           (r.role_name = 'nexus_app' AND o.object_name = 'audit_events' AND p.privilege = 'INSERT'
            AND a.attname IN (SELECT column_name FROM writer_columns)))
        AND NOT has_column_privilege(r.role_name::name, c.oid, a.attnum, p.privilege || ' WITH GRANT OPTION')
    ) FROM runtime_roles r CROSS JOIN objects o
      JOIN pg_namespace n ON n.nspname = 'public'
      JOIN pg_class c ON c.relnamespace = n.oid AND c.relname = o.object_name
      JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
      CROSS JOIN (VALUES ('SELECT'), ('INSERT'), ('UPDATE'), ('REFERENCES')) p(privilege)
    UNION ALL SELECT 'no_sequence_privileges', bool_and(
        NOT has_sequence_privilege(r.role_name::name, 'public.audit_events_id_seq', p.privilege)
    ) FROM runtime_roles r CROSS JOIN (VALUES ('USAGE'), ('SELECT'), ('UPDATE')) p(privilege)
    UNION ALL SELECT 'owner_rights_exact_views', count(*) = 3 AND bool_and(coalesce((
        c.relkind = 'v' AND pg_get_userbyid(c.relowner) = 'nexus_owner'
        AND c.reloptions = ARRAY['security_invoker=false'] AND s.exact_projection
        AND ARRAY(SELECT a.attname::text FROM pg_attribute a
                  WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped ORDER BY a.attnum) = v.columns
        AND ARRAY(SELECT format_type(a.atttypid, a.atttypmod) FROM pg_attribute a
                  WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped ORDER BY a.attnum) = v.types
        AND source.relkind = 'r'
        AND ARRAY(SELECT DISTINCT d.refobjid FROM pg_rewrite rw JOIN pg_depend d
                  ON d.classid = 'pg_rewrite'::regclass AND d.objid = rw.oid
                  WHERE rw.ev_class = c.oid AND rw.rulename = '_RETURN'
                    AND d.refclassid = 'pg_class'::regclass AND d.refobjid <> c.oid
                  ORDER BY d.refobjid) = ARRAY[source.oid]
    ), false)) FROM view_contract v JOIN view_structure s ON s.view_name = v.view_name
      JOIN pg_namespace n ON n.nspname = 'public'
      JOIN pg_class c ON c.relnamespace = n.oid AND c.relname = v.view_name
      JOIN pg_class source ON source.relnamespace = n.oid AND source.relname = v.source_name
    UNION ALL SELECT 'no_row_isolation_claim', NOT EXISTS (
        SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND (c.relrowsecurity OR c.relforcerowsecurity)
    ) AND NOT EXISTS (
        SELECT 1 FROM pg_policy p JOIN pg_class c ON c.oid = p.polrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public'
    )
    UNION ALL SELECT 'global_creator_function_default_revoked', EXISTS (
        SELECT 1 FROM pg_default_acl d WHERE d.defaclrole = 'nexus_owner'::regrole
        AND d.defaclnamespace = 0 AND d.defaclobjtype = 'f'
    ) AND NOT EXISTS (
        SELECT 1 FROM pg_default_acl d, LATERAL unnest(d.defaclacl) item(acl),
            LATERAL aclexplode(ARRAY[item.acl]) a
        WHERE d.defaclrole = 'nexus_owner'::regrole AND
          (a.grantee = 0 OR a.grantee IN ('nexus_app'::regrole, 'nexus_tool'::regrole))
    )
    UNION ALL SELECT 'runtime_login_search_paths', bool_and(EXISTS (
        SELECT 1 FROM pg_db_role_setting s
        WHERE s.setrole = r.role_name::regrole
        AND s.setdatabase = (SELECT oid FROM pg_database WHERE datname = current_database())
        AND 'search_path=pg_catalog, public' = ANY(s.setconfig)
    )) FROM runtime_roles r
)
SELECT check_name, coalesce(ok, false) AS ok FROM checks ORDER BY check_name;
