\set ON_ERROR_STOP on
\getenv app_password NAV_APP_PASSWORD
CREATE ROLE navanegar_app LOGIN PASSWORD :'app_password';
CREATE SCHEMA navanegar AUTHORIZATION navanegar_app;
