import { z } from 'zod';

const optionalString = z
  .string()
  .optional()
  .transform((value) => (value === undefined || value.trim() === '' ? undefined : value.trim()));

const envSchema = z.object({
  VITE_API_BASE_URL: z.string().min(1).default('/api/v1'),
  VITE_APP_NAME: z.string().min(1).default('Group2 Academy AI'),
  VITE_APP_ENV: z.enum(['development', 'staging', 'production']).default('development'),
  VITE_GOOGLE_CLIENT_ID: optionalString,
});

export const env = envSchema.parse(import.meta.env);

export const isGoogleAuthConfigured = Boolean(env.VITE_GOOGLE_CLIENT_ID);
