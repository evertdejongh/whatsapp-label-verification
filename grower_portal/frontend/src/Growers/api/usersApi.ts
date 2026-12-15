import { httpClient } from '../../Shared/services/HttpClient';

export interface IGrowerUser {
  user_id: string;
  email: string;
  display_name: string;
  phone: string;
  agent_code: string;
  group_ids: string[];
  role: 'grower' | 'admin';
  status: 'active' | 'inactive';
  created_at: string;
}

export interface IMyProfile {
  user_id: string;
  email: string;
  group_ids: string[];
  is_admin: boolean;
}

export const usersApi = {
  list: () => httpClient.get<{ items: IGrowerUser[] }>('/users').then((r) => r.data.items),
  me: () => httpClient.get<IMyProfile>('/users/me').then((r) => r.data),
  create: (data: {
    email: string;
    display_name?: string;
    phone?: string;
    agent_code?: string;
    group_ids?: string[];
    role?: 'grower' | 'admin';
  }) => httpClient.post<IGrowerUser>('/users', data).then((r) => r.data),
  update: (id: string, data: Partial<Pick<IGrowerUser, 'display_name' | 'phone' | 'agent_code' | 'group_ids' | 'status' | 'role'>>) =>
    httpClient.put<IGrowerUser>(`/users/${id}`, data).then((r) => r.data),
  deactivate: (id: string) => httpClient.delete(`/users/${id}`),
  resendInvite: (id: string) => httpClient.post(`/users/${id}/resend-invite`),
};
