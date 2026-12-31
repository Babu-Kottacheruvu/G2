-- Quiz answer keys are read only by the trusted Flask backend after submission.
BEGIN;

REVOKE ALL ON TABLE public.current_affair_mcqs FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.current_affair_mcqs TO service_role;

COMMIT;
