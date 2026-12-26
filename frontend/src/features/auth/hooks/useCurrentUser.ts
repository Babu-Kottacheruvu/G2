import { useQuery } from '@tanstack/react-query';
import { authService } from '../api/authService';

export function useCurrentUser(enabled: boolean) {
  return useQuery({
    queryKey: ['auth', 'me'],
    queryFn: authService.getCurrentUser,
    enabled,
    retry: false,
  });
}
