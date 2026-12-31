-- En neutraliserad kopia får egna id:n så att den inte uppträder som originalet.
UPDATE ir_config_parameter
   SET value = gen_random_uuid()::text
 WHERE key = 'clio_reco_federation.database_uid';
UPDATE res_users
   SET reco_federation_key = NULL,
       reco_federation_uid = NULL,
       reco_federation_is_sharing = FALSE;
DELETE FROM clio_reco_federation_consent_rel;
UPDATE clio_reco_federation_peer
   SET active = FALSE,
       api_key_hash = NULL,
       url = NULL,
       remote_api_key = NULL,
       remote_database_uid = NULL,
       epoch = NULL,
       last_number = 0,
       last_contact = NULL;
DELETE FROM clio_reco_federation_remote_rating;
DELETE FROM clio_reco_federation_remote_person;
DELETE FROM clio_reco_federation_publication;
UPDATE ir_config_parameter
   SET value = gen_random_uuid()::text
 WHERE key = 'clio_reco_federation.epoch';
